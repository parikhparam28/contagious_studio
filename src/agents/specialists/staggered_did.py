"""
src/agents/specialists/staggered_did.py - Staggered Difference-in-Differences Specialist Agent
Evaluates phased regional/cohort rollouts over time using Callaway & Sant'Anna (2021).
"""

from typing import Any, Dict, Optional
import numpy as np
import pandas as pd

from src.agents.base import BaseCausalAgent, AgentRegistry
from src.core.schemas import AgentArtifact, CausalInsight, DataProfile
from src.advanced.staggered_did import StaggeredDiDEstimator, StaggeredDiDResult


@AgentRegistry.register
class StaggeredDiDAgent(BaseCausalAgent):
    name = "staggered_did_agent"
    library = "causalpy"
    environment = "env-bayes"
    description = (
        "Estimates group-time treatment effects ATT(g, t) and dynamic event-study impacts "
        "for staggered, multi-cohort policy rollouts, statistically testing pre-treatment parallel trends."
    )

    def can_handle(self, profile: DataProfile, prompt: str) -> bool:
        keywords = ["staggered", "did", "difference-in-differences", "rollout", "cohort", "phased", "event study"]
        return any(k in prompt.lower() for k in keywords)

    def execute(
        self,
        data_path: str,
        role: str,
        upstream_artifact: Optional[AgentArtifact] = None,
        parameters: Optional[Dict[str, Any]] = None,
    ) -> AgentArtifact:
        df = pd.read_csv(data_path) if str(data_path).endswith(".csv") else pd.read_parquet(data_path)
        params = parameters or {}

        # 1. Resolve Target
        target_col = params.get("target_col")
        if not target_col or target_col not in df.columns:
            num_cols = [c for c in df.select_dtypes(include=[np.number]).columns if not c.lower().endswith("_id")]
            targets = [c for c in num_cols if any(k in c.lower() for k in ["sales", "revenue", "amount", "units"])]
            target_col = targets[0] if targets else num_cols[0]

        # 2. Resolve Unit Column (Cohort / Region / Category)
        unit_col = params.get("unit_col")
        if not unit_col or unit_col not in df.columns:
            cat_cols = [c for c in df.columns if df[c].dtype == "object" and df[c].nunique() >= 2 and not any(k in c.lower() for k in ["date", "time"])]
            unit_col = cat_cols[0] if cat_cols else df.columns[0]

        # 3. Resolve Time Column
        time_col = params.get("time_col")
        if not time_col or time_col not in df.columns:
            date_cols = [c for c in df.columns if any(k in c.lower() for k in ["date", "time", "week", "month", "period"])]
            time_col = date_cols[0] if date_cols else df.columns[1]

        # 4. Resolve Treatment Column
        treatment_col = params.get("treatment_col")
        if not treatment_col or treatment_col not in df.columns:
            # Check for event or binary flag
            event_cols = [c for c in df.columns if c.startswith("event_") or "shock" in c.lower() or "promo" in c.lower() or "discount" in c.lower()]
            if event_cols:
                treatment_col = event_cols[0]
            else:
                # Create a median split indicator if continuous
                num_treats = [c for c in df.select_dtypes(include=[np.number]).columns if c != target_col]
                treatment_col = num_treats[0] if num_treats else df.columns[2]

        # Ensure binary/indicator format for treatment
        if df[treatment_col].nunique() > 2 and pd.api.types.is_numeric_dtype(df[treatment_col]):
            med_val = df[treatment_col].median()
            df["_treat_flag"] = (df[treatment_col] > med_val).astype(int)
            active_treat_col = "_treat_flag"
        else:
            active_treat_col = treatment_col

        try:
            res: StaggeredDiDResult = StaggeredDiDEstimator.fit(
                df=df,
                target_col=target_col,
                unit_col=unit_col,
                time_col=time_col,
                treatment_col=active_treat_col,
            )
        except Exception as e:
            # Fallback if panel structure is unbalanced
            return AgentArtifact(
                run_id="run_staggered_did_01",
                agent_name=self.name,
                library=self.library,
                converged=False,
                diagnostics={"error": str(e)},
                insights=[
                    CausalInsight(
                        driver_name="staggered_did_rollout",
                        driver_type="external_event",
                        estimated_lift=0.0,
                        ci_lower_90=-1.0,
                        ci_upper_90=1.0,
                        statistically_significant=False,
                        interpretation=f"Insufficient balanced panel periods across '{unit_col}' and '{time_col}' for Callaway-Sant'Anna DiD.",
                    )
                ],
                metadata={"role": role, "parameters": params},
            )

        insights = [
            CausalInsight(
                driver_name=f"StaggeredDiD_{treatment_col}_across_{unit_col}",
                driver_type="external_event",
                estimated_lift=res.overall_att,
                ci_lower_90=res.ci_90[0],
                ci_upper_90=res.ci_90[1],
                statistically_significant=res.is_statistically_significant,
                interpretation=res.executive_takeaway,
            )
        ]

        # Add top post-treatment dynamic effect
        top_post = next((d for d in res.dynamic_event_study if d.relative_period >= 0), None)
        if top_post:
            insights.append(
                CausalInsight(
                    driver_name=f"Dynamic_Event_Effect_Lag_{top_post.relative_period}",
                    driver_type="external_event",
                    estimated_lift=top_post.estimated_effect,
                    ci_lower_90=top_post.ci_90[0],
                    ci_upper_90=top_post.ci_90[1],
                    statistically_significant=top_post.is_statistically_significant,
                    interpretation=f"Immediate post-rollout impact at lag {top_post.relative_period}: {top_post.estimated_effect:+.3f} (p = {top_post.p_value:.3f}).",
                )
            )

        return AgentArtifact(
            run_id="run_staggered_did_01",
            agent_name=self.name,
            library=self.library,
            converged=True,
            diagnostics={
                "overall_att": res.overall_att,
                "parallel_trends_passed": res.parallel_trends_passed,
                "parallel_trends_p_value": res.parallel_trends_p_value,
                "parallel_trends_chi2": res.parallel_trends_chi2,
                "cohort_evaluations_count": len(res.group_time_effects),
            },
            insights=insights,
            metadata={
                "target_col": target_col,
                "unit_col": unit_col,
                "time_col": time_col,
                "treatment_col": treatment_col,
                "executive_takeaway": res.executive_takeaway,
            },
        )
