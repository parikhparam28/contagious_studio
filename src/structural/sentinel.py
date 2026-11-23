"""
src/structural/sentinel.py - Causal Sentinel & Structural Transformation Engine
Prevents spurious correlations and omitted variable bias by reconstructing true latent demand
and sanitizing marketing/event levers before econometric modeling.
"""

from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd


class StructuralAdjustmentLog:
    """Audit log recording all deterministic adjustments applied to prevent spurious correlations."""
    def __init__(self):
        self.entries: List[Dict[str, Any]] = []

    def log(self, transformation: str, reason: str, impact_summary: str):
        self.entries.append({
            "transformation": transformation,
            "reason": reason,
            "impact_summary": impact_summary
        })

    def to_dict(self) -> List[Dict[str, Any]]:
        return self.entries


class CausalSentinel:
    """
    Enterprise Causal Sentinel:
    Transforms raw operational data into structurally identified, unconfounded series.
    """

    @classmethod
    def process(
        cls,
        df: pd.DataFrame,
        target_col: str = "sales",
        date_col: str = "date",
        replenishment_weeks: int = 2,
    ) -> Tuple[pd.DataFrame, StructuralAdjustmentLog]:
        """
        Runs the full structural normalization pipeline.
        Returns the sanitized DataFrame and an audit log of adjustments made.
        """
        df_out = df.copy()
        if date_col in df_out.columns:
            df_out[date_col] = pd.to_datetime(df_out[date_col])
            df_out = df_out.sort_values(by=date_col).reset_index(drop=True)

        audit = StructuralAdjustmentLog()

        # -------------------------------------------------------------
        # 1. Supply-Side Unbiasing: Stockout Censoring (Bounded Tobit)
        # -------------------------------------------------------------
        # If in-stock rate is present, reconstruct latent unconstrained demand
        stock_cols = [c for c in df_out.columns if c in ["in_stock_rate", "instock_pct", "on_shelf_availability"]]
        if stock_cols:
            stock_col = stock_cols[0]
            # When stock drops below 100%, observed sales underestimate demand
            mask_oos = df_out[stock_col] < 0.98
            n_oos_periods = int(mask_oos.sum())
            if n_oos_periods > 0:
                denom = np.clip(df_out[stock_col], 0.10, 1.0)
                raw_unconstrained = df_out[target_col] / denom
                
                # Circuit Breaker: Bound unconstrained demand by rolling baseline + 3 sigma
                # Prevents artificial explosive spikes when in-stock rate drops during low-demand periods
                rolling_baseline = df_out[target_col].rolling(window=8, min_periods=2, center=True).median().fillna(df_out[target_col].median())
                rolling_std = df_out[target_col].rolling(window=8, min_periods=2, center=True).std().fillna(df_out[target_col].std())
                max_allowable_demand = rolling_baseline + 3.0 * np.maximum(rolling_std, 1.0)
                unconstrained_sales = np.minimum(raw_unconstrained, max_allowable_demand)

                delta_sales = float((unconstrained_sales - df_out[target_col]).sum())
                
                # We store both: true unconstrained demand for attribution, and censoring indicator
                df_out["sales_unconstrained_demand"] = np.round(unconstrained_sales, 1)
                df_out["is_stockout_censored"] = mask_oos.astype(int)
                
                # Replace target with unconstrained demand to prevent model from thinking marketing stopped working
                df_out[target_col] = df_out["sales_unconstrained_demand"]
                
                audit.log(
                    transformation="Stockout Censoring Correction (Bounded)",
                    reason=f"Found {n_oos_periods} periods with in-stock rate < 98%. Raw sales artificially undercounted true demand.",
                    impact_summary=f"Reconstructed latent demand (bounded by +3σ baseline); restored {delta_sales:,.1f} units lost to stockouts."
                )

        # -------------------------------------------------------------
        # 2. Retail Footprint Normalization: ACV / Store Count Expansion
        # -------------------------------------------------------------
        # If physical distribution changed, normalize sales so store expansion isn't labeled as ad ROI
        acv_cols = [c for c in df_out.columns if c in ["acv_pct", "store_count", "weighted_distribution", "distribution_coverage"]]
        if acv_cols:
            acv_col = acv_cols[0]
            acv_series = df_out[acv_col]
            base_acv = float(acv_series.iloc[0])
            if base_acv > 0 and (acv_series.max() - acv_series.min()) > (0.05 * base_acv):
                # Calculate Sales Per Point of Distribution (SPPD) index
                acv_index = acv_series / base_acv
                df_out["sales_per_distribution_point"] = np.round(df_out[target_col] / acv_index, 1)
                # We add the distribution index as an explicit structural regressor
                df_out["regressor_distribution_index"] = np.round(acv_index, 4)
                
                audit.log(
                    transformation="Retail Distribution Normalization (ACV)",
                    reason=f"Physical distribution in '{acv_col}' shifted from {acv_series.min():.1f} to {acv_series.max():.1f}.",
                    impact_summary="Isolated distribution footprint shifts; prevented store-expansion volume from being misattributed to marketing levers."
                )

        # -------------------------------------------------------------
        # 3. Marketplace Buy Box & Media Discounting
        # -------------------------------------------------------------
        # If media ads run on marketplaces (Amazon/Walmart), ad effectiveness is strictly scaled by Buy Box share
        buybox_cols = [c for c in df_out.columns if "buybox" in c.lower() or "buy_box" in c.lower()]
        lever_spend_cols = [c for c in df_out.columns if c.startswith("lever_") and ("spend" in c.lower() or "ad" in c.lower() or "search" in c.lower())]
        
        if buybox_cols and lever_spend_cols:
            bb_col = buybox_cols[0]
            mean_bb = float(df_out[bb_col].mean())
            if mean_bb < 0.95:  # Buy box loss occurred
                for sc in lever_spend_cols:
                    effective_spend_col = f"{sc}_effective_buybox"
                    df_out[effective_spend_col] = np.round(df_out[sc] * df_out[bb_col], 2)
                    df_out[sc] = df_out[effective_spend_col]
                
                audit.log(
                    transformation="Media Spend Buy Box Weighting",
                    reason=f"Buy box ownership in '{bb_col}' averaged {mean_bb*100:.1f}%. Ad clicks during Buy Box loss divert to 3P sellers.",
                    impact_summary=f"Weighted {len(lever_spend_cols)} spend lever(s) by Buy Box ownership to protect return-on-ad-spend accuracy."
                )

        # -------------------------------------------------------------
        # 4. Technical Telemetry: Checkout Latency & Payment Gateway Health
        # -------------------------------------------------------------
        latency_cols = [c for c in df_out.columns if "latency" in c.lower() or "checkout_p95" in c.lower()]
        auth_cols = [c for c in df_out.columns if "auth_rate" in c.lower() or "payment_success" in c.lower() or "gateway_uptime" in c.lower()]

        if latency_cols or auth_cols:
            telemetry_flags = []
            if latency_cols:
                lat_col = latency_cols[0]
                # High latency penalty (> 2.0s = 2000ms or baseline anomaly)
                lat_mean = df_out[lat_col].mean()
                lat_std = df_out[lat_col].std()
                lat_anomaly = df_out[lat_col] > (lat_mean + 2.0 * lat_std)
                if lat_anomaly.sum() > 0:
                    df_out["event_checkout_latency_anomaly"] = lat_anomaly.astype(int)
                    telemetry_flags.append(f"{lat_anomaly.sum()} checkout latency spikes")
            
            if auth_cols:
                auth_col = auth_cols[0]
                # Payment failure drop (< 90% authorization)
                auth_anomaly = df_out[auth_col] < 0.92
                if auth_anomaly.sum() > 0:
                    df_out["event_payment_gateway_friction"] = auth_anomaly.astype(int)
                    telemetry_flags.append(f"{auth_anomaly.sum()} payment gateway drops")

            if telemetry_flags:
                audit.log(
                    transformation="Technical Telemetry Sentinel",
                    reason=f"Identified site engineering friction: {', '.join(telemetry_flags)}.",
                    impact_summary="Controlled for technical failures so platform glitches are not misattributed to ad wear-out or consumer disinterest."
                )

        # -------------------------------------------------------------
        # 5. Inter-Temporal Demand: Pantry Loading Echo Kernel
        # -------------------------------------------------------------
        # If promo depth exists, build forward borrowing / pantry loading terms to absorb post-promo slumps
        promo_cols = [c for c in df_out.columns if "promo" in c.lower() or "discount" in c.lower()]
        if promo_cols:
            p_col = promo_cols[0]
            # Create a 2-period distributed post-promo echo (negative pull-forward absorption)
            # When a big discount happens at t, demand at t+1 and t+2 dips naturally
            p_series = df_out[p_col].fillna(0)
            if p_series.max() > 0.05:
                # Dynamic replenishment echo kernel: scales by category purchase frequency
                rw = max(1, min(int(replenishment_weeks), 8))
                raw_weights = np.array([np.exp(-0.5 * k) for k in range(1, rw + 1)])
                norm_weights = raw_weights / raw_weights.sum()
                
                echo_series = np.zeros(len(df_out))
                for k in range(1, rw + 1):
                    echo_series += norm_weights[k - 1] * p_series.shift(k).fillna(0).values

                df_out["kernel_promo_pull_forward_echo"] = np.round(echo_series, 4)
                
                audit.log(
                    transformation="Inter-temporal Pantry Loading Kernel",
                    reason=f"Significant discounting detected in '{p_col}'. Injected {rw}-period adaptive borrowing kernel.",
                    impact_summary=f"Absorbs post-promo dips across a {rw}-week replenishment window; prevents false attribution to external shocks."
                )

        # -------------------------------------------------------------
        # 6. Expectation Kernels: The Osborne Pre-Launch Slump
        # -------------------------------------------------------------
        # If product launch date is flagged, create an anticipation freeze kernel
        launch_cols = [c for c in df_out.columns if "new_product_launch" in c.lower() or "version_release" in c.lower() or "launch_flag" in c.lower()]
        if launch_cols:
            l_col = launch_cols[0]
            launch_indices = df_out.index[df_out[l_col] == 1].tolist()
            if launch_indices:
                osborne_kernel = np.zeros(len(df_out))
                for l_idx in launch_indices:
                    # 3 weeks leading up to launch: customers freeze current-gen purchases
                    for lag in [1, 2, 3]:
                        if l_idx - lag >= 0:
                            osborne_kernel[l_idx - lag] = 1.0 / lag
                df_out["kernel_osborne_pre_launch_freeze"] = np.round(osborne_kernel, 3)

                audit.log(
                    transformation="Osborne Effect Pre-Launch Kernel",
                    reason=f"Product launch flagged in '{l_col}'. Pre-announcements freeze demand for legacy products prior to release.",
                    impact_summary="Explicitly isolated pre-launch anticipation slumps; prevents premature legacy price discounting."
                )

        # -------------------------------------------------------------
        # 7. Competitive Market Context: Relative Price & Share of Voice
        # -------------------------------------------------------------
        comp_price_cols = [c for c in df_out.columns if "comp_price" in c.lower() or "competitor_price" in c.lower()]
        brand_price_cols = [c for c in df_out.columns if c in ["lever_price", "price", "unit_price"]]
        if comp_price_cols and brand_price_cols:
            cp_col = comp_price_cols[0]
            bp_col = brand_price_cols[0]
            # Relative Price Ratio is economically scale-free and stationary
            df_out["structural_relative_price_ratio"] = np.round(df_out[bp_col] / np.maximum(df_out[cp_col], 0.01), 4)
            
            audit.log(
                transformation="Relative Competitive Price Index",
                reason=f"Found rival pricing in '{cp_col}'. Absolute prices produce spurious regressions under inflation.",
                impact_summary="Constructed stationary Relative Price Ratio (Brand Price / Competitor Price) for true elasticity estimation."
            )

        return df_out, audit
