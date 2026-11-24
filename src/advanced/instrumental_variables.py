"""
src/advanced/instrumental_variables.py - Instrumental Variables (2-Stage Least Squares)
Breaks simultaneity and price endogeneity using exogenous cost-shifter instruments
(e.g., Unit_Cost, wholesale costs, supplier indices).
"""

from typing import Dict, List, Optional, Tuple, Any
import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from scipy import stats


class IV2SLSResult(BaseModel):
    """Result contract for Instrumental Variables 2-Stage Least Squares estimation."""
    endogenous_variable: str
    instrument_variable: str
    target_variable: str
    controls_used: List[str]
    
    # First Stage Diagnostics (Instrument Relevance)
    first_stage_f_stat: float = Field(..., description="First-stage F-statistic (Stock & Yogo rule: F > 10)")
    first_stage_r2: float = Field(..., description="First-stage R-squared")
    is_instrument_strong: bool = Field(..., description="True if F >= 10.0")
    
    # Second Stage Structural Elasticity
    iv_coefficient: float = Field(..., description="Unconfounded causal slope beta_IV")
    ols_coefficient: float = Field(..., description="Naive OLS slope (for endogeneity comparison)")
    endogeneity_bias_detected: bool = Field(..., description="True if OLS differs significantly from IV")
    
    # Uncertainty
    standard_error: float
    t_statistic: float
    p_value: float
    ci_90: Tuple[float, float]
    ci_95: Tuple[float, float]
    
    interpretation: str


