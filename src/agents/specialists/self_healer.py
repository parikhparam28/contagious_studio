"""
src/agents/specialists/self_healer.py - Automated Remediation & Self-Healing Agent
Ingests vulnerability audit reports and programmatically repairs data, orthogonalizes contaminated factors,
smooths volatile parameters, and recalibrates sector configurations.
"""

from pathlib import Path
from typing import Any, Dict, Optional
import pandas as pd

from src.agents.base import BaseCausalAgent, AgentRegistry
from src.core.schemas import AgentArtifact, CausalInsight, DataProfile
from src.reliability.audit_engine import VulnerabilityAuditEngine, VulnerabilityReport
from src.reliability.healing_engine import SelfHealingEngine


@AgentRegistry.register
class SelfHealerAgent(BaseCausalAgent):
    name = "self_healer_agent"
    library = "pymc_marketing"
    environment = "env-bayes"
    description = (
        "Self-Healing & Remediation Agent. Programmatically corrects pipeline vulnerabilities: "
        "orthogonalizes contaminated factors, applies shrinkage to noisy Kalman parameters, "
        "adapts cross-sector replenishment horizons, and injects exploration budget safeguards."
    )

    def can_handle(self, profile: DataProfile, prompt: str) -> bool:
        keywords = ["heal", "remediate", "correct", "repair", "fix", "self-healing", "robust"]
        return any(k in prompt.lower() for k in keywords)

    def execute(
        self,
        data_path: str,
        role: str,
        upstream_artifact: Optional[AgentArtifact] = None,
        parameters: Optional[Dict[str, Any]] = None,
    ) -> AgentArtifact:
        p = Path(data_path)
        df = pd.read_parquet(p) if p.suffix.lower() in [".parquet", ".pq"] else pd.read_csv(p)

        from src.core.profiler import DataProfiler
        from src.agents.router.rules import CausalRoutingRules

        profile = DataProfiler.profile(df)
        plan = CausalRoutingRules.evaluate(profile, "remediate")

        # Ingest upstream audit report if available, else run audit
        audit_report = None
        if upstream_artifact and "report" in upstream_artifact.metadata:
            audit_report = VulnerabilityReport(**upstream_artifact.metadata["report"])
        else:
            sector_override = parameters.get("sector") if parameters else None
            audit_report = VulnerabilityAuditEngine.audit(df, profile, plan, sector_override=sector_override)

        # Execute programmatic healing
        df_healed, plan_healed, actions = SelfHealingEngine.heal(df, plan, audit_report)

        out_path = Path("artifacts/self_healed_production_dataset.csv")
        df_healed.to_csv(out_path, index=False)

        insights = []
        for act in actions:
            insights.append(
                CausalInsight(
                    driver_name=f"Healed: {act['action']}",
                    driver_type="organic_baseline",
                    estimated_lift=0.0,
                    ci_lower_90=0.0,
                    ci_upper_90=0.0,
                    statistically_significant=True,
                    interpretation=f"{act['details']} -> {act['benefit']}",
                )
            )

        return AgentArtifact(
            run_id="self_healer_01",
            agent_name=self.name,
            library=self.library,
            converged=True,
            diagnostics={
                "actions_count": len(actions),
                "sector": audit_report.detected_sector,
                "sanitized_rows": len(df_healed),
            },
            insights=insights,
            calibration_artifact_path=str(out_path),
            metadata={
                "role": role,
                "healed_actions": actions,
                "sanitized_data_path": str(out_path),
            },
        )
