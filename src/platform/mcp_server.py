"""
src/platform/mcp_server.py - Model Context Protocol (MCP) Server for Contagious
Supports both HTTP JSON-RPC (/mcp endpoint) and stdio transport (`python3 -m src.platform.mcp_server`)
so users can control their Autonomous AI CMO from Claude, ChatGPT, or Antigravity.
"""

from __future__ import annotations
import json
import sys
from typing import Any, Dict, List

from src.platform.agents.cmo_supervisor import AICMOSupervisor
from src.platform.db import PlatformDatabase


MCP_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "onboard_brand",
        "description": "Analyze a business website URL and create/update the workspace Brand Kit, ICPs, and budget settings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "domain_url": {"type": "string", "description": "Website URL of the product or business"},
                "monthly_budget_usd": {"type": "number", "default": 3000},
                "primary_goal": {"type": "string", "enum": ["purchases", "leads", "installs"], "default": "purchases"},
            },
            "required": ["domain_url"],
        },
    },
    {
        "name": "generate_ad_creative",
        "description": "Generate an AI ad creative (UGC video, CTV spot, or static ad) with storyboard and QA score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "format": {"type": "string", "enum": ["ugc_video", "static_ad", "carousel", "ctv_spot", "motion_ad"], "default": "ugc_video"},
                "aspect_ratio": {"type": "string", "enum": ["9:16", "4:5", "16:9"], "default": "9:16"},
                "hook_angle": {"type": "string"},
            },
        },
    },
    {
        "name": "build_landing_page",
        "description": "Generate and publish a conversion-instrumented landing page with CAPI pixel tracking.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "icp_name": {"type": "string"},
                "offer_hook": {"type": "string"},
            },
        },
    },
    {
        "name": "launch_campaign",
        "description": "Launch a paid or organic campaign on Meta, Google, YouTube, or Streaming TV through the Compliance Guardrail Gate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "channel": {"type": "string", "enum": ["meta_ads", "google_ads", "youtube_ads", "streaming_tv", "social_organic"]},
                "daily_budget_usd": {"type": "number", "default": 50},
            },
            "required": ["name", "channel"],
        },
    },
    {
        "name": "launch_outreach",
        "description": "Launch either a B2B email outreach sequence or a 6x9 physical direct mail postcard drop.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["email_outreach", "direct_mail"]},
                "target": {"type": "string", "description": "Target role for email or geo zip codes for direct mail"},
                "count": {"type": "integer", "default": 200},
            },
            "required": ["kind"],
        },
    },
    {
        "name": "optimize_budget_causal",
        "description": "Run Contagious Causal MMM KKT optimization across all active channels to compute equal-marginal-ROI allocations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_daily_budget_usd": {"type": "number", "default": 0},
            },
        },
    },
    {
        "name": "run_autopilot_tick",
        "description": "Execute one 24/7 AI CMO optimization cycle (telemetry sync, fatigue refresh, scaling, and approval proposals).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_workspace_overview",
        "description": "Fetch current Brand Kit, active campaigns, credit balance, and pending approval requests.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "analyze_instagram_page",
        "description": "Run Playbook Mode or Live Instagram page, Stories, competitor benchmarking, hashtag SEO, heatmap, and internal Contagious telemetry audit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "handle": {"type": "string", "description": "Instagram @handle or profile URL"},
                "goal": {"type": "string", "default": "complete_analysis", "description": "Analysis scope: 'complete_analysis' (default 360° audit), 'leads_and_sales', 'follower_growth', etc."},
                "competitors_raw": {"type": "string", "description": "Comma-separated competitor @handles"},
                "custom_pillars_raw": {"type": "string", "description": "Custom tagging rules e.g. Offers: launch,discount | Proof: review,case study"},
                "posts_raw": {"type": "string", "description": "Optional JSON or CSV export of Instagram posts"},
                "stories_raw": {"type": "string", "description": "Optional JSON or CSV export of Instagram Stories"},
                "internal_notes": {"type": "string", "description": "Extra business notes or focus areas"},
            },
        },
    },
    {
        "name": "ask_instagram_analyst",
        "description": "Query a saved Instagram intelligence audit with natural-language questions about best time to post, hashtags, formats, or competitors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "question": {"type": "string"},
                "audit_id": {"type": "string"},
            },
            "required": ["question"],
        },
    },
]


