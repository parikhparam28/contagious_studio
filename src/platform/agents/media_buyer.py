"""
src/platform/agents/media_buyer.py - Paid Media Buyer Agent
Deploys, pauses/resumes, and syncs metrics across Meta Ads, Google Ads, YouTube Ads,
Streaming TV, and Organic Social. Uses live Meta/Google clients when configured.
"""

from __future__ import annotations
import random
import time
import uuid
from typing import Any, Dict, List, Optional

from src.platform.agents.guardrails import ComplianceGuardrailAgent
from src.platform.db import PlatformDatabase
from src.platform.integrations.ads import GoogleAdsClient, MetaAdsClient


SUPPORTED_CHANNELS = {
    "meta_ads": "Meta Ads (FB & IG)",
    "google_ads": "Google Search & PMax",
    "youtube_ads": "YouTube Ads",
    "streaming_tv": "Streaming TV (CTV)",
    "social_organic": "Organic Social Autopost",
}


class PaidMediaBuyerAgent:
    """Executes multi-channel campaign launches, status toggles, and live insights sync."""

    name = "paid_media_buyer_agent"

    def __init__(self, db: PlatformDatabase):
        self.db = db
        self.guardrails = ComplianceGuardrailAgent(db)

    def launch_campaign(
        self,
        workspace_id: str,
        name: str,
        channel: str,
        daily_budget_usd: float,
        creative_id: Optional[str] = None,
        landing_page_id: Optional[str] = None,
        copy_text: str = "",
    ) -> Dict[str, Any]:
        t0 = time.time()
        if channel not in SUPPORTED_CHANNELS and channel not in ("email_outreach", "direct_mail"):
            raise ValueError(f"Unsupported channel '{channel}'")

        verdict = self.guardrails.evaluate_campaign_launch(
            workspace_id=workspace_id,
            channel=channel,
            daily_budget_usd=daily_budget_usd,
            copy_text=copy_text,
        )
        if not verdict.allowed:
            raise ValueError("; ".join(verdict.reasons))

        cmp_id = f"cmp_{uuid.uuid4().hex[:10]}"
        daily_cents = int(round(daily_budget_usd * 100))

        initial_status = "paused" if verdict.requires_human_approval else "active"
        dispatch = self._dispatch_external_ad_network(workspace_id, channel, name, daily_cents, initial_status)

        campaign = self.db.save_campaign(
            {
                "id": cmp_id,
                "workspace_id": workspace_id,
                "name": name,
                "channel": channel,
                "status": initial_status,
                "daily_budget_cents": daily_cents,
                "spend_cents": 0,
                "revenue_cents": 0,
                "impressions": 0,
                "clicks": 0,
                "conversions": 0,
                "frequency": 1.0,
                "creative_id": creative_id,
                "landing_page_id": landing_page_id,
                "external_campaign_id": dispatch["external_campaign_id"],
            }
        )

        approval = None
        if verdict.requires_human_approval:
            approval = self.db.create_approval(
                workspace_id=workspace_id,
                agent_name=self.name,
                action_type="activate_campaign",
                summary=f"Activate {channel} campaign '{name}' at ${daily_budget_usd:.0f}/day? ({'; '.join(verdict.reasons)})",
                payload={"campaign_id": cmp_id, "daily_budget_cents": daily_cents},
            )

        duration_ms = int((time.time() - t0) * 1000)
        self.db.log_agent_run(
            workspace_id=workspace_id,
            agent_name=self.name,
            workflow_name="campaign_launch",
            status="completed",
            summary=f"Created {channel} campaign '{name}' (${daily_budget_usd:.0f}/day, mode={dispatch['mode']}, status={initial_status}).",
            input_data={"channel": channel, "daily_budget_usd": daily_budget_usd},
            output_data={"campaign_id": cmp_id, "status": initial_status, **dispatch},
            duration_ms=duration_ms,
        )
        return {"campaign": campaign, "guardrail": verdict.model_dump(), "approval_request": approval, "dispatch": dispatch}

    def sync_or_simulate_metrics(self, workspace_id: str) -> List[Dict[str, Any]]:
        """Pulls live Meta/Google Insights for live campaigns and simulates sandbox campaigns."""
        campaigns = self.db.list_campaigns(workspace_id)
        meta_client = MetaAdsClient.from_workspace(self.db, workspace_id)
        google_client = GoogleAdsClient.from_workspace(self.db, workspace_id)
        updated: List[Dict[str, Any]] = []

        channel_roas_profile = {
            "meta_ads": (3.2, 4.6),
            "google_ads": (2.9, 4.1),
            "youtube_ads": (2.1, 3.4),
            "streaming_tv": (1.9, 3.0),
            "email_outreach": (4.5, 7.0),
            "direct_mail": (2.3, 3.6),
            "social_organic": (3.0, 5.0),
        }

        for c in campaigns:
            if c["status"] != "active":
                continue

            ext_id = str(c.get("external_campaign_id") or "")
            # Attempt live telemetry sync if campaign is live and not a synthetic sandbox ID
            live_metrics: Optional[Dict[str, Any]] = None
            if ext_id and not ext_id.startswith(("sandbox_", "meta_238", "gads_998", "yt_771", "ctv_", "resend_", "lob_")):
                try:
                    if c["channel"] == "meta_ads" and meta_client:
                        live_metrics = meta_client.fetch_insights(ext_id)
                    elif c["channel"] in ("google_ads", "youtube_ads") and google_client:
                        live_metrics = google_client.fetch_insights(ext_id)
                except Exception:
                    live_metrics = None

            if live_metrics:
                res = self.db.update_campaign(c["id"], **live_metrics)
                if res:
                    updated.append(res)
                continue

            # Sandbox telemetry tick
            hourly_spend = max(100, int(c["daily_budget_cents"] / 24))
            low_r, high_r = channel_roas_profile.get(c["channel"], (2.0, 3.5))
            roas_mult = random.uniform(low_r, high_r)
            impr_delta = int((hourly_spend / 100.0) * random.uniform(45, 95))
            click_delta = max(1, int(impr_delta * random.uniform(0.015, 0.038)))
            conv_delta = 1 if random.random() < min(0.85, click_delta * 0.06) else 0
            rev_delta = int(hourly_spend * roas_mult) if conv_delta > 0 else 0
            new_freq = round(min(4.2, float(c["frequency"]) + 0.08), 2)

            res = self.db.update_campaign(
                c["id"],
                spend_cents=c["spend_cents"] + hourly_spend,
                revenue_cents=c["revenue_cents"] + rev_delta,
                impressions=c["impressions"] + impr_delta,
                clicks=c["clicks"] + click_delta,
                conversions=c["conversions"] + conv_delta,
                frequency=new_freq,
            )
            if res:
                updated.append(res)
        return updated

    # Backward-compatible alias
    simulate_delivery_tick = sync_or_simulate_metrics

    def sync_campaign_mutation(self, workspace_id: str, campaign: Dict[str, Any], status: Optional[str] = None, daily_budget_cents: Optional[int] = None) -> None:
        ext_id = str(campaign.get("external_campaign_id") or "")
        if not ext_id or ext_id.startswith(("sandbox_", "meta_238", "gads_998", "yt_771")):
            return
        if campaign["channel"] == "meta_ads":
            meta_client = MetaAdsClient.from_workspace(self.db, workspace_id)
            if meta_client:
                try:
                    meta_client.update_campaign(ext_id, status=status, daily_budget_cents=daily_budget_cents)
                except Exception:
                    pass

    def _dispatch_external_ad_network(self, workspace_id: str, channel: str, name: str, daily_cents: int, initial_status: str) -> Dict[str, Any]:
        if channel == "meta_ads":
            meta = MetaAdsClient.from_workspace(self.db, workspace_id)
            if meta:
                try:
                    return meta.create_campaign(name=name, daily_budget_cents=daily_cents, initial_status=initial_status)
                except Exception as exc:
                    return {"mode": "sandbox_fallback", "error": str(exc), "external_campaign_id": f"sandbox_{channel}_{uuid.uuid4().hex[:8]}"}

        if channel in ("google_ads", "youtube_ads"):
            gads = GoogleAdsClient.from_workspace(self.db, workspace_id)
            if gads:
                try:
                    return gads.create_campaign(name=name, daily_budget_cents=daily_cents, channel=channel, initial_status=initial_status)
                except Exception as exc:
                    return {"mode": "sandbox_fallback", "error": str(exc), "external_campaign_id": f"sandbox_{channel}_{uuid.uuid4().hex[:8]}"}

        return {"mode": "sandbox", "external_campaign_id": f"sandbox_{channel}_{uuid.uuid4().hex[:8]}"}
