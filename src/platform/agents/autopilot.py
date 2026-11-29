"""
src/platform/agents/autopilot.py - Causal Budget Optimizer & 24/7 Autopilot Loop
Connects live campaign telemetry directly into Contagious's CausalBudgetOptimizer
(KKT equal-marginal-ROI allocation over saturation curves) and executes bounded optimizations.
"""

from __future__ import annotations
import time
from typing import Any, Dict, List

from src.advanced.budget_optimizer import CausalBudgetOptimizer
from src.platform.agents.creative_studio import CreativeStudioAgent
from src.platform.agents.guardrails import ComplianceGuardrailAgent
from src.platform.agents.media_buyer import PaidMediaBuyerAgent
from src.platform.db import PlatformDatabase


class AutopilotOptimizerAgent:
    """Monitors campaign efficiency, runs causal budget reallocation, and refreshes fatigued creatives."""

    name = "autopilot_optimizer_agent"

    def __init__(self, db: PlatformDatabase):
        self.db = db
        self.buyer = PaidMediaBuyerAgent(db)
        self.creative_studio = CreativeStudioAgent(db)
        self.guardrails = ComplianceGuardrailAgent(db)

    def optimize_with_causal_mmm(self, workspace_id: str, total_daily_budget_usd: float = 0.0) -> Dict[str, Any]:
        """Feeds workspace channel spend & revenue into Contagious CausalBudgetOptimizer."""
        t0 = time.time()
        campaigns = self.db.list_campaigns(workspace_id)
        ws = self.db.get_workspace(workspace_id)["workspace"]

        channel_spends: Dict[str, float] = {}
        channel_lifts: Dict[str, float] = {}
        for c in campaigns:
            ch = c["channel"]
            daily_usd = max(1.0, c["daily_budget_cents"] / 100.0)
            spend_usd = max(daily_usd, c["spend_cents"] / 100.0)
            rev_usd = max(spend_usd * 1.4, c["revenue_cents"] / 100.0)
            channel_spends[ch] = channel_spends.get(ch, 0.0) + daily_usd
            # Scale revenue to daily equivalent using spend/daily ratio
            daily_rev = rev_usd * (daily_usd / spend_usd)
            channel_lifts[ch] = channel_lifts.get(ch, 0.0) + daily_rev

        if not channel_spends:
            raise ValueError("No campaigns exist yet to optimize.")

        budget_target = total_daily_budget_usd if total_daily_budget_usd > 0 else sum(channel_spends.values())
        res = CausalBudgetOptimizer.optimize(
            channel_spends=channel_spends,
            channel_lifts=channel_lifts,
            total_budget=budget_target,
            price_elasticity=-1.65,
        )

        duration_ms = int((time.time() - t0) * 1000)
        self.db.log_agent_run(
            workspace_id=workspace_id,
            agent_name=self.name,
            workflow_name="causal_budget_optimization",
            status="completed",
            summary=f"Contagious Causal MMM solved KKT allocation across {len(channel_spends)} channels (+{res.revenue_lift_pct:.1f}% projected lift).",
            input_data={"total_daily_budget_usd": budget_target, "channels": list(channel_spends.keys())},
            output_data=res.model_dump(),
            duration_ms=duration_ms,
        )
        return res.model_dump()

    def run_optimization_tick(self, workspace_id: str, apply_changes: bool = True) -> Dict[str, Any]:
        """Simulates one hourly telemetry sync + executes/proposes fatigue & budget actions."""
        t0 = time.time()
        ws = self.db.get_workspace(workspace_id)["workspace"]
        target_roas = float(ws["target_roas"])
        target_cpa_cents = int(ws["target_cpa_cents"])
        autopilot_mode = ws["autopilot_mode"]

        # 1. Sync hourly delivery telemetry
        self.buyer.simulate_delivery_tick(workspace_id)
        campaigns = self.db.list_campaigns(workspace_id)

        actions_taken: List[Dict[str, Any]] = []
        approvals_created: List[Dict[str, Any]] = []

        for c in campaigns:
            if c["status"] != "active":
                continue
            spend = c["spend_cents"]
            rev = c["revenue_cents"]
            roas = (rev / float(spend)) if spend > 0 else 0.0
            ctr = (c["clicks"] / float(c["impressions"])) if c["impressions"] > 0 else 0.025

            # Rule A: Creative Fatigue -> Auto-generate fresh UGC hook
            if float(c["frequency"]) >= 2.8 or (c["impressions"] > 5000 and ctr < 0.014):
                new_crt = self.creative_studio.generate_creative(
                    workspace_id=workspace_id,
                    fmt="ugc_video",
                    aspect_ratio="9:16",
                    hook_angle=f"Fresh anti-fatigue angle for {c['name']}",
                )
                self.db.update_campaign(c["id"], frequency=1.2)
                actions_taken.append(
                    {
                        "type": "creative_refresh",
                        "campaign_id": c["id"],
                        "creative_id": new_crt["id"],
                        "detail": f"Detected fatigue on '{c['name']}' (freq {c['frequency']}). Generated new UGC variant '{new_crt['hook_text']}'.",
                    }
                )

            # Rule B: Winner Scaling (+18% bounded step)
            elif spend >= target_cpa_cents * 2 and roas >= target_roas * 1.15:
                curr_daily = c["daily_budget_cents"]
                new_daily = int(round(curr_daily * 1.18))
                verdict = self.guardrails.evaluate_budget_shift(workspace_id, curr_daily, new_daily)
                if autopilot_mode == "bounded_autopilot" and not verdict.requires_human_approval and apply_changes:
                    self.db.update_campaign(c["id"], daily_budget_cents=new_daily)
                    actions_taken.append(
                        {
                            "type": "scale_winner",
                            "campaign_id": c["id"],
                            "detail": f"Scaled '{c['name']}' daily budget +18% (${curr_daily/100:.0f} -> ${new_daily/100:.0f}) at {roas:.2f}x ROAS.",
                        }
                    )
                else:
                    apr = self.db.create_approval(
                        workspace_id=workspace_id,
                        agent_name=self.name,
                        action_type="budget_scale",
                        summary=f"Scale '{c['name']}' from ${curr_daily/100:.0f}/day to ${new_daily/100:.0f}/day ({roas:.2f}x ROAS)?",
                        payload={"campaign_id": c["id"], "new_daily_budget_cents": new_daily},
                    )
                    approvals_created.append(apr)

            # Rule C: Underperformer Protection
            elif spend >= target_cpa_cents * 2 and c["conversions"] == 0:
                apr = self.db.create_approval(
                    workspace_id=workspace_id,
                    agent_name=self.name,
                    action_type="pause_campaign",
                    summary=f"Pause underperforming '{c['name']}' (${spend/100:.0f} spent, 0 conversions)?",
                    payload={"campaign_id": c["id"]},
                )
                approvals_created.append(apr)

        causal_opt = self.optimize_with_causal_mmm(workspace_id)
        duration_ms = int((time.time() - t0) * 1000)
        self.db.log_agent_run(
            workspace_id=workspace_id,
            agent_name=self.name,
            workflow_name="autopilot_tick",
            status="completed",
            summary=f"Autopilot tick complete: {len(actions_taken)} autonomous actions, {len(approvals_created)} approval proposals.",
            input_data={"apply_changes": apply_changes},
            output_data={"actions": len(actions_taken), "approvals": len(approvals_created)},
            duration_ms=duration_ms,
        )
        return {
            "actions_taken": actions_taken,
            "approvals_created": approvals_created,
            "causal_optimization": causal_opt,
            "campaigns": self.db.list_campaigns(workspace_id),
        }
