"""
tests/test_pipeline.py - Integration Test for End-to-End Multi-Agent Pipeline
"""

from src.agents.router.supervisor import CausalSupervisorAgent


def test_end_to_end_pipeline():
    supervisor = CausalSupervisorAgent()
    data_path = "data/processed/national_sales_events.csv"
    prompt = (
        "Isolate the causal effect of the competitor stockout in June 2025, "
        "measure adstock carryover, decompose our annual sales, and benchmark against Robyn."
    )

    result = supervisor.run_pipeline(data_path=data_path, prompt=prompt)

    plan = result["plan"]
    artifacts = result["artifacts"]
    summary = result["summary"]

    assert len(plan.steps) >= 3, "Plan should include multiple orchestrated steps"
    assert len(artifacts) == len(plan.steps), "All planned steps must execute and emit artifacts"

    # All artifacts should be converged
    for step_order, art in artifacts.items():
        assert art.converged, f"Step {step_order} ({art.agent_name}) should converge"
        assert len(art.insights) > 0, f"Step {step_order} must produce insights"

    assert "Multi-Agent Causal Insight Summary" in summary
    assert "competitor_outage" in summary
    print("test_end_to_end_pipeline passed!")
    print("\n--- Pipeline Summary Output ---\n")
    print(summary)


if __name__ == "__main__":
    test_end_to_end_pipeline()
