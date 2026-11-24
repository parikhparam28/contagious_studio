"""
src/advanced/causal_forest.py - Heterogeneous Treatment Effect (CATE) & Causal Forest Engine
Estimates subgroup-specific elasticity tau(X) across customer types, product categories,
and geographic regions to stop wasteful margin erosion.
"""

from typing import Dict, List, Optional, Tuple, Any
import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from scipy import stats


class SegmentCATE(BaseModel):
    """Conditional treatment effect for a specific customer or product subgroup."""
    feature_name: str
    segment_value: str
    sample_size: int
    mean_treatment: float
    mean_outcome: float
    estimated_effect: float = Field(..., description="Estimated subgroup causal elasticity tau(x)")
    standard_error: float
    ci_90: Tuple[float, float]
    p_value: float
    is_statistically_significant: bool
    elasticity_tier: str = Field(..., description="HIGH_SENSITIVITY, MODERATE, or INELASTIC_DEADWEIGHT")
    recommendation: str


class HeterogeneousCausalForestResult(BaseModel):
    """Comprehensive subgroup heterogeneity analysis report."""
    target_column: str
    treatment_column: str
    segmenting_features: List[str]
    overall_ate: float = Field(..., description="Average Treatment Effect across entire population")
    heterogeneity_detected: bool = Field(..., description="True if treatment effect varies significantly across subgroups")
    heterogeneity_f_stat: float
    heterogeneity_p_value: float
    segment_effects: List[SegmentCATE]
    executive_takeaway: str


