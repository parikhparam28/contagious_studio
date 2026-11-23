"""
tests/test_router.py - Unit Tests for Router & Supervisor Decision Logic
"""

from pathlib import Path
from src.agents.router.supervisor import CausalSupervisorAgent
from src.core.profiler import DataProfiler


def test_shock_routing():
    supervisor = CausalSupervisorAgent()
    profile = DataProfiler.profile("data/processed/national_sales_events.csv")
    prompt = "What was the exact causal lift from the competitor outage in June 2025, and how did it affect our baseline?"
    
    plan = supervisor.plan(profile, prompt)
    libraries = [s.library for s in plan.steps]
    
    assert "causalpy" in libraries, "Must route to CausalPy for competitor outage shock"
    assert "pymc_marketing" in libraries, "Must route to PyMC-Marketing for single-geo baseline"
    
    # Check that CausalPy runs before PyMC-Marketing and hands off lift prior
    causalpy_step = next(s for s in plan.steps if s.agent_name == "causal_shock_agent")
    pymc_step = next(s for s in plan.steps if s.agent_name == "bayesian_mmm_agent")
    
    assert causalpy_step.step_order < pymc_step.step_order, "CausalPy must run before PyMC-Marketing"
    assert pymc_step.consumes_from_step == causalpy_step.step_order
    assert pymc_step.handoff_type == "lift_test_prior"
    print("test_shock_routing passed!")


def test_multigeo_routing():
    supervisor = CausalSupervisorAgent()
    profile = DataProfiler.profile("data/processed/multigeo_sales_events.csv")
    prompt = "Decompose regional sales trends and marketing ROI across all states"
    
    plan = supervisor.plan(profile, prompt)
    libraries = [s.library for s in plan.steps]
    
    assert "google_meridian" in libraries, "Must route multi-geo data to Google Meridian"
    assert "Google Meridian" in plan.primary_architecture
    print("test_multigeo_routing passed!")


def test_benchmark_routing():
    supervisor = CausalSupervisorAgent()
    profile = DataProfiler.profile("data/processed/national_sales_events.csv")
    prompt = "Run marketing mix modeling and benchmark the Bayesian posterior against Meta Robyn to check for divergence"
    
    plan = supervisor.plan(profile, prompt)
    libraries = [s.library for s in plan.steps]
    
    assert "robynpy" in libraries, "Must include Robyn benchmark"
    assert plan.benchmark_included
    print("test_benchmark_routing passed!")


def test_elasticity_routing():
    supervisor = CausalSupervisorAgent()
    profile = DataProfiler.profile("data/processed/national_sales_events.csv")
    prompt = "Calculate unconfounded price elasticity and promo sensitivity using Double ML"
    
    plan = supervisor.plan(profile, prompt)
    libraries = [s.library for s in plan.steps]
    
    assert "dowhy_econml" in libraries, "Must include DoWhy/EconML for price elasticity"
    print("test_elasticity_routing passed!")


if __name__ == "__main__":
    test_shock_routing()
    test_multigeo_routing()
    test_benchmark_routing()
    test_elasticity_routing()
    print("All router tests passed successfully.")
