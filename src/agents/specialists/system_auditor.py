"""
src/agents/specialists/system_auditor.py - Red-Team System Auditor Agent
Probes the pipeline, data, and models for second-order causal failure modes across multiple industry sectors.
"""

from pathlib import Path
from typing import Any, Dict, Optional
import pandas as pd

from src.agents.base import BaseCausalAgent, AgentRegistry
from src.core.schemas import AgentArtifact, CausalInsight, DataProfile
from src.reliability.audit_engine import VulnerabilityAuditEngine


@AgentRegistry.register
class SystemAuditorAgent(BaseCausalAgent):
    name = "system_auditor_agent"
    library = "pymc_marketing"
    environment = "env-bayes"
    description = (
        "Red-Team Vulnerability Auditor Agent. Actively probes for second-order failure modes: "
        "factor contamination, Kalman noise over-tracking, exploration starvation, "
        "Goodhart's law gaming, and cross-sector instrumentation gaps."
    )

    def can_handle(self, profile: DataProfile, prompt: str) -> bool:
        keywords = ["audit", "vulnerability", "failure", "reliability", "check", "red team", "probe"]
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

        # Profile on data
        from src.core.profiler import DataProfiler
        profile = DataProfiler.profile(df)

        from src.agents.router.rules import CausalRoutingRules
        plan = CausalRoutingRules.evaluate(profile, "audit")

        # Run vulnerability probe
        sector_override = parameters.get("sector") if parameters else None
        report = VulnerabilityAuditEngine.audit(
            df=df,
            profile=profile,
            plan=plan,
            sector_override=sector_override,
        )

        insights = []
        for finding in report.findings:
            insights.append(
                CausalInsight(
                    driver_name=f"Vulnerability: {finding.category}",
                    driver_type="organic_baseline",
                    estimated_lift=0.0,
                    ci_lower_90=0.0,
                    ci_upper_90=0.0,
                    statistically_significant=True,
                    interpretation=f"[{finding.severity}] {finding.description} -> Remediation: {finding.remediation_required}",
                )
            )

        return AgentArtifact(
            run_id="system_audit_01",
            agent_name=self.name,
            library=self.library,
            converged=True,
            diagnostics={
                "detected_sector": report.detected_sector,
                "sector_name": report.sector_name,
                "system_health_score": report.system_health_score,
                "is_production_ready": report.is_production_ready,
                "findings_count": len(report.findings),
            },
            insights=insights,
            calibration_artifact_path="",
            metadata={
                "role": role,
                "report": report.model_dump(),
            },
        )