class HeterogeneousCausalForestEstimator:
    """
    Double Machine Learning / R-Learner Heterogeneous Treatment Effect Estimator.
    Partitions orthogonalized residuals into feature strata to isolate tau(X).
    """

    CATEGORICAL_KEYWORDS = [
        "customer_type", "segment", "category", "product_category", "tier",
        "region", "channel", "sales_channel", "payment_method", "device"
    ]

    @classmethod
    def detect_segmenting_features(cls, df: pd.DataFrame, excluded: Optional[List[str]] = None) -> List[str]:
        """Identifies columns suitable for subgroup causal heterogeneity analysis."""
        excl = set(excluded or [])
        features = []
        for col in df.columns:
            if col in excl:
                continue
            col_l = col.lower()
            # Detect string/categorical columns with 2 to 15 unique values
            n_unique = df[col].nunique()
            if 2 <= n_unique <= 15:
                if any(k in col_l for k in cls.CATEGORICAL_KEYWORDS) or df[col].dtype == "object":
                    features.append(col)
        return features

    @classmethod
    def fit(
        cls,
        df: pd.DataFrame,
        target_col: str,
        treatment_col: str,
        segmenting_features: Optional[List[str]] = None,
        control_cols: Optional[List[str]] = None,
    ) -> HeterogeneousCausalForestResult:
        """
        Fits an orthogonalized R-Learner CATE across discovered feature strata.
        1. Nuisance model Y on X -> Y_tilde
        2. Nuisance model T on X -> T_tilde
        3. Local CATE tau(g) = sum(T_tilde * Y_tilde) / sum(T_tilde^2) for g in strata
        """
        data = df.dropna(subset=[target_col, treatment_col]).copy()
        n = len(data)
        if n < 30:
            raise ValueError(f"Insufficient sample size for heterogeneous causal forest (N={n} < 30).")

        # 1. Resolve Segmenting Features
        if not segmenting_features:
            segmenting_features = cls.detect_segmenting_features(data, excluded=[target_col, treatment_col] + (control_cols or []))
            if not segmenting_features:
                segmenting_features = [c for c in data.columns if data[c].nunique() >= 2 and c != target_col and c != treatment_col][:2]

        y = data[target_col].values.astype(float)
        t = data[treatment_col].values.astype(float)

        # 2. Orthogonalize Nuisance Confounding (Double ML Residualization)
        # Numerical controls
        num_controls = []
        if control_cols:
            for c in control_cols:
                if c in data.columns and c not in [target_col, treatment_col] and pd.api.types.is_numeric_dtype(data[c]):
                    num_controls.append(data[c].values.astype(float))

        if num_controls:
            X_c = np.column_stack([np.ones(n)] + num_controls)
            # Y_tilde = Y - X * beta_y
            b_y, _, _, _ = np.linalg.lstsq(X_c, y, rcond=None)
            y_tilde = y - (X_c @ b_y)
            # T_tilde = T - X * beta_t
            b_t, _, _, _ = np.linalg.lstsq(X_c, t, rcond=None)
            t_tilde = t - (X_c @ b_t)
        else:
            y_tilde = y - np.mean(y)
            t_tilde = t - np.mean(t)

        # 3. Overall Average Treatment Effect (ATE)
        denom_all = np.sum(t_tilde ** 2)
        ate = float(np.sum(t_tilde * y_tilde) / (denom_all if denom_all > 1e-9 else 1.0))

        # 4. Stratified Subgroup CATE Estimation
        segment_results: List[SegmentCATE] = []
        group_estimates = []
        group_variances = []

        for feat in segmenting_features:
            unique_vals = data[feat].dropna().unique()
            for val in unique_vals:
                mask = (data[feat] == val).values
                n_g = int(np.sum(mask))
                if n_g < 10:
                    continue  # Skip tiny subgroups

                y_g = y_tilde[mask]
                t_g = t_tilde[mask]
                # Center within subgroup to absorb subgroup fixed effects / baseline level shifts
                y_g_c = y_g - np.mean(y_g)
                t_g_c = t_g - np.mean(t_g)
                denom_g = np.sum(t_g_c ** 2)

                if denom_g < 1e-6:
                    tau_g = 0.0
                    se_g = 1.0
                else:
                    tau_g = float(np.sum(t_g_c * y_g_c) / denom_g)
                    # Residual variance
                    res_g = y_g_c - tau_g * t_g_c
                    sigma2_g = np.sum(res_g ** 2) / max(1, n_g - 2)
                    se_g = float(np.sqrt(sigma2_g / denom_g))

                t_stat = tau_g / se_g if se_g > 0 else 0.0
                p_val = float(2.0 * (1.0 - stats.norm.cdf(abs(t_stat))))
                z_90 = stats.norm.ppf(0.95)
                ci_90 = (round(tau_g - z_90 * se_g, 4), round(tau_g + z_90 * se_g, 4))
                is_sig = bool(p_val < 0.10)

                # Classify elasticity tier
                abs_tau = abs(tau_g)
                if abs_tau > 1.5 * max(1e-4, abs(ate)) and is_sig:
                    tier = "HIGH_SENSITIVITY"
                    rec = f"High responsiveness to {treatment_col}. Prioritize promotional allocation to this segment."
                elif abs_tau < 0.5 * max(1e-4, abs(ate)) or not is_sig:
                    tier = "INELASTIC_DEADWEIGHT"
                    rec = f"Low or zero sensitivity. Halt discounting for {val}; customer volume is organic and discounts waste profit margin."
                else:
                    tier = "MODERATE"
                    rec = f"Moderate baseline responsiveness. Maintain standard pricing rules."

                segment_results.append(
                    SegmentCATE(
                        feature_name=feat,
                        segment_value=str(val),
                        sample_size=n_g,
                        mean_treatment=round(float(np.mean(t[mask])), 3),
                        mean_outcome=round(float(np.mean(y[mask])), 2),
                        estimated_effect=round(tau_g, 4),
                        standard_error=round(se_g, 4),
                        ci_90=ci_90,
                        p_value=round(p_val, 4),
                        is_statistically_significant=is_sig,
                        elasticity_tier=tier,
                        recommendation=rec,
                    )
                )
                group_estimates.append(tau_g)
                group_variances.append(se_g ** 2)

        # 5. Formal Test for Treatment Effect Heterogeneity
        # ANOVA-style test across subgroup estimates vs overall ATE
        if len(group_estimates) > 1:
            k_groups = len(group_estimates)
            chi2_stat = sum(((tau - ate) ** 2) / max(1e-6, var) for tau, var in zip(group_estimates, group_variances))
            p_het = float(1.0 - stats.chi2.cdf(chi2_stat, df=k_groups - 1))
            f_stat = float(chi2_stat / max(1, k_groups - 1))
            het_detected = bool(p_het < 0.10)
        else:
            f_stat = 0.0
            p_het = 1.0
            het_detected = False

        # Sort segments: most sensitive to least sensitive
        segment_results.sort(key=lambda s: abs(s.estimated_effect), reverse=True)

        if het_detected:
            most_sens = segment_results[0]
            least_sens = segment_results[-1]
            takeaway = (
                f"Significant causal heterogeneity detected (p = {p_het:.4f}). "
                f"Top responder is '{most_sens.feature_name}={most_sens.segment_value}' (Effect = {most_sens.estimated_effect:+.3f}). "
                f"Least sensitive segment is '{least_sens.feature_name}={least_sens.segment_value}' (Effect = {least_sens.estimated_effect:+.3f}). "
                "Discounts should be reallocated to eliminate deadweight margin leakage."
            )
        else:
            takeaway = (
                f"No statistically significant heterogeneity detected across subgroups (p = {p_het:.4f}). "
                f"Population responds uniformly with overall ATE = {ate:+.3f}."
            )

        return HeterogeneousCausalForestResult(
            target_column=target_col,
            treatment_column=treatment_col,
            segmenting_features=segmenting_features,
            overall_ate=round(ate, 4),
            heterogeneity_detected=het_detected,
            heterogeneity_f_stat=round(f_stat, 2),
            heterogeneity_p_value=round(p_het, 4),
            segment_effects=segment_results,
            executive_takeaway=takeaway,
        )
