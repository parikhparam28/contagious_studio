"""
src/advanced/cannibalization.py - Cross-Elasticity & Portfolio Cannibalization Engine
Estimates multi-product own and cross-price elasticities (eta_jk) to separate true incremental
category growth from intra-brand cannibalization and margin erosion.
"""

from typing import Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
import scipy.stats as stats


class CrossElasticityPair(BaseModel):
    """Pairwise cross-price elasticity between product J and product K."""
    target_product: str = Field(..., description="Product whose quantity Q_j is impacted")
    lever_product: str = Field(..., description="Product whose price P_k changed")
    cross_elasticity: float = Field(..., description="d ln(Q_j) / d ln(P_k)")
    standard_error: float
    p_value: float
    relationship: str = Field(..., description="'SUBSTITUTE_CANNIBAL' if eta > 0, 'COMPLEMENT' if eta < 0, 'INDEPENDENT' if p >= 0.10")
    interpretation: str


class ProductCannibalizationSummary(BaseModel):
    """Cannibalization profile for a specific product."""
    product_name: str
    own_price_elasticity: float
    portfolio_cannibalization_index_pci: float = Field(..., description="Fraction (0-1) of volume gain stolen from sister products")
    primary_cannibal_sources: List[str]
    strategic_guidance: str


class CannibalizationAnalysisResult(BaseModel):
    """Complete portfolio cannibalization diagnostic result."""
    target_quantity_col: str
    price_col: str
    product_category_col: str
    products_analyzed: List[str]
    cross_elasticity_pairs: List[CrossElasticityPair]
    product_summaries: List[ProductCannibalizationSummary]
    portfolio_average_pci: float
    executive_takeaway: str


