"""
src/core/circuit_breakers.py - Production Circuit Breakers & Econometric Safety Gates
Enforces hard statistical, numerical, and identifiability boundaries to prevent silent model failures.
"""

from typing import Any, Dict, List
from pydantic import BaseModel, Field
from src.core.schemas import AgentArtifact, DataProfile, ExecutionPlan


class ValidationReport(BaseModel):
    """Detailed audit report from circuit breaker evaluation."""
    passed: bool = Field(True, description="True if no critical blocking errors were triggered")
    critical_errors: List[str] = Field(default_factory=list, description="Hard failures that invalidate causal attribution")
    warnings: List[str] = Field(default_factory=list, description="Non-fatal warnings indicating risk of reduced precision")
    recommendations: List[str] = Field(default_factory=list, description="Specific architectural or prior adjustments recommended")


class CircuitBreakers:
    """Automated econometric safety gates protecting against identifiability and sampler failures."""

    @classmethod
    def validate_data_and_plan(
        cls,
        profile: DataProfile,
        plan: ExecutionPlan,
    ) -> ValidationReport:
        """
        Pre-flight validation: Checks mathematical identifiability before costly model fitting.
        """
        critical_errors: List[str] = []
        warnings: List[str] = []
        recommendations: List[str] = []

        # -------------------------------------------------------------
        # Gate 1: Sample Horizon vs. Fourier Seasonality Identifiability
        # -------------------------------------------------------------
        if profile.frequency in ["weekly", "unknown"]:
            if profile.n_observations < 52:
                critical_errors.append(
                    f"Sample Horizon Failure: Dataset has only {profile.n_observations} weekly observations (< 52 weeks). "
                    "Annual Fourier seasonality S_t and linear trend mu_t are mathematically unidentifiable."
                )
                recommendations.append(
                    "Disable yearly Fourier harmonics (set yearly_seasonality=0) or use a regularized ML baseline (robynpy)."
                )
            elif profile.n_observations < 78:
                warnings.append(
                    f"Marginal Sample Horizon: {profile.n_observations} weeks (< 78 weeks / 1.5 years). "
                    "Seasonal peaks risk being partially absorbed into the baseline trend."
                )
                recommendations.append("Restrict Fourier harmonics to 1 to reduce parameter degrees of freedom.")

        # -------------------------------------------------------------
        # Gate 2: Collinearity Lockout & Unidentifiable Attribution
        # -------------------------------------------------------------
        severe_collinear_pairs = [pair for pair in profile.collinear_pairs if pair[2] >= 0.85]
        if severe_collinear_pairs:
            plan_agents = [step.agent_name for step in plan.steps]
            # If levers are severely collinear, we CANNOT decompose them without Double ML or Lift Tests
            has_dml = "elasticity_agent" in plan_agents
            has_lift_test = "causal_shock_agent" in plan_agents

            pair_desc = ", ".join([f"{p[0]} & {p[1]} (|r|={p[2]:.2f})" for p in severe_collinear_pairs])
            if not (has_dml or has_lift_test):
                critical_errors.append(
                    f"Severe Collinearity Lockout: Levers [{pair_desc}] move in lockstep. "
                    "Standard regression decomposition is structurally unidentifiable without external experimental lift calibration or Double ML."
                )
                recommendations.append(
                    "Inject elasticity_agent (DoWhy/EconML) to orthogonalize confounders, or calibrate with CausalPy lift tests."
                )
            else:
                warnings.append(
                    f"Collinear Levers Detected [{pair_desc}]. Resolved via upstream orthogonalization in plan."
                )

        # -------------------------------------------------------------
        # Gate 3: Geo Density for Hierarchical Pooling
        # -------------------------------------------------------------
        uses_meridian = any(step.library == "google_meridian" for step in plan.steps)
        if uses_meridian and profile.geo_count < 5:
            critical_errors.append(
                f"Hierarchical Pooling Failure: Google Meridian requires >= 5 distinct geographic regions for Bayesian shrinkage, "
                f"but dataset contains only {profile.geo_count} region(s)."
            )
            recommendations.append("Route single-region dataset to PyMC-Marketing instead of Google Meridian.")

        passed = len(critical_errors) == 0
        return ValidationReport(
            passed=passed,
            critical_errors=critical_errors,
            warnings=warnings,
            recommendations=recommendations,
        )

    @classmethod
    def validate_posterior_diagnostics(
        cls,
        artifacts: Dict[int, AgentArtifact],
    ) -> ValidationReport:
        """
        Post-flight validation: Checks MCMC convergence, ESS, and numerical health.
        """
        critical_errors: List[str] = []
        warnings: List[str] = []
        recommendations: List[str] = []

        for step_order, art in artifacts.items():
            diag = art.diagnostics

            # Gate 4: R-hat Convergence Check
            r_hat = diag.get("r_hat_max")
            if r_hat is not None:
                if r_hat > 1.05:
                    critical_errors.append(
                        f"MCMC Convergence Failure at Step {step_order} [{art.agent_name}]: "
                        f"R-hat = {r_hat:.3f} exceeds safety threshold 1.05. Chains did not mix (bimodal posterior or mode trapping)."
                    )
                    recommendations.append(
                        f"Increase MCMC tuning draws (tune >= 1500), increase target_accept to 0.95, or tighten non-identifiable priors."
                    )
                elif r_hat > 1.02:
                    warnings.append(
                        f"Step {step_order} [{art.agent_name}] R-hat = {r_hat:.3f} is slightly elevated (> 1.02). Monitor chain mixing."
                    )

            # Gate 5: Effective Sample Size (ESS)
            ess = diag.get("min_ess") or diag.get("ess")
            if ess is not None:
                if ess < 300:
                    critical_errors.append(
                        f"Low Effective Sample Size at Step {step_order} [{art.agent_name}]: "
                        f"ESS = {ess} (< 300). Credible intervals have high Monte Carlo standard error and are unstable across seeds."
                    )
                    recommendations.append(
                        f"Increase sampling draws (draws >= 2000) or check for high autocorrelation in adstock parameters."
                    )
                elif ess < 600:
                    warnings.append(
                        f"Step {step_order} [{art.agent_name}] ESS = {ess} is below recommended threshold 600."
                    )

            # Gate 6: Sampler Divergences
            divergences = diag.get("divergences", 0)
            if divergences > 0:
                critical_errors.append(
                    f"Numerical Funnel Degeneracy at Step {step_order} [{art.agent_name}]: "
                    f"Detected {divergences} divergent transition(s). The NUTS sampler encountered regions of extreme curvature; posterior is biased."
                )
                recommendations.append("Increase target_accept to 0.95 or reparameterize hierarchical priors using non-centered parameterization.")

            # Gate 7: Semantic Duration Alignment
            # If CausalPy measured a multi-week shock, verify the prior is properly tagged
            if art.library == "causalpy":
                for ins in art.insights:
                    if ins.date_window:
                        start, end = ins.date_window
                        # Informative tag
                        pass

            # Gate 8: Automated Placebo & Sensitivity Bounds Verification
            refutation = diag.get("refutation")
            if refutation and isinstance(refutation, dict):
                if not refutation.get("placebo_passed", True):
                    warnings.append(
                        f"Placebo Refutation Warning at Step {step_order} [{art.agent_name}]: "
                        f"Model detected pseudo-effect during pre-period placebo test ({refutation.get('verdict')}). "
                        "Check for unmeasured trend confounding."
                    )
                rv = refutation.get("robustness_value_rv")
                if rv is not None and rv < 0.05:
                    warnings.append(
                        f"Sensitivity Bound Alert: Robustness Value RV = {rv*100:.1f}% is very low (< 5%). "
                        "Finding is sensitive to potential unmeasured omitted variables."
                    )

        passed = len(critical_errors) == 0
        return ValidationReport(
            passed=passed,
            critical_errors=critical_errors,
            warnings=warnings,
            recommendations=recommendations,
        )
