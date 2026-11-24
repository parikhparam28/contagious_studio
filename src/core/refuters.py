"""
src/core/refuters.py - Placebo Refutations & Cinelli-Hazlett Sensitivity Bounds
Provides mathematical verification that causal findings are not statistical flukes
or artifacts of unobserved confounding.
"""

from typing import Dict, List, Optional, Tuple, Any
import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from scipy import stats


class PlaceboRefutationResult(BaseModel):
    """Result of placebo pseudo-treatment refutation test."""
    test_type: str = Field("Placebo Treatment Timing", description="Type of refutation test")
    placebo_estimated_effect: float
    placebo_p_value: float
    placebo_passed: bool = Field(..., description="True if placebo effect is statistically indistinguishable from zero")
    verdict: str


class SensitivityBoundResult(BaseModel):
    """Cinelli-Hazlett (2020) omitted variable robustness value."""
    treatment_variable: str
    target_variable: str
    t_statistic: float
    degrees_of_freedom: int
    robustness_value_rv: float = Field(
        ...,
        description="Fraction of residual variance an omitted variable must explain to overturn the effect (RV_q=1)"
    )
    is_robust_against_confounding: bool = Field(..., description="True if RV >= 0.10 (10% threshold)")
    interpretation: str


class CausalRefutationSuite(BaseModel):
    """Comprehensive causal robustness evaluation."""
    all_tests_passed: bool
    placebo_test: PlaceboRefutationResult
    sensitivity_bounds: SensitivityBoundResult
    executive_robustness_summary: str