class PortfolioCannibalizationEstimator:
    """
    Fits multi-product Seemingly Unrelated Regression (SUR) / cross-price log-log models.
    """

    @classmethod
    def fit(
        cls,
        df: pd.DataFrame,
        product_col: str,
        price_col: str,
        quantity_col: str,
        time_col: Optional[str] = None,
    ) -> CannibalizationAnalysisResult:
        data = df.copy()
        data[price_col] = pd.to_numeric(data[price_col], errors="coerce")
        data[quantity_col] = pd.to_numeric(data[quantity_col], errors="coerce")
        data = data.dropna(subset=[product_col, price_col, quantity_col])
        
        # Ensure positive values for log transformation
        data = data[(data[price_col] > 0) & (data[quantity_col] > 0)]

        # Get top products by volume (up to 5 to avoid over-parameterization)
        top_products = data[product_col].value_counts().head(5).index.tolist()
        if len(top_products) < 2:
            raise ValueError("Cannibalization analysis requires at least 2 distinct products or categories.")

        # Aggregate average price and total quantity per time or transaction cluster
        if time_col and time_col in data.columns:
            panel = data[data[product_col].isin(top_products)].groupby([time_col, product_col]).agg({
                price_col: "mean",
                quantity_col: "sum",
            }).unstack(product_col)
        else:
            # Create synthetic clusters if cross-sectional
            data["_batch"] = np.arange(len(data)) // 50
            panel = data[data[product_col].isin(top_products)].groupby(["_batch", product_col]).agg({
                price_col: "mean",
                quantity_col: "sum",
            }).unstack(product_col)

        # Log quantities and prices
        q_cols = panel[quantity_col].dropna()
        p_cols = panel[price_col].dropna()

        common_idx = q_cols.index.intersection(p_cols.index)
        if len(common_idx) < 10:
            # Fallback to direct regression across available products
            common_idx = q_cols.index

        q_df = q_cols.loc[common_idx]
        p_df = p_cols.loc[common_idx]

        log_q = np.log(np.maximum(1e-3, q_df))
        log_p = np.log(np.maximum(1e-3, p_df))

        products = [p for p in top_products if p in log_q.columns and p in log_p.columns]
        n_obs = len(common_idx)

        pairs_list: List[CrossElasticityPair] = []
        product_summaries: List[ProductCannibalizationSummary] = []
        pci_list = []

        ones = np.ones(n_obs, dtype=np.float64)

        for j_prod in products:
            y_j = log_q[j_prod].values.astype(float)
            
            # Predictors: own price P_j + cross prices P_k
            X_prices = [log_p[k_prod].values.astype(float) for k_prod in products]
            X_mat = np.ascontiguousarray(np.column_stack([ones] + X_prices), dtype=np.float64)

            # Fit OLS
            beta, _, _, _ = np.linalg.lstsq(X_mat, y_j, rcond=None)
            res = y_j - np.dot(X_mat, beta)
            df_err = max(1, n_obs - X_mat.shape[1])
            sigma2 = float(np.sum(res ** 2) / df_err)
            xtx_inv = np.linalg.pinv(np.dot(X_mat.T, X_mat))
            se_vec = np.sqrt(np.maximum(1e-9, sigma2 * np.diag(xtx_inv)))

            own_elasticity = 0.0
            stolen_volume_weights = []

            for k_idx, k_prod in enumerate(products, start=1):
                eta_jk = float(beta[k_idx])
                se_jk = float(se_vec[k_idx])
                t_stat = eta_jk / se_jk if se_jk > 0 else 0.0
                p_val = float(2.0 * (1.0 - stats.norm.cdf(abs(t_stat))))
                is_sig = bool(p_val < 0.15)

                if j_prod == k_prod:
                    own_elasticity = eta_jk
                    rel = "OWN_PRICE"
                    interp = f"Own-price elasticity for '{j_prod}': 1% price cut changes volume by {abs(eta_jk):+.2f}%."
                else:
                    if eta_jk > 0 and is_sig:
                        rel = "SUBSTITUTE_CANNIBAL"
                        interp = (
                            f"Significant cannibalization: Discounting '{k_prod}' reduces demand for '{j_prod}' "
                            f"(cross-elasticity {eta_jk:+.2f}, p={p_val:.3f})."
                        )
                        stolen_volume_weights.append(abs(eta_jk))
                    elif eta_jk < 0 and is_sig:
                        rel = "COMPLEMENT"
                        interp = f"Complementary basket-builder: Lower price on '{k_prod}' lifts sales of '{j_prod}' (cross-elasticity {eta_jk:+.2f})."
                    else:
                        rel = "INDEPENDENT"
                        interp = f"No significant substitution between '{j_prod}' and '{k_prod}' (p = {p_val:.3f})."

                pairs_list.append(
                    CrossElasticityPair(
                        target_product=str(j_prod),
                        lever_product=str(k_prod),
                        cross_elasticity=round(eta_jk, 3),
                        standard_error=round(se_jk, 3),
                        p_value=round(p_val, 4),
                        relationship=rel,
                        interpretation=interp,
                    )
                )

            # Portfolio Cannibalization Index (PCI) for product j:
            # Fraction of volume change shared with cannibalized sister items
            total_stolen = sum(stolen_volume_weights)
            pci = min(1.0, total_stolen / max(0.5, abs(own_elasticity) + total_stolen))
            pci_list.append(pci)

            cannibal_sources = [
                pair.lever_product for pair in pairs_list 
                if pair.target_product == str(j_prod) and pair.relationship == "SUBSTITUTE_CANNIBAL"
            ]

            if pci > 0.35:
                guidance = (
                    f"High cannibalization threat (PCI = {pci*100:.1f}%). Over 35% of volume shifts represent internal "
                    "margin substitution. Avoid deep standalone discounts; bundle with complement products instead."
                )
            elif pci > 0.15:
                guidance = f"Moderate cannibalization (PCI = {pci*100:.1f}%). Coordinate promotional timing across categories."
            else:
                guidance = f"Low cannibalization (PCI = {pci*100:.1f}%). Promotions on this product drive genuine net category growth."

            product_summaries.append(
                ProductCannibalizationSummary(
                    product_name=str(j_prod),
                    own_price_elasticity=round(own_elasticity, 3),
                    portfolio_cannibalization_index_pci=round(pci, 3),
                    primary_cannibal_sources=cannibal_sources,
                    strategic_guidance=guidance,
                )
            )

        avg_pci = float(np.mean(pci_list)) if pci_list else 0.0

        takeaway = (
            f"Portfolio Cannibalization Matrix evaluated across {len(products)} products/categories. "
            f"Average Portfolio Cannibalization Index is {avg_pci*100:.1f}%. "
            f"{'Warning: Substantial internal margin substitution detected across categories.' if avg_pci > 0.30 else 'Promotional volume predominantly represents true incremental market expansion.'}"
        )

        return CannibalizationAnalysisResult(
            target_quantity_col=quantity_col,
            price_col=price_col,
            product_category_col=product_col,
            products_analyzed=[str(p) for p in products],
            cross_elasticity_pairs=pairs_list,
            product_summaries=product_summaries,
            portfolio_average_pci=round(avg_pci, 3),
            executive_takeaway=takeaway,
        )
