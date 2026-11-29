"""
src/platform/agents/guardrails.py - Compliance, Brand-Safety & Budget Guardrail Agent
Deterministic + policy veto gate protecting end users from runaway ad spend or policy violations.
"""

from __future__ import annotations
from typing import Any, Dict, List

from src.platform.db import PlatformDatabase
from src.platform.models import GuardrailVerdict


class ComplianceGuardrailAgent:
    """Enforces spend caps, learning-phase delta limits, ad policy rules, and Co-Pilot approvals."""

    name = "compliance_guardrail_agent"

    def __init__(self, db: PlatformDatabase):
        self.db = db

    def evaluate_campaign_launch(
        self,
        workspace_id: str,
        channel: str,
        daily_budget_usd: float,
        copy_text: str = "",
    ) -> GuardrailVerdict:
        ws_bundle = self.db.get_workspace(workspace_id)
        ws = ws_bundle["workspace"]
        brand = ws_bundle.get("brand_kit") or {}
        campaigns = self.db.list_campaigns(workspace_id)

        reasons: List[str] = []
        checks: Dict[str, bool] = {
            "within_monthly_budget": True,
            "positive_daily_cap": daily_budget_usd >= 5.0,
            "ad_policy_clean": True,
            "autopilot_permitted": ws["autopilot_mode"] == "bounded_autopilot",
        }

        if daily_budget_usd < 5.0:
            reasons.append("Daily budget must be at least $5.00 to exit ad-network cold start.")

        monthly_limit_usd = ws["monthly_budget_cents"] / 100.0
        current_daily_sum_usd = sum(c["daily_budget_cents"] for c in campaigns if c["status"] == "active") / 100.0
        projected_monthly = (current_daily_sum_usd + daily_budget_usd) * 30.0
        if projected_monthly > monthly_limit_usd * 1.25:
            checks["within_monthly_budget"] = False
            reasons.append(
                f"Projected 30-day run rate (${projected_monthly:,.0f}) exceeds workspace monthly cap (${monthly_limit_usd:,.0f})."
            )

        lowered = (copy_text or "").lower()
        for claim in brand.get("banned_claims", []):
            if claim and claim.lower() in lowered:
                checks["ad_policy_clean"] = False
                reasons.append(f"Blocked banned brand claim: '{claim}'.")

        for prohibited in ("100% guaranteed cure", "get rich overnight"):
            if prohibited in lowered:
                checks["ad_policy_clean"] = False
                reasons.append(f"Blocked ad-network prohibited phrase: '{prohibited}'.")

        allowed = checks["within_monthly_budget"] and checks["positive_daily_cap"] and checks["ad_policy_clean"]
        requires_approval = allowed and (ws["autopilot_mode"] == "copilot" or daily_budget_usd >= 150.0)
        if requires_approval and allowed:
            reasons.append("Requires human approval (Co-Pilot mode or daily budget >= $150).")

        return GuardrailVerdict(
            allowed=allowed,
            requires_human_approval=requires_approval,
            reasons=reasons,
            policy_checks=checks,
        )

    def evaluate_budget_shift(
        self,
        workspace_id: str,
        current_daily_cents: int,
        proposed_daily_cents: int,
    ) -> GuardrailVerdict:
        ws = self.db.get_workspace(workspace_id)["workspace"]
        reasons: List[str] = []
        delta_ratio = abs(proposed_daily_cents - current_daily_cents) / float(max(100, current_daily_cents))
        within_step_cap = delta_ratio <= 0.25
        if not within_step_cap:
            reasons.append(
                f"Budget change ({delta_ratio * 100:.0f}%) exceeds 25% daily step guardrail (protects ad-network learning phase)."
            )
        requires_approval = ws["autopilot_mode"] == "copilot" or not within_step_cap
        return GuardrailVerdict(
            allowed=True,
            requires_human_approval=requires_approval,
            reasons=reasons,
            policy_checks={"within_25pct_step_cap": within_step_cap},
        )
