"""
src/core/profiler.py - Deterministic Data Profiler
Inspects tabular sales & external event datasets and produces a structured DataProfile.
"""

from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union
import numpy as np
import pandas as pd

from src.core.schemas import DataProfile


class DataProfiler:
    """Deterministic, high-performance profiler for sales and event time series."""

    @staticmethod
    def load_dataset(file_path: Union[str, Path]) -> pd.DataFrame:
        """Loads a dataset from CSV or Parquet."""
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Dataset not found at {path}")
        
        if path.suffix.lower() in [".parquet", ".pq"]:
            df = pd.read_parquet(path)
        elif path.suffix.lower() in [".csv", ".tsv"]:
            # Auto-detect date column
            df = pd.read_csv(path)
        else:
            raise ValueError(f"Unsupported file format {path.suffix}. Use .parquet or .csv")
        return df

    @classmethod
    def profile(
        cls,
        data_or_path: Union[str, Path, pd.DataFrame],
        date_col: Optional[str] = None,
        target_col: Optional[str] = None,
        geo_col: Optional[str] = None,
        collinearity_threshold: float = 0.75,
    ) -> DataProfile:
        """
        Profiles the dataset and returns a validated DataProfile instance.
        """
        if isinstance(data_or_path, (str, Path)):
            df = cls.load_dataset(data_or_path)
        else:
            df = data_or_path.copy()

        # 1. Resolve date column
        if date_col is None:
            potential_dates = [c for c in df.columns if "date" in c.lower() or "time" in c.lower() or "period" in c.lower()]
            date_col = potential_dates[0] if potential_dates else None
        
        if date_col is None or date_col not in df.columns:
            # Gracefully synthesize a default sequential timeline if no timestamp column exists
            df["_inferred_date"] = pd.date_range("2024-01-01", periods=len(df), freq="D")
            date_col = "_inferred_date"

        df[date_col] = pd.to_datetime(df[date_col])
        df = df.sort_values(by=date_col).reset_index(drop=True)

        # Inferred dates & frequency
        date_min_ts = df[date_col].min()
        date_max_ts = df[date_col].max()
        duration_days = (date_max_ts - date_min_ts).days

        # Frequency calculation
        unique_dates = df[date_col].drop_duplicates().sort_values()
        if len(unique_dates) > 1:
            diffs = unique_dates.diff().dt.days.dropna()
            median_diff = diffs.median()
            if median_diff <= 1.5:
                freq = "daily"
            elif 5 <= median_diff <= 9:
                freq = "weekly"
            elif 25 <= median_diff <= 35:
                freq = "monthly"
            else:
                freq = "unknown"
        else:
            freq = "unknown"

        # 2. Resolve target column
        if target_col is None:
            priority_targets = [
                c for c in df.columns 
                if pd.api.types.is_numeric_dtype(df[c])
                and not (c.lower().endswith("_id") or c.lower() == "id") 
                and any(
                    k in c.lower() for k in [
                        "sales_amount", "revenue_sales", "total_sales", "net_sales",
                        "sales", "revenue", "amount", "arr", "mrr", "demand", "units", "conversions", "y", "kpi"
                    ]
                )
            ]
            if priority_targets:
                target_col = priority_targets[0]
            else:
                numeric_cols = [
                    c for c in df.select_dtypes(include=[np.number]).columns 
                    if not (c.lower().endswith("_id") or c.lower() == "id")
                ]
                target_col = numeric_cols[0] if len(numeric_cols) > 0 else df.columns[-1]

        # 3. Resolve geo column
        if geo_col is None:
            potential_geos = [c for c in df.columns if c.lower() in ["geo", "region", "city", "state", "market", "country"]]
            geo_col = potential_geos[0] if potential_geos else None

        if geo_col and geo_col in df.columns:
            geo_count = int(df[geo_col].nunique())
        else:
            geo_count = 1
            geo_col = None
        is_multi_geo = geo_count >= 5

        # 4. Classify columns into levers, events, and controls
        lever_cols: List[str] = []
        event_cols: List[str] = []
        control_cols: List[str] = []

        excluded = {date_col, target_col}
        if geo_col:
            excluded.add(geo_col)

        candidate_cols = [c for c in df.columns if c not in excluded]

        for col in candidate_cols:
            col_lower = col.lower()
            if col_lower.startswith("lever_") or any(k in col_lower for k in ["spend", "promo", "discount", "price", "ad_", "paid_"]):
                lever_cols.append(col)
            elif col_lower.startswith("event_") or any(k in col_lower for k in ["holiday", "temp", "weather", "shock", "strike", "competitor", "festival", "cpi", "macro"]):
                event_cols.append(col)
            elif col_lower.endswith("_id") or col_lower == "id":
                continue  # Skip identifier columns from econometric controls
            else:
                control_cols.append(col)

        # 5. Collinearity analysis (numerical levers and events)
        numeric_drivers = [c for c in lever_cols + event_cols if pd.api.types.is_numeric_dtype(df[c])]
        collinear_pairs: List[Tuple[str, str, float]] = []
        high_collinearity = False

        if len(numeric_drivers) > 1:
            corr_mat = df[numeric_drivers].corr().abs()
            for i in range(len(numeric_drivers)):
                for j in range(i + 1, len(numeric_drivers)):
                    c1, c2 = numeric_drivers[i], numeric_drivers[j]
                    val = float(corr_mat.loc[c1, c2])
                    if not np.isnan(val) and val >= collinearity_threshold:
                        collinear_pairs.append((c1, c2, round(val, 3)))
            if len(collinear_pairs) > 0:
                high_collinearity = True

        # 6. Event sparsity calculation
        event_sparsity: Dict[str, float] = {}
        for ev in event_cols:
            if pd.api.types.is_numeric_dtype(df[ev]):
                zeros_or_nulls = ((df[ev] == 0) | df[ev].isna()).sum()
                event_sparsity[ev] = round(float(zeros_or_nulls / len(df)), 3)
            else:
                event_sparsity[ev] = 0.0

        # 7. Missing rates
        missing_rates: Dict[str, float] = {
            col: round(float(df[col].isna().sum() / len(df)), 3)
            for col in df.columns
            if df[col].isna().sum() > 0
        }

        # 8. Operational & Structural Sentinel Diagnostics
        structural_adjustments_needed: List[str] = []

        # A. Stockout Censoring
        stock_cols = [c for c in df.columns if c in ["in_stock_rate", "instock_pct", "on_shelf_availability"]]
        has_stockouts = False
        if stock_cols and (df[stock_cols[0]] < 0.98).any():
            has_stockouts = True
            structural_adjustments_needed.append("Stockout Censoring Correction (Tobit/Unconstrained Demand)")

        # B. Distribution Footprint
        acv_cols = [c for c in df.columns if c in ["acv_pct", "store_count", "weighted_distribution", "distribution_coverage"]]
        has_dist_shifts = False
        if acv_cols:
            acv_s = df[acv_cols[0]]
            if (acv_s.max() - acv_s.min()) > 0.05 * acv_s.iloc[0]:
                has_dist_shifts = True
                structural_adjustments_needed.append("Retail ACV Normalization (Sales per Distribution Point)")

        # C. Buy Box Loss
        bb_cols = [c for c in df.columns if "buybox" in c.lower() or "buy_box" in c.lower()]
        has_buybox = False
        if bb_cols and (df[bb_cols[0]] < 0.95).any():
            has_buybox = True
            structural_adjustments_needed.append("Marketplace Buy Box Media Spend Discounting")

        # D. Technical Telemetry
        tel_cols = [c for c in df.columns if any(k in c.lower() for k in ["latency", "checkout_p95", "auth_rate", "payment_success"])]
        has_telemetry = len(tel_cols) > 0
        if has_telemetry:
            structural_adjustments_needed.append("Technical Telemetry & Payment Friction Isolation")

        # E. Intertemporal Pantry Loading
        promo_candidates = [c for c in lever_cols if "promo" in c.lower() or "discount" in c.lower()]
        has_intertemporal = False
        if promo_candidates and (df[promo_candidates[0]] > 0.08).any():
            has_intertemporal = True
            structural_adjustments_needed.append("Inter-temporal Pantry Loading Echo Absorption")

        # F. Osborne Pre-Launch Freeze
        launch_candidates = [c for c in df.columns if any(k in c.lower() for k in ["launch", "new_version", "announcement"])]
        has_launches = len(launch_candidates) > 0
        if has_launches:
            structural_adjustments_needed.append("Osborne Effect Pre-Launch Anticipation Kernel")

        # G. Competitor Pricing
        comp_price_cols = [c for c in df.columns if "comp_price" in c.lower() or "competitor_price" in c.lower()]
        has_comp_price = len(comp_price_cols) > 0
        if has_comp_price:
            structural_adjustments_needed.append("Relative Competitive Price Indexation")

        # H. Exogenous Cost Instruments (for 2SLS)
        cost_candidates = [
            c for c in df.columns 
            if any(k in c.lower() for k in ["cost", "unit_cost", "wholesale", "supplier", "input_cost"]) 
            and pd.api.types.is_numeric_dtype(df[c]) and c != target_col
        ]
        has_cost_inst = len(cost_candidates) > 0

        # I. Segmenting Features (for Causal Forest CATE)
        seg_candidates = [
            c for c in df.columns
            if 2 <= df[c].nunique() <= 15 and any(
                k in c.lower() for k in ["type", "segment", "category", "region", "channel", "tier"]
            ) and c != target_col
        ]
        has_segments = len(seg_candidates) > 0

        # J. Multi-Product / Portfolio Structure (for Cannibalization)
        prod_candidates = [
            c for c in df.columns
            if 2 <= df[c].nunique() <= 30 and any(k in c.lower() for k in ["category", "product", "sku", "item", "tier"])
            and c != target_col
        ]
        has_multi_prod = len(prod_candidates) > 0
        cand_prod = prod_candidates[0] if has_multi_prod else None

        # K. Panel Structure (for Staggered DiD)
        unit_candidates = [
            c for c in df.columns
            if 2 <= df[c].nunique() <= 50 and any(k in c.lower() for k in ["region", "store", "state", "territory", "cohort", "geo"])
            and c != target_col
        ]
        has_panel = len(unit_candidates) > 0 and len(unique_dates) >= 3
        cand_unit = unit_candidates[0] if has_panel else None

        return DataProfile(
            n_observations=int(len(df)),
            date_min=str(date_min_ts.date() if hasattr(date_min_ts, "date") else date_min_ts),
            date_max=str(date_max_ts.date() if hasattr(date_max_ts, "date") else date_max_ts),
            duration_days=int(duration_days),
            frequency=freq,
            geo_count=geo_count,
            is_multi_geo=is_multi_geo,
            geo_column=geo_col,
            target_column=target_col,
            lever_columns=lever_cols,
            event_columns=event_cols,
            control_columns=control_cols,
            high_collinearity=high_collinearity,
            collinear_pairs=collinear_pairs,
            event_sparsity=event_sparsity,
            missing_rates=missing_rates,
            has_stockouts=has_stockouts,
            has_distribution_shifts=has_dist_shifts,
            has_buybox_issues=has_buybox,
            has_telemetry_glitches=has_telemetry,
            has_intertemporal_promos=has_intertemporal,
            has_product_launches=has_launches,
            has_competitor_pricing=has_comp_price,
            has_cost_instruments=has_cost_inst,
            candidate_cost_instruments=cost_candidates,
            has_segmenting_features=has_segments,
            candidate_segmenting_features=seg_candidates,
            has_multi_product=has_multi_prod,
            candidate_product_col=cand_prod,
            has_panel_structure=has_panel,
            candidate_unit_col=cand_unit,
            structural_adjustments_needed=structural_adjustments_needed,
        )