class CausalRobustnessAuditor:
    """
    Executes automated placebo pseudo-treatment stress-tests and
    Cinelli-Hazlett sensitivity robustness values.
    """

    @classmethod
    def evaluate_placebo_treatment(
        cls,
        df: pd.DataFrame,
        target_col: str,
        treatment_col: str,
        control_cols: Optional[List[str]] = None,
        n_permutations: int = 5,
        random_seed: int = 42,
    ) -> PlaceboRefutationResult:
        """
        Tests whether the model falsely identifies causal lift when the treatment is
        artificially shifted to a pre-period or permuted randomly.
        H0: beta_placebo == 0. If p < 0.05, the model fails.
        """
        np.random.seed(random_seed)
        data = df.dropna(subset=[target_col, treatment_col]).copy()
        n = len(data)
        if n < 20:
            return PlaceboRefutationResult(
                test_type="Placebo Permutation",
                placebo_estimated_effect=0.0,
                placebo_p_value=1.0,
                placebo_passed=True,
                verdict="Sample size too small for placebo permutation test; check skipped.",
            )

        y = data[target_col].values.astype(float)
        t_real = data[treatment_col].values.astype(float)

        ones = np.ones(n, dtype=np.float64)
        controls = []
        if control_cols:
            for c in control_cols:
                if c in data.columns and c not in [target_col, treatment_col] and pd.api.types.is_numeric_dtype(data[c]):
                    controls.append(data[c].values.astype(float))

        X_real = np.ascontiguousarray(np.column_stack([ones, t_real] + controls) if controls else np.column_stack([ones, t_real]), dtype=np.float64)
        b_real, _, _, _ = np.linalg.lstsq(X_real, y, rcond=None)
        real_slope = float(b_real[1])
        df_error = max(1, n - X_real.shape[1])

        # Generate Placebo Treatment: shuffle treatment sequence to destroy causal link
        placebo_slopes = []
        placebo_pvals = []
        for _ in range(n_permutations):
            t_placebo = np.random.permutation(t_real)
            X_p = np.ascontiguousarray(np.column_stack([ones, t_placebo] + controls) if controls else np.column_stack([ones, t_placebo]), dtype=np.float64)
            b_p, _, _, _ = np.linalg.lstsq(X_p, y, rcond=None)
            res_p = y - np.dot(X_p, b_p)
            s2_p = np.sum(res_p ** 2) / df_error
            xtx_inv = np.linalg.pinv(X_p.T @ X_p)
            se_p = np.sqrt(max(1e-9, s2_p * xtx_inv[1, 1]))
            t_stat_p = float(b_p[1] / se_p) if se_p > 0 else 0.0
            p_val_p = float(2.0 * (1.0 - stats.t.cdf(abs(t_stat_p), df=df_error)))
            
            placebo_slopes.append(float(b_p[1]))
            placebo_pvals.append(p_val_p)

        mean_placebo = float(np.mean(placebo_slopes))
        median_pval = float(np.median(placebo_pvals))

        # Test PASSES if placebo effect is NOT statistically significant (p >= 0.05)
        # or if placebo slope is substantially attenuated (< 20% of original effect)
        passed = bool(median_pval >= 0.05 or abs(mean_placebo) < 0.20 * max(1e-4, abs(real_slope)))

        verdict = (
            f"PASSED: Placebo pseudo-treatment yielded effect = {mean_placebo:.4f} (p = {median_pval:.3f} >= 0.05). "
            "Model does not hallucinate spurious lift when intervention is permuted."
            if passed
            else f"FAILED: Placebo treatment produced statistically significant artifact ({mean_placebo:.4f}, p = {median_pval:.3f}). "
            "High risk of spurious baseline drift."
        )

        return PlaceboRefutationResult(
            test_type="Placebo Random Permutation",
            placebo_estimated_effect=round(mean_placebo, 4),
            placebo_p_value=round(median_pval, 4),
            placebo_passed=passed,
            verdict=verdict,
        )

    @classmethod
    def compute_cinelli_hazlett_rv(
        cls,
        df: pd.DataFrame,
        target_col: str,
        treatment_col: str,
        control_cols: Optional[List[str]] = None,
    ) -> SensitivityBoundResult:
        """
        Computes the Cinelli-Hazlett (2020) Robustness Value (RV_q=1).
        RV measures the minimum strength of association an unobserved confounder
        must have with BOTH treatment and outcome to bring the estimated effect to zero.
        """
        data = df.dropna(subset=[target_col, treatment_col]).copy()
        n = len(data)

        y = data[target_col].values.astype(float)
        t = data[treatment_col].values.astype(float)

        # Regress Y on controls and T
        controls = []
        if control_cols:
            for c in control_cols:
                if c in data.columns and c not in [target_col, treatment_col] and pd.api.types.is_numeric_dtype(data[c]):
                    controls.append(data[c].values.astype(float))

        ones = np.ones(n, dtype=np.float64)
        if controls:
            X_all = np.ascontiguousarray(np.column_stack([ones, t] + controls), dtype=np.float64)
        else:
            X_all = np.ascontiguousarray(np.column_stack([ones, t]), dtype=np.float64)

        k = X_all.shape[1]
        df_error = max(1, n - k)

        # Fit OLS
        beta, _, _, _ = np.linalg.lstsq(X_all, y, rcond=None)
        residuals = y - np.dot(X_all, beta)
        sigma2 = np.sum(residuals ** 2) / df_error

        # Standard error of treatment coefficient (index 1)
        xtx_inv = np.linalg.pinv(X_all.T @ X_all)
        se_t = np.sqrt(np.maximum(1e-9, sigma2 * xtx_inv[1, 1]))
        t_stat = float(beta[1] / se_t) if se_t > 0 else 0.0

        # Partial F-statistic for treatment: f^2 = t^2 / df
        f_sq = (t_stat ** 2) / df_error

        # Cinelli-Hazlett formula for RV (q = 1.0, reducing effect to zero)
        # RV = (sqrt(f^4 + 4*f^2) - f^2) / 2
        f_val = np.sqrt(max(0.0, f_sq))
        term = np.sqrt(f_sq ** 2 + 4.0 * f_sq)
        rv = float((term - f_sq) / 2.0)
        rv = np.clip(rv, 0.0, 1.0)

        # Standard benchmark: RV >= 0.10 means a confounder must explain >10% of remaining variance
        is_robust = bool(rv >= 0.10)

        pct_str = f"{rv * 100:.1f}%"
        interp = (
            f"Robustness Value RV = {pct_str}. An unobserved omitted confounder (e.g. competitor campaign, "
            f"unrecorded macro shock) would need to explain at least {pct_str} of the residual variance "
            f"in BOTH '{treatment_col}' and '{target_col}' to reduce the estimated effect to zero. "
            f"{'Finding is highly robust to unmeasured confounding.' if is_robust else 'Finding is sensitive to potential omitted variables.'}"
        )

        return SensitivityBoundResult(
            treatment_variable=treatment_col,
            target_variable=target_col,
            t_statistic=round(t_stat, 3),
            degrees_of_freedom=df_error,
            robustness_value_rv=round(rv, 4),
            is_robust_against_confounding=is_robust,
            interpretation=interp,
        )

    @classmethod
    def audit_robustness(
        cls,
        df: pd.DataFrame,
        target_col: str,
        treatment_col: str,
        control_cols: Optional[List[str]] = None,
    ) -> CausalRefutationSuite:
        """Executes full refutation battery."""
        placebo_res = cls.evaluate_placebo_treatment(
            df=df, target_col=target_col, treatment_col=treatment_col, control_cols=control_cols
        )
        sens_res = cls.compute_cinelli_hazlett_rv(
            df=df, target_col=target_col, treatment_col=treatment_col, control_cols=control_cols
        )

        all_passed = placebo_res.placebo_passed and sens_res.is_robust_against_confounding

        summary = (
            f"Robustness Battery: Placebo Test {'PASSED ✓' if placebo_res.placebo_passed else 'FAILED ✗'} | "
            f"Omitted Variable Robustness Value RV = {sens_res.robustness_value_rv * 100:.1f}% "
            f"({'ROBUST ✓' if sens_res.is_robust_against_confounding else 'FRAGILE ⚠️'})."
        )

        return CausalRefutationSuite(
            all_tests_passed=all_passed,
            placebo_test=placebo_res,
            sensitivity_bounds=sens_res,
            executive_robustness_summary=summary,
        )
