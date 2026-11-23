"""
src/agents/specialists/structural_sentinel.py - Enterprise Structural Sentinel Agent
Reconstructs latent demand and sanitizes operational confounders before econometric modeling.
"""

from pathlib import Path
from typing import Any, Dict, Optional
import pandas as pd

from src.agents.base import BaseCausalAgent, AgentRegistry
from src.core.schemas import AgentArtifact, CausalInsight, DataProfile
from src.structural.sentinel import CausalSentinel


@AgentRegistry.register
class StructuralSentinelAgent(BaseCausalAgent):
    name = "structural_sentinel_agent"
    library = "pymc_marketing"  # Base statistical contract
    environment = "env-bayes"
    description = (
        "Pre-modeling structural causal sentinel. Normalizes physical distribution shifts (ACV), "
        "unbiases inventory stockouts (Tobit/unconstrained demand), discounts media spend by marketplace "
        "Buy Box ownership, isolates site latency/payment gateway friction, and absorbs pantry loading echoes."
    )

    def can_handle(self, profile: DataProfile, prompt: str) -> bool:
        keywords = [
            "stockout", "out of stock", "oos", "acv", "distribution", "store count", 
            "buy box", "buybox", "latency", "payment", "pantry", "pull forward", 
            "osborne", "launch freeze", "sentinel", "unbias", "sanit"
        ]
        return len(profile.structural_adjustments_needed) > 0 or any(k in prompt.lower() for k in keywords)

    def execute(
        self,
        data_path: str,
        role: str,
        upstream_artifact: Optional[AgentArtifact] = None,
        parameters: Optional[Dict[str, Any]] = None,
    ) -> AgentArtifact:
        p = Path(data_path)
        df = pd.read_parquet(p) if p.suffix.lower() in [".parquet", ".pq"] else pd.read_csv(p)

        target_col = parameters.get("target_col", "sales") if parameters else "sales"
        date_col = parameters.get("date_col", "date") if parameters else "date"
        rw = parameters.get("replenishment_weeks", 2) if parameters else 2

        # Run structural sentinel pipeline
        df_sanitized, audit_log = CausalSentinel.process(
            df, target_col=target_col, date_col=date_col, replenishment_weeks=rw
        )

        out_dir = Path("artifacts")
        out_dir.mkdir(exist_ok=True)
        sanitized_path = str(out_dir / "sanitized_causal_dataset.csv")
        df_sanitized.to_csv(sanitized_path, index=False)
        try:
            df_sanitized.to_parquet(str(out_dir / "sanitized_causal_dataset.parquet"), index=False)
        except Exception:
            pass

        insights = []
        for entry in audit_log.to_dict():
            insights.append(
                CausalInsight(
                    driver_name=entry["transformation"],
                    driver_type="organic_baseline",
                    estimated_lift=0.0,
                    ci_lower_90=0.0,
                    ci_upper_90=0.0,
                    statistically_significant=True,
                    interpretation=f"{entry['reason']} -> {entry['impact_summary']}",
                )
            )

        return AgentArtifact(
            run_id="structural_sentinel_01",
            agent_name=self.name,
            library="pymc_marketing",
            converged=True,
            diagnostics={
                "adjustments_count": len(audit_log.to_dict()),
                "sanitized_rows": len(df_sanitized),
                "sanitized_columns": list(df_sanitized.columns),
            },
            insights=insights,
            calibration_artifact_path=sanitized_path,
            metadata={
                "role": role,
                "audit_log": audit_log.to_dict(),
                "sanitized_data_path": sanitized_path,
            },
        )
