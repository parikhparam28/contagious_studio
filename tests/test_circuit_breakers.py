"""
tests/test_circuit_breakers.py - Unit & Edge-Case Tests for Circuit Breakers and Failure Defense
"""

import numpy as np
import pandas as pd
from src.core.circuit_breakers import CircuitBreakers
from src.core.schemas import AgentArtifact, DataProfile, ExecutionPlan, PlanStep
from src.structural.sentinel import CausalSentinel


def test_bounded_stockout_demand():
    """
    Test that a catastrophic drop in in-stock rate during a quiet period
    does NOT trigger a small-base division explosion (capped at +3 sigma).
    """
    n = 50
    # Quiet period baseline: ~10 units/week with small variance
    sales = np.full(n, 10.0)
    in_stock = np.ones(n)
    # Week 25: supply collapses to 2% availability
    in_stock[25] = 0.02
    # If uncapped, 10 / 0.02 = 500 units (a 50x explosion!)

    df = pd.DataFrame({
        "date": pd.date_range("2024-01-01", periods=n, freq="W-MON"),
        "sales": sales,
        "in_stock_rate": in_stock
    })

    df_sanitized, audit = CausalSentinel.process(df, target_col="sales")
    
    reconstructed_val = df_sanitized.loc[25, "sales_unconstrained_demand"]
    # With +3 sigma capping, reconstructed demand should be strictly bounded (<< 500)
    assert reconstructed_val < 50.0, f"Demand exploded to {reconstructed_val}, should be bounded by +3σ baseline"
    assert reconstructed_val >= 10.0, "Demand should not be lower than observed sales"
    print(f"test_bounded_stockout_demand passed! (Reconstructed: {reconstructed_val} vs uncapped 500.0)")


def test_collinearity_lockout_gate():
    """
    Test that severe collinearity (|r| >= 0.85) without DML or lift-test calibration
    triggers a hard pre-flight circuit-breaker failure.
    """
    profile = DataProfile(
        n_observations=104,
        date_min="2024-01-01",
        date_max="2025-12-29",
        duration_days=728,
        frequency="weekly",
        geo_count=1,
        is_multi_geo=False,
        lever_columns=["lever_ads", "lever_promo"],
        collinear_pairs=[("lever_ads", "lever_promo", 0.94)],
        high_collinearity=True
    )

    # Plan with ONLY PyMC-Marketing (no DML, no lift tests)
    bad_plan = ExecutionPlan(
        rationale="Unsafe plan without collinearity resolution",
        primary_architecture="PyMC-Marketing",
        steps=[
            PlanStep(
                step_order=1,
                agent_name="bayesian_mmm_agent",
                library="pymc_marketing",
                role="Decomposition",
                environment="env-bayes"
            )
        ]
    )

    report = CircuitBreakers.validate_data_and_plan(profile, bad_plan)
    assert not report.passed, "Plan must fail pre-flight validation due to unaddressed severe collinearity"
    assert any("Severe Collinearity Lockout" in err for err in report.critical_errors)
    print("test_collinearity_lockout_gate passed!")


def test_sample_horizon_gate():
    """
    Test that a time series with < 52 weeks triggers a critical failure
    for Fourier annual seasonality.
    """
    short_profile = DataProfile(
        n_observations=26,  # 6 months only
        date_min="2024-01-01",
        date_max="2024-06-24",
        duration_days=175,
        frequency="weekly",
        geo_count=1,
        is_multi_geo=False,
        lever_columns=["lever_ads"]
    )
    plan = ExecutionPlan(
        rationale="Short horizon plan",
        primary_architecture="PyMC-Marketing",
        steps=[PlanStep(step_order=1, agent_name="bayesian_mmm_agent", library="pymc_marketing", role="MMM")]
    )

    report = CircuitBreakers.validate_data_and_plan(short_profile, plan)
    assert not report.passed, "Short horizon must trigger critical error"
    assert any("Sample Horizon Failure" in err for err in report.critical_errors)
    print("test_sample_horizon_gate passed!")


def test_mcmc_sampler_quality_gate():
    """
    Test that MCMC convergence failures (R-hat > 1.05 or ESS < 300) are flagged and rejected.
    """
    # 1. Unconverged Artifact (R-hat = 1.14)
    bad_artifact = AgentArtifact(
        run_id="run_fail_01",
        agent_name="bayesian_mmm_agent",
        library="pymc_marketing",
        converged=False,
        diagnostics={"r_hat_max": 1.14, "min_ess": 180, "divergences": 12}
    )

    report = CircuitBreakers.validate_posterior_diagnostics({1: bad_artifact})
    assert not report.passed, "Posterior validation must fail for R-hat > 1.05, low ESS, and divergences"
    assert any("R-hat" in err for err in report.critical_errors)
    assert any("Effective Sample Size" in err for err in report.critical_errors)
    assert any("divergent transition" in err for err in report.critical_errors)
    print("test_mcmc_sampler_quality_gate passed!")


if __name__ == "__main__":
    test_bounded_stockout_demand()
    test_collinearity_lockout_gate()
    test_sample_horizon_gate()
    test_mcmc_sampler_quality_gate()
    print("All circuit-breaker safety tests passed successfully.")
