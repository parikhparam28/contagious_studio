"""
tests/test_structural_sentinel.py - Unit & Integration Tests for Enterprise Structural Sentinel
"""

from pathlib import Path
import pandas as pd
from src.agents.router.supervisor import CausalSupervisorAgent
from src.core.profiler import DataProfiler
from src.structural.sentinel import CausalSentinel


def test_sentinel_detection():
    data_path = Path("data/processed/enterprise_sales_events.csv")
    assert data_path.exists(), "Enterprise dataset must exist"

    profile = DataProfiler.profile(data_path)
    assert profile.has_stockouts, "Must detect inventory stockouts"
    assert profile.has_distribution_shifts, "Must detect ACV distribution shifts"
    assert profile.has_buybox_issues, "Must detect marketplace Buy Box loss"
    assert profile.has_telemetry_glitches, "Must detect checkout latency/payment friction"
    assert profile.has_competitor_pricing, "Must detect competitor pricing"
    assert profile.has_product_launches, "Must detect new product launch"
    assert len(profile.structural_adjustments_needed) >= 5, "Should flag multiple structural adjustments"
    print("test_sentinel_detection passed!")


def test_sentinel_processing():
    df = pd.read_csv("data/processed/enterprise_sales_events.csv")
    df_sanitized, audit = CausalSentinel.process(df, target_col="sales")

    assert "is_stockout_censored" in df_sanitized.columns, "Must flag censored stockout periods"
    assert "sales_unconstrained_demand" in df_sanitized.columns, "Must compute unconstrained demand"
    assert "kernel_promo_pull_forward_echo" in df_sanitized.columns, "Must construct pantry loading echo kernel"
    assert "kernel_osborne_pre_launch_freeze" in df_sanitized.columns, "Must construct Osborne freeze kernel"
    assert "structural_relative_price_ratio" in df_sanitized.columns, "Must compute relative price ratio"
    assert len(audit.to_dict()) >= 5, "Audit log must contain all applied adjustments"
    print("test_sentinel_processing passed!")


def test_sentinel_end_to_end_routing():
    supervisor = CausalSupervisorAgent()
    data_path = "data/processed/enterprise_sales_events.csv"
    prompt = (
        "Perform a full causal sales attribution accounting for inventory stockouts, "
        "retail store expansions, and competitor moves."
    )

    result = supervisor.run_pipeline(data_path=data_path, prompt=prompt)
    plan = result["plan"]
    artifacts = result["artifacts"]

    # Verify that Step 1 is the structural sentinel agent
    step_1 = plan.steps[0]
    assert step_1.agent_name == "structural_sentinel_agent", "Step 1 must be structural_sentinel_agent"
    assert step_1.step_order == 1

    # Verify that the sentinel executed and produced an audit log
    sentinel_art = artifacts[1]
    assert sentinel_art.converged
    assert len(sentinel_art.metadata["audit_log"]) >= 5
    assert Path(sentinel_art.metadata["sanitized_data_path"]).exists()

    print("test_sentinel_end_to_end_routing passed!")


if __name__ == "__main__":
    test_sentinel_detection()
    test_sentinel_processing()
    test_sentinel_end_to_end_routing()
    print("All structural sentinel tests passed successfully.")
