"""
src/advanced/latent_factor.py - Dynamic Factor & Latent Confounder Engine (FAVAR)
Solves Unrecorded Omitted Variables: Discovers unmeasured competitor blitzes, stealth promotions,
or offline macro waves by extracting common latent factors from cross-series residuals.
"""

from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd


class DynamicFactorEngine:
    """
    Extracts unobserved latent shocks (F_t) across multiple channels, SKUs, or regions
    via Factor-Augmented Vector Autoregression (FAVAR) and Singular Value Decomposition (SVD).
    """

    @classmethod
    def extract_latent_shocks(
        cls,
        df: pd.DataFrame,
        series_cols: List[str],
        known_levers: List[str],
        n_factors: int = 1,
    ) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        """
        1. Regresses each observed series on known levers to strip out internal control variance.
        2. Applies SVD to the residual matrix to extract common latent factor(s) F_t.
        3. Identifies anomaly windows where unrecorded competitor/external shocks occurred.
        """
        T = len(df)
        N = len(series_cols)

        if N < 2:
            raise ValueError(f"Dynamic Factor extraction requires at least 2 series, but got {N}.")

        # 1. Strip out known internal levers via OLS projection on each series
        residual_matrix = np.zeros((T, N))
        X = df[known_levers].values if known_levers else np.ones((T, 1))
        # Add intercept
        X_design = np.column_stack([np.ones(T), X])

        for j, col in enumerate(series_cols):
            y = df[col].values
            # OLS beta = (X'X)^-1 X'y
            beta, _, _, _ = np.linalg.lstsq(X_design, y, rcond=None)
            residuals = y - X_design @ beta
            # Standardize residuals
            std = np.std(residuals)
            residual_matrix[:, j] = (residuals - np.mean(residuals)) / (std if std > 1e-6 else 1.0)

        # 2. Extract Latent Factor via SVD
        # residual_matrix is T x N
        U, S, Vt = np.linalg.svd(residual_matrix, full_matrices=False)
        
        # Leading factor F_t = U[:, :n_factors] * S[:n_factors]
        factors = U[:, :n_factors] * S[:n_factors]
        # Normalize leading factor to unit variance
        leading_factor = factors[:, 0]
        leading_factor = (leading_factor - np.mean(leading_factor)) / (np.std(leading_factor) + 1e-6)

        # Variance explained by leading factor
        variance_explained = float((S[0] ** 2) / np.sum(S ** 2))

        # 3. Detect unrecorded shock windows (|F_t| > 2.0 sigma)
        shock_indices = np.where(np.abs(leading_factor) > 2.0)[0]
        shock_dates = []
        date_col = "date" if "date" in df.columns else None
        if date_col and len(shock_indices) > 0:
            shock_dates = [str(df[date_col].iloc[idx]) for idx in shock_indices]

        # 4. Return augmented DataFrame with engineered latent factor column
        df_out = df.copy()
        df_out["latent_unobserved_shock_factor"] = np.round(leading_factor, 4)
        df_out["is_latent_shock_period"] = (np.abs(leading_factor) > 2.0).astype(int)

        diagnostics = {
            "n_factors_extracted": n_factors,
            "variance_explained": round(variance_explained, 4),
            "unrecorded_shock_periods_count": len(shock_indices),
            "detected_shock_dates": shock_dates,
            "cross_series_count": N,
        }

        return df_out, diagnostics
