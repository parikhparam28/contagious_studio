"""
src/platform/agents/cmo_supervisor.py - Autonomous AI CMO Orchestrator & Copilot Router
Routes natural language commands to specialized agents (Brand, Creative, Landing Page,
Paid Media Buyer, Outreach/Direct Mail, Causal Autopilot) and resolves approval requests.
"""

from __future__ import annotations
import re
import time
from typing import Any, Dict, List, Optional

from src.platform.agents.autopilot import AutopilotOptimizerAgent
from src.platform.agents.brand_intel import BrandIntelAgent
from src.platform.agents.creative_studio import CreativeStudioAgent
from src.platform.agents.instagram_audit import InstagramAuditAgent
from src.platform.agents.landing_pages import LandingPageAgent
from src.platform.agents.media_buyer import PaidMediaBuyerAgent
from src.platform.agents.outreach import OutreachDirectMailAgent
from src.platform.db import PlatformDatabase
from src.platform.providers import GeminiProvider


class AICMOSupervisor:
    """Top-level Autonomous AI CMO coordinating all end-to-end marketing workflows."""

    name = "ai_cmo_supervisor"

    def __init__(self, db: PlatformDatabase):
        self.db = db
        self.brand_agent = BrandIntelAgent(db)
        self.creative_agent = CreativeStudioAgent(db)
        self.page_agent = LandingPageAgent(db)
        self.buyer_agent = PaidMediaBuyerAgent(db)
        self.outreach_agent = OutreachDirectMailAgent(db)
        self.autopilot_agent = AutopilotOptimizerAgent(db)
        self.instagram_agent = InstagramAuditAgent(db)

    def handle_command(self, workspace_id: str, message: str) -> Dict[str, Any]:
        t0 = time.time()
        text = (message or "").strip()
        lower = text.lower()
        tool_events: List[Dict[str, Any]] = []
        reply_parts: List[str] = []

        # 1. URL onboarding / brand scan
        url_match = re.search(r"https?://[^\s]+", text)
        ig_intent = any(k in lower for k in ("instagram", "ig page", "ig audit", "social audit")) or ("@" in text and "email" not in lower)
        if url_match and "instagram.com" in url_match.group(0).lower():
            ig_intent = True
        if not ig_intent and (url_match or any(k in lower for k in ("onboard", "scan site", "brand kit", "website"))):
            target_url = url_match.group(0) if url_match else self.db.get_workspace(workspace_id)["workspace"]["domain_url"]
            res = self.brand_agent.analyze_url(workspace_id=workspace_id, domain_url=target_url, business_description=text)
            tool_events.append({"agent": "brand_intel_agent", "action": "analyze_url", "brand": res["brand_kit"]["brand_name"]})
            reply_parts.append(
                f"Updated **Brand Kit** for **{res['brand_kit']['brand_name']}** (`{res['workspace']['domain_url']}`) "
                f"with {len(res['brand_kit']['icps'])} ICP personas."
            )

        # 1b. Full Instagram Page Intelligence & Audit (supports competitors + follow-up Q&A)
        if ig_intent:
            all_handles = re.findall(r"https?://(?:www\.)?instagram\.com/([A-Za-z0-9._]+)|@([A-Za-z0-9._]+)", text, re.IGNORECASE)
            extracted = [h1 or h2 for h1, h2 in all_handles if (h1 or h2)]
            if any(q in lower for q in ("best time", "hashtag", "when to post", "competitor", "story", "stories")) and not any(v in lower for v in ("analyze", "audit", "report")):
                qa = self.instagram_agent.answer_question(workspace_id=workspace_id, question=text)
                tool_events.append({"agent": "instagram_audit_agent", "action": "answer_question", "audit_id": qa.get("audit_id")})
                reply_parts.append(qa["answer"])
            else:
                ig_handle = extracted[0] if extracted else ""
                comp_list = extracted[1:] if len(extracted) > 1 else None
                ig_audit = self.instagram_agent.analyze_page(
                    workspace_id=workspace_id,
                    handle=ig_handle,
                    competitors=comp_list,
                    internal_notes=text,
                )
                sc = ig_audit["recommendations"]["scorecard"]
                ms = ig_audit["metrics_summary"]
                tool_events.append({"agent": "instagram_audit_agent", "action": "analyze_page", "audit_id": ig_audit["id"], "score": sc["overall_score"]})
                reply_parts.append(
                    f"Completed **Instagram Intelligence Report** for **@{ig_audit['handle']}** "
                    f"(**{sc['overall_score']}/100 Grade {sc['grade']}**, **{ig_audit['post_count']}** items, "
                    f"**{ms['avg_engagement_rate_pct']:.2f}%** avg ER, save rate **{ms['avg_save_rate_pct']:.2f}%**, top format `{ms['best_format']}`). "
                    f"Open **IG Page Intelligence** tab to explore Competitors, Best-Time Heatmap, Hashtags, Stories, and exports."
                )

        # 2. Creative Studio generation
        if any(k in lower for k in ("ad", "video", "ugc", "creative", "commercial", "ctv", "image", "static", "reel", "short")):
            fmt = "ctv_spot" if ("tv" in lower or "ctv" in lower) else ("static_ad" if ("static" in lower or "image" in lower) else "ugc_video")
            aspect = "16:9" if (fmt == "ctv_spot" or "youtube" in lower or "16:9" in lower) else ("4:5" if "4:5" in lower else "9:16")
            crt = self.creative_agent.generate_creative(
                workspace_id=workspace_id,
                fmt=fmt,
                aspect_ratio=aspect,
                hook_angle=text if len(text) < 90 else None,
            )
            tool_events.append({"agent": "creative_studio_agent", "action": "generate_creative", "creative_id": crt["id"], "media_url": crt["media_url"]})
            reply_parts.append(
                f"Rendered **{fmt}** (`{aspect}`) creative **'{crt['hook_text']}'** — QA score **{crt['qa_score']}/100** (`{crt['credits_cost']}` credits)."
            )

        # 3. Landing page generation
        if any(k in lower for k in ("landing page", "page", "funnel", "website build", "microsite")):
            pg = self.page_agent.generate_and_publish(workspace_id=workspace_id, offer_hook=text if len(text) < 80 else None)
            tool_events.append({"agent": "landing_page_agent", "action": "generate_and_publish", "live_url": pg["live_url"]})
            reply_parts.append(f"Published live conversion landing page at `{pg['live_url']}` with CAPI Pixel `{pg['pixel_id']}`.")

        # 4. Outbound email / Direct mail
        if any(k in lower for k in ("email", "outreach", "cold email", "leads")):
            out = self.outreach_agent.launch_email_outreach(workspace_id=workspace_id)
            tool_events.append({"agent": "outreach_direct_mail_agent", "action": "launch_email_outreach", "id": out["id"]})
            reply_parts.append(f"Launched 3-step B2B email outreach sequence to **{out['recipient_count']}** contacts.")

        if any(k in lower for k in ("postcard", "direct mail", "mailer")):
            mail = self.outreach_agent.launch_direct_mail(workspace_id=workspace_id)
            tool_events.append({"agent": "outreach_direct_mail_agent", "action": "launch_direct_mail", "proof_url": mail["proof_url"]})
            reply_parts.append(f"Generated 6x9 postcard proof (`{mail['proof_url']}`) and queued **{mail['recipient_count']}** local mailers.")

        # 5. Paid Media Campaign Launch
        if any(k in lower for k in ("launch", "campaign", "meta", "google", "youtube", "spend")):
            channel = "google_ads" if "google" in lower else ("youtube_ads" if "youtube" in lower else ("streaming_tv" if "tv" in lower else "meta_ads"))
            m_budget = re.search(r"\$(\d+(?:\.\d+)?)", text)
            daily_usd = float(m_budget.group(1)) if m_budget else 50.0
            creatives = self.db.list_creatives(workspace_id)
            pages = self.db.list_landing_pages(workspace_id)
            launched = self.buyer_agent.launch_campaign(
                workspace_id=workspace_id,
                name=f"AI CMO {channel.replace('_', ' ').title()} Campaign",
                channel=channel,
                daily_budget_usd=daily_usd,
                creative_id=creatives[0]["id"] if creatives else None,
                landing_page_id=pages[0]["id"] if pages else None,
            )
            cmp = launched["campaign"]
            tool_events.append({"agent": "paid_media_buyer_agent", "action": "launch_campaign", "campaign_id": cmp["id"], "status": cmp["status"]})
            reply_parts.append(f"Deployed **{channel}** campaign **'{cmp['name']}'** at **${daily_usd:.0f}/day** (`status: {cmp['status']}`).")

        # 6. Causal Optimization / Autopilot Tick / Deep Causal MMM Attribution & Audit
        if any(k in lower for k in ("causal audit", "elasticity", "confound", "self-heal", "attribution", "buy box", "acv", "outage", "causal impact")):
            from src.agents.router.supervisor import CausalSupervisorAgent
            import src.agents.specialists  # noqa: F401
            sector_map = {
                "cpg": "cpg_fmcg",
                "fmcg": "cpg_fmcg",
                "ecommerce": "ecommerce_d2c",
                "d2c": "ecommerce_d2c",
                "saas": "b2b_saas",
                "b2b": "b2b_saas",
                "auto": "automotive_durables",
                "fintech": "fintech_finance",
            }
            detected_sector = next((v for k, v in sector_map.items() if k in lower), "ecommerce_d2c")
            data_file_map = {
                "cpg_fmcg": "data/sectors/cpg_fmcg.csv",
                "ecommerce_d2c": "data/sectors/ecommerce_d2c.csv",
                "b2b_saas": "data/sectors/b2b_saas.csv",
                "automotive_durables": "data/sectors/automotive_durables.csv",
                "fintech_finance": "data/sectors/fintech_finance.csv",
            }
            data_path = data_file_map.get(detected_sector, "data/processed/national_sales_events.csv")
            causal_sup = CausalSupervisorAgent()
            causal_res = causal_sup.run_pipeline(
                data_path=data_path,
                prompt=text,
                audit_and_heal=True,
                sector=detected_sector,
            )
            tool_events.append({"agent": "causal_supervisor_agent", "action": "run_causal_pipeline", "sector": detected_sector})
            reply_parts.append(causal_res["summary"])

        elif any(k in lower for k in ("optimize", "reallocate", "budget", "causal", "mmm", "roas", "autopilot", "performance")):
            tick = self.autopilot_agent.run_optimization_tick(workspace_id=workspace_id)
            opt = tick["causal_optimization"]
            tool_events.append({"agent": "autopilot_optimizer_agent", "action": "run_optimization_tick", "lift_pct": opt["revenue_lift_pct"]})
            reply_parts.append(
                f"Ran **Contagious Causal MMM** optimization across {len(opt['channel_allocations'])} channels: "
                f"projected **+{opt['revenue_lift_pct']:.1f}%** revenue lift (`${opt['revenue_lift_from_reallocation']:,.2f}`/day). "
                f"Autopilot took **{len(tick['actions_taken'])}** actions and queued **{len(tick['approvals_created'])}** approvals."
            )

        # Fallback: Conversational strategic answer via Gemini or workspace telemetry summary
        if not reply_parts:
            ws = self.db.get_workspace(workspace_id)
            campaigns = self.db.list_campaigns(workspace_id)
            total_spend = sum(c["spend_cents"] for c in campaigns) / 100.0
            total_rev = sum(c["revenue_cents"] for c in campaigns) / 100.0
            blended_roas = (total_rev / total_spend) if total_spend > 0 else 0.0
            ctx = (
                f"Workspace: {ws['workspace']['name']}, Monthly Budget: ${ws['workspace']['monthly_budget_cents']/100:.0f}, "
                f"Active Spend: ${total_spend:.2f}, Attributed Revenue: ${total_rev:.2f}, Blended ROAS: {blended_roas:.2f}x."
            )
            llm_reply, _ = GeminiProvider.generate_text(
                prompt=f"Context: {ctx}\nUser question: {text}",
                system_instruction="You are an Autonomous AI CMO. Give concise, actionable marketing recommendations.",
            )
            reply_parts.append(
                llm_reply
                or (
                    f"**AI CMO Status for {ws['workspace']['name']}**: Current spend is **${total_spend:,.2f}** driving "
                    f"**${total_rev:,.2f}** revenue (**{blended_roas:.2f}x** blended ROAS). "
                    f"Try asking me to *'Generate a 9:16 UGC video ad'*, *'Build a landing page'*, *'Launch a $60 Meta campaign'*, or *'Optimize budgets with causal MMM'*."
                )
            )

        duration_ms = int((time.time() - t0) * 1000)
        self.db.log_agent_run(
            workspace_id=workspace_id,
            agent_name=self.name,
            workflow_name="cmo_copilot_command",
            status="completed",
            summary=f"Processed CMO command: '{text[:60]}' ({len(tool_events)} tool calls).",
            input_data={"message": text},
            output_data={"tool_events": tool_events},
            duration_ms=duration_ms,
        )
        return {
            "reply": "\n\n".join(reply_parts),
            "tool_events": tool_events,
            "duration_ms": duration_ms,
        }

    def resolve_approval(self, workspace_id: str, approval_id: str, decision: str) -> Dict[str, Any]:
        """Approves (and executes) or dismisses a pending agent proposal."""
        if decision not in ("approved", "dismissed"):
            raise ValueError("Decision must be 'approved' or 'dismissed'.")
        apr = self.db.update_approval_status(approval_id, decision)
        if not apr:
            raise ValueError(f"Approval request {approval_id} not found.")

        execution_note = "Dismissed by operator."
        if decision == "approved":
            payload = apr["payload"]
            atype = apr["action_type"]
            if atype == "budget_reallocation":
                from_c = next((c for c in self.db.list_campaigns(workspace_id) if c["id"] == payload.get("from_campaign_id")), None)
                to_c = next((c for c in self.db.list_campaigns(workspace_id) if c["id"] == payload.get("to_campaign_id")), None)
                shift = int(payload.get("shift_daily_cents", 0))
                if from_c and to_c:
                    self.db.update_campaign(from_c["id"], daily_budget_cents=max(500, from_c["daily_budget_cents"] - shift))
                    self.db.update_campaign(to_c["id"], daily_budget_cents=to_c["daily_budget_cents"] + shift)
                    execution_note = f"Shifted ${shift/100:.0f}/day from '{from_c['name']}' to '{to_c['name']}'."
            elif atype == "budget_scale":
                self.db.update_campaign(payload["campaign_id"], daily_budget_cents=int(payload["new_daily_budget_cents"]))
                execution_note = f"Updated campaign daily budget to ${int(payload['new_daily_budget_cents'])/100:.0f}/day."
            elif atype == "activate_campaign":
                self.db.update_campaign(payload["campaign_id"], status="active")
                execution_note = f"Activated campaign {payload['campaign_id']}."
            elif atype == "pause_campaign":
                self.db.update_campaign(payload["campaign_id"], status="paused")
                execution_note = f"Paused underperforming campaign {payload['campaign_id']}."
            apr = self.db.update_approval_status(approval_id, "executed") or apr

        self.db.log_agent_run(
            workspace_id=workspace_id,
            agent_name=self.name,
            workflow_name="approval_resolution",
            status="completed",
            summary=f"Approval {approval_id} ({decision}): {execution_note}",
            input_data={"approval_id": approval_id, "decision": decision},
            output_data={"note": execution_note},
        )
        return {"approval": apr, "execution_note": execution_note}