class RenderMCPHandler:
    """Executes JSON-RPC 2.0 MCP requests against the platform database & agents."""

    def __init__(self, db: PlatformDatabase, supervisor: AICMOSupervisor):
        self.db = db
        self.supervisor = supervisor

    def handle_rpc(self, payload: Dict[str, Any], workspace_id: str = "ws_default") -> Dict[str, Any]:
        req_id = payload.get("id")
        method = payload.get("method", "")
        params = payload.get("params") or {}

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": "contagious-cmo", "version": "1.0.0"},
                    "capabilities": {"tools": {}},
                },
            }

        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS}}

        if method == "tools/call":
            tool_name = params.get("name")
            args = params.get("arguments") or {}
            try:
                result = self._dispatch_tool(tool_name, args, workspace_id)
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(result, indent=2, default=str)}],
                        "isError": False,
                    },
                }
            except Exception as exc:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": f"Error executing {tool_name}: {exc}"}],
                        "isError": True,
                    },
                }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }

    def _dispatch_tool(self, tool_name: str, args: Dict[str, Any], workspace_id: str) -> Any:
        if tool_name == "onboard_brand":
            return self.supervisor.brand_agent.analyze_url(
                workspace_id=workspace_id,
                domain_url=args["domain_url"],
                monthly_budget_usd=float(args.get("monthly_budget_usd", 3000)),
                primary_goal=args.get("primary_goal", "purchases"),
            )
        if tool_name == "generate_ad_creative":
            return self.supervisor.creative_agent.generate_creative(
                workspace_id=workspace_id,
                fmt=args.get("format", "ugc_video"),
                aspect_ratio=args.get("aspect_ratio", "9:16"),
                hook_angle=args.get("hook_angle"),
            )
        if tool_name == "build_landing_page":
            return self.supervisor.page_agent.generate_and_publish(
                workspace_id=workspace_id,
                icp_name=args.get("icp_name"),
                offer_hook=args.get("offer_hook"),
            )
        if tool_name == "launch_campaign":
            return self.supervisor.buyer_agent.launch_campaign(
                workspace_id=workspace_id,
                name=args["name"],
                channel=args["channel"],
                daily_budget_usd=float(args.get("daily_budget_usd", 50)),
            )
        if tool_name == "launch_outreach":
            kind = args.get("kind", "email_outreach")
            if kind == "direct_mail":
                return self.supervisor.outreach_agent.launch_direct_mail(
                    workspace_id=workspace_id,
                    target_geo=args.get("target", "Austin, TX"),
                    postcard_count=int(args.get("count", 500)),
                )
            return self.supervisor.outreach_agent.launch_email_outreach(
                workspace_id=workspace_id,
                target_role=args.get("target", "Growth Leaders"),
                recipient_count=int(args.get("count", 120)),
            )
        if tool_name == "optimize_budget_causal":
            return self.supervisor.autopilot_agent.optimize_with_causal_mmm(
                workspace_id=workspace_id,
                total_daily_budget_usd=float(args.get("total_daily_budget_usd", 0)),
            )
        if tool_name == "run_autopilot_tick":
            return self.supervisor.autopilot_agent.run_optimization_tick(workspace_id=workspace_id)
        if tool_name == "get_workspace_overview":
            ws = self.db.get_workspace(workspace_id)
            return {
                "workspace": ws["workspace"],
                "brand_kit": ws["brand_kit"],
                "credits": self.db.get_credit_balance(ws["organization"]["id"]),
                "campaigns": self.db.list_campaigns(workspace_id),
                "pending_approvals": self.db.list_approvals(workspace_id, status="pending"),
            }
        if tool_name == "analyze_instagram_page":
            return self.supervisor.instagram_agent.analyze_page(
                workspace_id=workspace_id,
                handle=args.get("handle", ""),
                goal=args.get("goal", "complete_analysis"),
                posts_raw=args.get("posts_raw", ""),
                stories_raw=args.get("stories_raw", ""),
                competitors_raw=args.get("competitors_raw", ""),
                custom_pillars_raw=args.get("custom_pillars_raw", ""),
                internal_notes=args.get("internal_notes", ""),
            )
        if tool_name == "ask_instagram_analyst":
            return self.supervisor.instagram_agent.answer_question(
                workspace_id=workspace_id,
                question=args.get("question", ""),
                audit_id=args.get("audit_id"),
            )
        raise ValueError(f"Unknown MCP tool: {tool_name}")


def run_stdio_server() -> None:
    db = PlatformDatabase()
    supervisor = AICMOSupervisor(db)
    handler = RenderMCPHandler(db, supervisor)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            resp = handler.handle_rpc(req)
            sys.stdout.write(json.dumps(resp, default=str) + "\n")
            sys.stdout.flush()
        except Exception as exc:
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    run_stdio_server()
