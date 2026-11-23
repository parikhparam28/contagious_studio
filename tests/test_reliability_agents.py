"""
tests/test_reliability_agents.py - Tests for Multi-Sector Auditor & Self-Healing Agents
"""

import numpy as np
import pandas as pd
from src.core.profiler import DataProfiler
from src.agents.router.rules import CausalRoutingRules
from src.agents.router.supervisor import CausalSupervisorAgent
from src.reliability.sector_profiles import SectorDetector, SECTOR_PROFILES
from src.reliability.audit_engine import VulnerabilityAuditEngine
from src.reliability.healing_engine import SelfHealingEngine


def test_sector_detection():
    """Test auto-detection of enterprise industry sectors."""
    assert SectorDetector.detect(["date", "sales", "mql", "sql", "arr"]) == "b2b_saas"
    assert SectorDetector.detect(["date", "sales", "kyc", "approval_rate", "loan_amount"]) == "fintech_finance"
    assert SectorDetector.detect(["date", "sales", "dealer_id", "model_year", "financing_apr"]) == "automotive_durables"
    assert SectorDetector.detect(["date", "sales", "acv_pct", "store_count"]) == "cpg_fmcg"
    assert SectorDetector.detect(["date", "sales", "buybox_share", "add_to_cart"]) == "ecommerce_d2c"
    print("test_sector_detection passed across all 5 sectors!")


def test_vulnerability_audit_and_healing():
    """
    Test that the Auditor identifies factor contamination and starvation,
    and the Self-Healer programmatically orthogonalizes and repairs the data.
    """
    n = 60
    np.random.seed(42)
    ads = np.random.uniform(500, 1000, n)
    
    # Contaminated factor: heavily correlated with internal ads (r ~ 0.85)
    f_contaminated = 0.85 * (ads - np.mean(ads)) / np.std(ads) + np.random.normal(0, 0.2, n)
    # Channel 2 is starved: spend is 0 for 50 periods
    starved_channel = np.zeros(n)
    starved_channel[55:] = 100.0

    df = pd.DataFrame({
        "date": pd.date_range("2024-01-01", periods=n, freq="W-MON"),
        "sales": 10000 + 3.0 * ads,
        "lever_paid_search": ads,
        "lever_tiktok": starved_channel,
        "latent_unobserved_shock_factor": f_contaminated
    })

    profile = DataProfiler.profile(df)
    plan = CausalRoutingRules.evaluate(profile, "audit and heal")

    # 1. Auditor Probes
    audit_report = VulnerabilityAuditEngine.audit(df, profile, plan)
    categories = [f.category for f in audit_report.findings]

    assert "Factor Semantic Contamination" in categories, "Must detect contaminated factor"
    assert "Channel Starvation Death Spiral" in categories, "Must detect starved channel"
    print(f"test_vulnerability_audit passed! (Health Score: {audit_report.system_health_score}/100, Findings: {len(audit_report.findings)})")

    # 2. Self-Healer Repairs
    df_healed, plan_healed, actions = SelfHealingEngine.heal(df, plan, audit_report)
    action_names = [a["action"] for a in actions]

    assert "Factor Orthogonalization Projection" in action_names, "Must execute orthogonalization projection"
    assert "Epsilon Exploration Budget Safeguard" in action_names, "Must inject exploration reserve"

    # Verify that healed factor is now orthogonal to internal lever (correlation ~ 0.0)
    f_clean = df_healed["latent_unobserved_shock_factor"].values
    corr_after = abs(float(np.corrcoef(f_clean, ads)[0, 1]))
    assert corr_after < 0.05, f"Expected near-zero correlation after orthogonalization, got {corr_after:.4f}"
    print(f"test_vulnerability_healing passed! (Contamination correlation purged from 0.85 to {corr_after:.4f})")


def test_end_to_end_audit_and_healing_pipeline():
    """
    Test running the entire supervisor pipeline with proactive audit & self-healing enabled.
    """
    supervisor = CausalSupervisorAgent()
    data_path = "data/processed/enterprise_sales_events.csv"
    prompt = (
        "Perform full causal attribution with autonomous system vulnerability audit "
        "and self-healing remediation across the e-commerce sector."
    )

    result = supervisor.run_pipeline(
        data_path=data_path,
        prompt=prompt,
        audit_and_heal=True,
        sector="ecommerce_d2c",
    )

    assert result["audit_artifact"] is not None, "Must produce audit artifact"
    assert result["healing_artifact"] is not None, "Must produce healing artifact"

    summary = result["summary"]
    assert "Proactive System Audit & Self-Healing" in summary
    assert "E-Commerce & Direct-to-Consumer" in summary
    assert "Sector Physics Adaptation" in summary
    print("test_end_to_end_audit_and_healing_pipeline passed!")


if __name__ == "__main__":
    test_sector_detection()
    test_vulnerability_audit_and_healing()
    test_end_to_end_audit_and_healing_pipeline()
    print("All multi-sector reliability tests passed successfully.")