class InstrumentalVariableEstimator:
    """
    Implements 2-Stage Least Squares (2SLS) with analytical variance correction
    and Stock-Yogo weak instrument diagnostics.
    """

    COST_INSTRUMENT_KEYWORDS = [
        "cost", "unit_cost", "wholesale", "supplier", "cpi", "producer_price", "input_cost", "freight"
    ]

    @classmethod
    def detect_candidate_instruments(cls, df: pd.DataFrame, excluded: Optional[List[str]] = None) -> List[str]:
        """Scans tabular columns for candidate cost-shifter instruments."""
        excl = set(excluded or [])
        candidates = []
        for col in df.columns:
            if col in excl:
                continue
            col_l = col.lower()
            if any(k in col_l for k in cls.COST_INSTRUMENT_KEYWORDS) and pd.api.types.is_numeric_dtype(df[col]):
                candidates.append(col)
        return candidates

    @classmethod
    def fit(
        cls,
        df: pd.DataFrame,
        target_col: str,
        endogenous_col: str,
        instrument_col: str,
        control_cols: Optional[List[str]] = None,
        log_transform: bool = False,
    ) -> IV2SLSResult:
        """
        Executes Two-Stage Least Squares (2SLS).
        Stage 1: P = pi_0 + pi_1 * Z + pi_2 * X + v
        Stage 2: Y = beta_0 + beta_1 * P_hat + beta_2 * X + u
        """
        data = df.dropna(subset=[target_col, endogenous_col, instrument_col]).copy()
        n = len(data)
        if n < 20:
            raise ValueError(f"Insufficient sample size for 2SLS (N={n} < 20).")

        y_raw = data[target_col].values.astype(float)
        p_raw = data[endogenous_col].values.astype(float)
        z_raw = data[instrument_col].values.astype(float)

        # Optional log transform for constant elasticity interpretation: log(Y) ~ beta * log(P)
        if log_transform and np.all(y_raw > 0) and np.all(p_raw > 0):
            y = np.log(y_raw)
            p = np.log(p_raw)
            z = np.log(np.maximum(1e-4, z_raw))
        else:
            y = y_raw
            p = p_raw
            z = z_raw

        # Prepare controls matrix
        valid_controls = []
        X_controls = []
        if control_cols:
            for c in control_cols:
                if c in data.columns and c not in [target_col, endogenous_col, instrument_col]:
                    if pd.api.types.is_numeric_dtype(data[c]):
                        valid_controls.append(c)
                        X_controls.append(data[c].values.astype(float))

        # Design matrices
        ones = np.ones(n, dtype=np.float64)
        if X_controls:
            X_c_mat = np.ascontiguousarray(np.column_stack(X_controls), dtype=np.float64)
            W_stage1 = np.ascontiguousarray(np.column_stack([ones, z, X_c_mat]), dtype=np.float64)
            W_stage2 = np.ascontiguousarray(np.column_stack([ones, X_c_mat]), dtype=np.float64)
            W_ols = np.ascontiguousarray(np.column_stack([ones, p, X_c_mat]), dtype=np.float64)
        else:
            W_stage1 = np.ascontiguousarray(np.column_stack([ones, z]), dtype=np.float64)
            W_stage2 = np.ascontiguousarray(ones[:, None], dtype=np.float64)
            W_ols = np.ascontiguousarray(np.column_stack([ones, p]), dtype=np.float64)

        # -------------------------------------------------------------
        # 1. Naive OLS (for endogeneity comparison)
        # -------------------------------------------------------------
        beta_ols, _, _, _ = np.linalg.lstsq(W_ols, y, rcond=None)
        ols_slope = float(beta_ols[1])

        # -------------------------------------------------------------
        # 2. Stage 1: P on Z and X
        # -------------------------------------------------------------
        pi_hat, _, _, _ = np.linalg.lstsq(W_stage1, p, rcond=None)
        p_hat = np.dot(W_stage1, pi_hat)

        # First stage diagnostics (Testing H0: pi_1 = 0)
        p_res = p - p_hat
        ss_res_p = np.sum(p_res ** 2)
        ss_tot_p = np.sum((p - np.mean(p)) ** 2)
        r2_stage1 = float(1.0 - (ss_res_p / max(1e-9, ss_tot_p)))

        # Restricted model (without instrument Z)
        pi_rest, _, _, _ = np.linalg.lstsq(W_stage2, p, rcond=None)
        p_res_rest = p - np.dot(W_stage2, pi_rest)
        ss_res_rest = np.sum(p_res_rest ** 2)

        df_num = 1  # 1 instrument
        df_denom = max(1, n - W_stage1.shape[1])
        f_stat = float(((ss_res_rest - ss_res_p) / df_num) / (ss_res_p / df_denom))
        is_strong = bool(f_stat >= 10.0)

        # -------------------------------------------------------------
        # 3. Stage 2: Y on P_hat and X
        # -------------------------------------------------------------
        if X_controls:
            X_stage2 = np.ascontiguousarray(np.column_stack([ones, p_hat, X_c_mat]), dtype=np.float64)
            X_structural = np.ascontiguousarray(np.column_stack([ones, p, X_c_mat]), dtype=np.float64)
        else:
            X_stage2 = np.ascontiguousarray(np.column_stack([ones, p_hat]), dtype=np.float64)
            X_structural = np.ascontiguousarray(np.column_stack([ones, p]), dtype=np.float64)

        beta_iv, _, _, _ = np.linalg.lstsq(X_stage2, y, rcond=None)
        iv_slope = float(beta_iv[1])

        # Proper 2SLS Variance: calculate residuals using actual endogenous P, NOT P_hat
        structural_residuals = y - np.dot(X_structural, beta_iv)
        k = X_stage2.shape[1]
        sigma2 = np.sum(structural_residuals ** 2) / max(1, n - k)

        # Covariance matrix: sigma^2 * (X_hat' X_hat)^(-1)
        xtx_inv = np.linalg.pinv(np.dot(X_stage2.T, X_stage2))
        vcov = sigma2 * xtx_inv
        se_iv = float(np.sqrt(np.maximum(1e-9, vcov[1, 1])))

        # Inference
        t_stat = float(iv_slope / se_iv) if se_iv > 0 else 0.0
        p_val = float(2.0 * (1.0 - stats.norm.cdf(abs(t_stat))))
        
        z_90 = stats.norm.ppf(0.95)
        z_95 = stats.norm.ppf(0.975)
        ci_90 = (round(iv_slope - z_90 * se_iv, 4), round(iv_slope + z_90 * se_iv, 4))
        ci_95 = (round(iv_slope - z_95 * se_iv, 4), round(iv_slope + z_95 * se_iv, 4))

        # Check for meaningful endogeneity bias (|OLS - IV| > 1.0 * SE)
        bias_detected = abs(ols_slope - iv_slope) > (1.0 * se_iv)

        # Interpretation narrative
        direction = "negative (elastic demand)" if iv_slope < 0 else "positive (Veblen/Giffen effect)"
        strength_str = "Strong instrument" if is_strong else "Weak instrument alert"
        bias_str = "Naive OLS was biased by demand endogeneity" if bias_detected else "OLS and IV estimates align"

        interp = (
            f"2SLS using instrument '{instrument_col}' estimated causal slope beta_IV = {iv_slope:.4f} "
            f"(90% CI: [{ci_90[0]:.4f}, {ci_90[1]:.4f}]). "
            f"First-Stage F-Stat = {f_stat:.1f} ({strength_str}). "
            f"Naive OLS was {ols_slope:.4f} -> {bias_str}. Demand response is {direction}."
        )

        return IV2SLSResult(
            endogenous_variable=endogenous_col,
            instrument_variable=instrument_col,
            target_variable=target_col,
            controls_used=valid_controls,
            first_stage_f_stat=round(f_stat, 2),
            first_stage_r2=round(r2_stage1, 4),
            is_instrument_strong=is_strong,
            iv_coefficient=round(iv_slope, 4),
            ols_coefficient=round(ols_slope, 4),
            endogeneity_bias_detected=bias_detected,
            standard_error=round(se_iv, 4),
            t_statistic=round(t_stat, 3),
            p_value=round(p_val, 4),
            ci_90=ci_90,
            ci_95=ci_95,
            interpretation=interp,
        )
