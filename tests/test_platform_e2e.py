"""
tests/test_platform_e2e.py - End-to-End Tests for Contagious Autonomous AI CMO Platform
Covers onboarding, creative rendering, landing pages + CAPI tracking, paid ads + guardrails,
email/direct mail, Contagious causal optimization, approvals, CMO chat, billing, and MCP.
"""

from __future__ import annotations
import json
from pathlib import Path
import tempfile
import unittest

from src.platform.api_router import PlatformAPIRouter
from src.platform.db import PlatformDatabase


class TestRenderPlatformE2E(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_platform.db"
        self.db = PlatformDatabase(db_path=self.db_path)
        self.router = PlatformAPIRouter(db=self.db)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _post(self, path: str, payload: dict):
        code, ctype, body = self.router.handle_post(path, payload)
        return code, json.loads(body.decode("utf-8"))

    def _get(self, path: str):
        code, ctype, body = self.router.handle_get(path)
        return code, ctype, body

    def test_01_workspace_and_onboarding(self):
        code, _, body = self._get("/api/v1/workspace")
        self.assertEqual(code, 200)
        ws = json.loads(body.decode("utf-8"))
        self.assertEqual(ws["credits"]["available_credits"], 20000)

        code, res = self._post(
            "/api/v1/onboarding",
            {
                "domain_url": "https://offline-nonexistent-demo-brand.invalid",
                "monthly_budget_usd": 4000,
                "primary_goal": "purchases",
                "autopilot_mode": "bounded_autopilot",
                "business_description": "Smart hydration bottle for athletes.",
            },
        )
        self.assertEqual(code, 200)
        self.assertEqual(res["workspace"]["monthly_budget_cents"], 400000)
        self.assertGreaterEqual(len(res["brand_kit"]["icps"]), 2)

    def test_02_creative_studio_and_credit_ledger(self):
        code, res = self._post(
            "/api/v1/creatives",
            {
                "format": "ugc_video",
                "aspect_ratio": "9:16",
                "actor_name": "Maya (UGC Creator)",
                "hook_angle": "Why athletes are ditching plastic bottles",
            },
        )
        self.assertEqual(code, 200)
        crt = res["creative"]
        self.assertEqual(crt["credits_cost"], 60)
        self.assertGreaterEqual(crt["qa_score"], 80)
        self.assertTrue(crt["media_url"].startswith("/media/"))

        # Verify media file is actually served over GET /media/...
        m_code, m_ctype, m_bytes = self._get(crt["media_url"])
        self.assertEqual(m_code, 200)
        self.assertGreater(len(m_bytes), 500)

        # Verify credit ledger deducted 60 credits (20000 -> 19940)
        bal = self.db.get_credit_balance("org_default")
        self.assertEqual(bal["available_credits"], 19940)

    def test_03_landing_page_and_capi_tracking(self):
        code, res = self._post(
            "/api/v1/pages",
            {"icp_name": "Skincare Enthusiasts", "offer_hook": "Brighter Skin in 14 Days"},
        )
        self.assertEqual(code, 200)
        pg = res["page"]
        live_url = pg["live_url"]

        p_code, p_ctype, p_html = self._get(live_url)
        self.assertEqual(p_code, 200)
        self.assertIn("text/html", p_ctype)
        self.assertIn("Brighter Skin in 14 Days", p_html.decode("utf-8"))

        t_code, t_res = self._post(
            "/api/v1/track",
            {"landing_page_id": pg["id"], "event_name": "purchase", "value_cents": 5800},
        )
        self.assertEqual(t_code, 200)
        pages = self.db.list_landing_pages("ws_default")
        self.assertEqual(pages[0]["conversions"], 1)

    def test_04_paid_campaign_and_guardrail_veto(self):
        # Valid campaign launch
        code, res = self._post(
            "/api/v1/campaigns",
            {"name": "Meta UGC Launch", "channel": "meta_ads", "daily_budget_usd": 45},
        )
        self.assertEqual(code, 200)
        self.assertEqual(res["campaign"]["status"], "active")

        # Policy violation blocked by Compliance Guardrail Agent
        bad_code, bad_res = self._post(
            "/api/v1/campaigns",
            {
                "name": "Bad Claim Test",
                "channel": "meta_ads",
                "daily_budget_usd": 40,
                "copy_text": "100% guaranteed cure overnight!",
            },
        )
        self.assertEqual(bad_code, 400)
        self.assertIn("Blocked", bad_res["error"])

        # Excessive monthly run-rate blocked by budget guardrail
        cap_code, cap_res = self._post(
            "/api/v1/campaigns",
            {
                "name": "Runaway Spend Test",
                "channel": "meta_ads",
                "daily_budget_usd": 500,
            },
        )
        self.assertEqual(cap_code, 400)
        self.assertIn("exceeds workspace monthly cap", cap_res["error"])

    def test_05_outreach_and_direct_mail_svg(self):
        e_code, e_res = self._post(
            "/api/v1/outreach",
            {"kind": "email_outreach", "target": "Spa Directors", "count": 100},
        )
        self.assertEqual(e_code, 200)
        self.assertEqual(len(e_res["outreach"]["sequence"]), 3)

        m_code, m_res = self._post(
            "/api/v1/outreach",
            {"kind": "direct_mail", "target": "Austin 78701", "count": 300, "offer_code": "TRY20"},
        )
        self.assertEqual(m_code, 200)
        proof_url = m_res["outreach"]["proof_url"]
        s_code, s_ctype, s_bytes = self._get(proof_url)
        self.assertEqual(s_code, 200)
        self.assertIn("TRY20", s_bytes.decode("utf-8"))

    def test_06_causal_budget_optimization_and_autopilot_tick(self):
        opt_code, opt_res = self._post("/api/v1/autopilot/optimize_budget", {})
        self.assertEqual(opt_code, 200)
        self.assertGreater(len(opt_res["optimization"]["channel_allocations"]), 0)

        tick_code, tick_res = self._post("/api/v1/autopilot/tick", {})
        self.assertEqual(tick_code, 200)
        self.assertIn("causal_optimization", tick_res)

        # Approve seeded approval request
        apr_code, apr_res = self._post("/api/v1/approvals/apr_seed_01", {"decision": "approved"})
        self.assertEqual(apr_code, 200)
        self.assertEqual(apr_res["approval"]["status"], "executed")

    def test_07_cmo_copilot_and_mcp_server(self):
        c_code, c_res = self._post(
            "/api/v1/cmo/chat",
            {"message": "Generate a static ad and build a landing page, then optimize budget"},
        )
        self.assertEqual(c_code, 200)
        self.assertGreaterEqual(len(c_res["tool_events"]), 3)

        # MCP initialize + tools/list + tools/call
        m1, r1 = self._post("/mcp", {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(m1, 200)
        self.assertEqual(r1["result"]["serverInfo"]["name"], "contagious-cmo")

        m2, r2 = self._post("/mcp", {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        self.assertEqual(m2, 200)
        self.assertGreaterEqual(len(r2["result"]["tools"]), 8)

        m3, r3 = self._post(
            "/mcp",
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "get_workspace_overview", "arguments": {}},
            },
        )
        self.assertEqual(m3, 200)
        self.assertFalse(r3["result"]["isError"])

        # Causal attribution & self-healing directly via AI CMO chatbot
        ca_code, ca_res = self._post(
            "/api/v1/cmo/chat",
            {"message": "Run a causal attribution and self-healing audit on ecommerce sales"},
        )
        self.assertEqual(ca_code, 200)
        self.assertTrue(any(e["agent"] == "causal_supervisor_agent" for e in ca_res["tool_events"]))

    def test_08_billing_connections_and_api_keys(self):
        p_code, p_res = self._post("/api/v1/billing/plan", {"plan_tier": "ultimate"})
        self.assertEqual(p_code, 200)
        self.assertEqual(p_res["credits"]["plan_tier"], "ultimate")

        c_code, c_res = self._post("/api/v1/connections", {"provider": "meta_ads", "account_label": "Act #991"})
        self.assertEqual(c_code, 200)
        self.assertEqual(c_res["connection"]["status"], "connected")

        k_code, k_res = self._post("/api/v1/api_keys", {"label": "CI Runner"})
        self.assertEqual(k_code, 200)
        self.assertTrue(self.db.verify_api_key(k_res["api_key"]["api_key"]))

    def test_09_frontend_assets_served(self):
        for route, expected_sub in [
            ("/", "Contagious"),
            ("/platform-static/styles.css", "--ink"),
            ("/platform-static/app.js", "refreshAll"),
        ]:
            code, ctype, body = self._get(route)
            self.assertEqual(code, 200)
            decoded = body.decode("utf-8")
            self.assertIn(expected_sub, decoded)
            if route == "/":
                self.assertNotIn("view-causal", decoded)
                self.assertNotIn("Causal MMM Lab", decoded)


if __name__ == "__main__":
    unittest.main()
