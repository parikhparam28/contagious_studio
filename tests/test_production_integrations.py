"""
tests/test_production_integrations.py - Production Readiness Integration Tests
Verifies JWT Auth, API Key middleware, Encrypt-then-MAC Vault, Meta/Google Ads live HTTP clients,
Veo/HeyGen polling, Apollo/Resend/Lob clients, Stripe Checkout + Webhook signatures, and Scheduler.
"""

from __future__ import annotations
import hashlib
import hmac
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from src.platform.api_router import PlatformAPIRouter
from src.platform.db import PlatformDatabase
from src.platform.integrations.ads import GoogleAdsClient, MetaAdsClient
from src.platform.integrations.outreach_clients import ApolloLeadsClient, LobDirectMailClient, ResendEmailClient
from src.platform.integrations.stripe_billing import StripeBillingClient
from src.platform.providers import MediaProvider
from src.platform.security import (
    create_access_token,
    decrypt_credentials,
    encrypt_credentials,
    hash_password,
    verify_access_token,
    verify_password,
)


class _MockResponse:
    def __init__(self, json_data=None, content: bytes = b"", status_code: int = 200):
        self._json = json_data or {}
        self.text = json_data if isinstance(json_data, str) else ""
        self.content = content
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._json


class _MockHttpxClient:
    """Routes outbound HTTP calls to deterministic contract stubs and records calls."""

    calls = []

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def post(self, url, **kwargs):
        _MockHttpxClient.calls.append(("POST", url, kwargs))
        if "graph.facebook.com" in url and url.endswith("/campaigns"):
            return _MockResponse({"id": "meta_live_cmp_9001"})
        if "graph.facebook.com" in url and url.endswith("/adsets"):
            return _MockResponse({"id": "meta_live_adset_9002"})
        if "graph.facebook.com" in url:
            return _MockResponse({"success": True})
        if "oauth2.googleapis.com/token" in url:
            return _MockResponse({"access_token": "ya29.mock_access"})
        if "campaignBudgets:mutate" in url:
            return _MockResponse({"results": [{"resourceName": "customers/123/campaignBudgets/456"}]})
        if "campaigns:mutate" in url:
            return _MockResponse({"results": [{"resourceName": "customers/123/campaigns/789"}]})
        if "googleAds:searchStream" in url:
            return _MockResponse([{"results": [{"metrics": {"costMicros": "12500000", "impressions": "4200", "clicks": "140", "conversions": "6", "conversionsValue": "480.0"}}]}])
        if "api.apollo.io" in url:
            return _MockResponse({"people": [{"name": "Taylor Morgan", "email": "taylor@spa.example.com", "title": "Buyer", "organization": {"name": "Glow Spa"}}]})
        if "api.resend.com/emails" in url:
            return _MockResponse({"id": "re_msg_123"})
        if "api.lob.com/v1/postcards" in url:
            return _MockResponse({"id": "psc_live_123", "url": "https://lob.example.com/psc_live_123.pdf"})
        if "api.stripe.com/v1/checkout/sessions" in url:
            return _MockResponse({"id": "cs_test_123", "url": "https://checkout.stripe.com/pay/cs_test_123"})
        if "api.heygen.com/v2/video/generate" in url:
            return _MockResponse({"data": {"video_id": "hg_vid_001"}})
        if "predictLongRunning" in url:
            return _MockResponse({"name": "operations/veo_op_001"})
        return _MockResponse({})

    def get(self, url, **kwargs):
        _MockHttpxClient.calls.append(("GET", url, kwargs))
        if "insights" in url:
            return _MockResponse({"data": [{"spend": "42.50", "impressions": "3100", "clicks": "95", "actions": [{"action_type": "purchase", "value": "4"}], "action_values": [{"action_type": "purchase", "value": "210.00"}]}]})
        if "video_status.get" in url:
            return _MockResponse({"data": {"status": "completed", "video_url": "https://cdn.heygen.example.com/vid.mp4"}})
        if "operations/veo_op_001" in url:
            return _MockResponse({"done": True, "response": {"generateVideoResponse": {"generatedSamples": [{"video": {"uri": "https://generativelanguage.example.com/veo.mp4"}}]}}})
        if url.endswith(".mp4") or "veo.mp4" in url:
            return _MockResponse(content=b"MOCK_MP4_BINARY_STREAM")
        return _MockResponse({})


class TestProductionIntegrations(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = PlatformDatabase(db_path=Path(self.tmp.name) / "prod_test.db")
        self.router = PlatformAPIRouter(db=self.db)
        _MockHttpxClient.calls = []

    def tearDown(self):
        self.router.scheduler.stop()
        self.tmp.cleanup()

    def test_01_crypto_jwt_and_vault_integrity(self):
        pw_hash = hash_password("super-secret-pass", iterations=5000)
        self.assertTrue(verify_password("super-secret-pass", pw_hash))
        self.assertFalse(verify_password("wrong-pass", pw_hash))

        token = create_access_token({"sub": "usr_1", "org_id": "org_1"})
        claims = verify_access_token(token)
        self.assertIsNotNone(claims)
        self.assertEqual(claims["sub"], "usr_1")
        self.assertIsNone(verify_access_token(token + "tamper"))

        enc = encrypt_credentials({"access_token": "tok_secret_123"})
        self.assertNotIn("tok_secret_123", enc)
        self.assertEqual(decrypt_credentials(enc)["access_token"], "tok_secret_123")
        with self.assertRaises(ValueError):
            decrypt_credentials(enc[:-3] + "xxx")

    def test_02_require_auth_middleware_and_multitenant_signup(self):
        with patch.dict(os.environ, {"REQUIRE_AUTH": "1"}):
            # Health probes remain public
            hc, _, _ = self.router.handle_get("/healthz")
            self.assertEqual(hc, 200)

            # Protected API blocked without Bearer token
            c_unauth, _, _ = self.router.handle_get("/api/v1/workspace")
            self.assertEqual(c_unauth, 401)

            # Signup returns JWT and isolated workspace
            sc, _, sbody = self.router.handle_post(
                "/api/v1/auth/signup",
                {"email": "newfounder@brand.com", "password": "password123", "full_name": "Alex"},
            )
            self.assertEqual(sc, 200)
            sdata = json.loads(sbody.decode("utf-8"))
            jwt = sdata["token"]
            self.assertEqual(sdata["user"]["email"], "newfounder@brand.com")

            # Authenticated access succeeds
            c_auth, _, abody = self.router.handle_get("/api/v1/workspace", headers={"Authorization": f"Bearer {jwt}"})
            self.assertEqual(c_auth, 200)
            ws_data = json.loads(abody.decode("utf-8"))
            self.assertEqual(ws_data["credits"]["available_credits"], 8000)

            # API Key access also succeeds
            c_key, _, _ = self.router.handle_get(
                "/api/v1/workspace",
                headers={"Authorization": "Bearer rk_live_demo_contagious_render_001"},
            )
            self.assertEqual(c_key, 200)

    def test_03_live_meta_and_google_ads_clients(self):
        self.db.upsert_connection(
            "ws_default",
            "meta_ads",
            "Live Meta BM",
            {"access_token": "EAAG_live_mock", "ad_account_id": "act_998877"},
        )
        with patch("src.platform.integrations.ads.httpx.Client", _MockHttpxClient):
            res = self.router.supervisor.buyer_agent.launch_campaign(
                workspace_id="ws_default",
                name="Live Meta Launch",
                channel="meta_ads",
                daily_budget_usd=40.0,
            )
            self.assertEqual(res["dispatch"]["mode"], "live")
            self.assertEqual(res["campaign"]["external_campaign_id"], "meta_live_cmp_9001")

            synced = self.router.supervisor.buyer_agent.sync_or_simulate_metrics("ws_default")
            meta_row = next(c for c in synced if c["id"] == res["campaign"]["id"])
            self.assertEqual(meta_row["spend_cents"], 4250)
            self.assertEqual(meta_row["revenue_cents"], 21000)

            # Google Ads direct client check
            gclient = GoogleAdsClient("dev", "cid", "csec", "rtok", "123-456-7890")
            gres = gclient.create_campaign("Search Live", 5000, channel="google_ads", initial_status="active")
            self.assertEqual(gres["external_campaign_id"], "789")
            gmetrics = gclient.fetch_insights("789")
            self.assertEqual(gmetrics["spend_cents"], 1250)

    def test_04_live_heygen_and_veo_polling(self):
        with patch.dict(os.environ, {"HEYGEN_API_KEY": "hg_test", "GEMINI_API_KEY": "gem_test"}), \
             patch("src.platform.providers.httpx.Client", _MockHttpxClient):
            hg_path = MediaProvider._try_heygen_avatar_video("crt_test_hg", "Try our serum", "9:16", poll_interval_sec=0.0, max_polls=2)
            self.assertIsNotNone(hg_path)
            self.assertEqual(hg_path.read_bytes(), b"MOCK_MP4_BINARY_STREAM")

            veo_path = MediaProvider._try_veo_video("crt_test_veo", "Acme", "Serum", "Glow fast", "16:9", poll_interval_sec=0.0, max_polls=2)
            self.assertIsNotNone(veo_path)
            self.assertEqual(veo_path.read_bytes(), b"MOCK_MP4_BINARY_STREAM")

    def test_05_live_apollo_resend_and_lob_outreach(self):
        with patch.dict(os.environ, {"APOLLO_API_KEY": "ap_test", "RESEND_API_KEY": "re_test", "LOB_API_KEY": "lob_test"}), \
             patch("src.platform.integrations.outreach_clients.httpx.Client", _MockHttpxClient):
            email_out = self.router.supervisor.outreach_agent.launch_email_outreach("ws_default", target_role="Buyer", recipient_count=5)
            self.assertEqual(email_out["sent_count"], 1)
            leads = self.db.list_outreach_leads("ws_default", email_out["id"])
            self.assertEqual(leads[0]["email"], "taylor@spa.example.com")

            lob_out = self.router.supervisor.outreach_agent.launch_direct_mail(
                "ws_default",
                target_geo="Austin TX",
                postcard_count=100,
                offer_code="LIVE20",
                sample_recipient={"name": "Jane", "address_line1": "10 Main", "address_city": "Austin", "address_state": "TX", "address_zip": "78701"},
            )
            self.assertEqual(lob_out["sequence"][0]["provider"], "lob_live")

    def test_06_stripe_checkout_and_signed_webhook_idempotency(self):
        secret = "whsec_test_secret"
        with patch.dict(os.environ, {"STRIPE_SECRET_KEY": "sk_test_123", "STRIPE_WEBHOOK_SECRET": secret}), \
             patch("src.platform.integrations.stripe_billing.httpx.Client", _MockHttpxClient):
            c_code, _, c_body = self.router.handle_post("/api/v1/billing/checkout", {"plan_tier": "ultimate"})
            self.assertEqual(c_code, 200)
            self.assertIn("checkout.stripe.com", json.loads(c_body.decode("utf-8"))["checkout_url"])

            event_payload = json.dumps({
                "id": "evt_stripe_999",
                "type": "checkout.session.completed",
                "data": {"object": {"client_reference_id": "org_default", "metadata": {"org_id": "org_default", "plan_tier": "ultimate"}}},
            }).encode("utf-8")

            # Invalid signature rejected
            bad_code, _, _ = self.router.handle_post(
                "/api/v1/webhooks/stripe",
                json.loads(event_payload),
                headers={"Stripe-Signature": "t=123,v1=bad"},
                raw_body=event_payload,
            )
            self.assertEqual(bad_code, 400)

            # Valid signature upgrades plan and grants 40,000 credits
            ts = str(int(time.time()))
            sig = hmac.new(secret.encode("utf-8"), f"{ts}.".encode("utf-8") + event_payload, hashlib.sha256).hexdigest()
            good_code, _, good_body = self.router.handle_post(
                "/api/v1/webhooks/stripe",
                json.loads(event_payload),
                headers={"Stripe-Signature": f"t={ts},v1={sig}"},
                raw_body=event_payload,
            )
            self.assertEqual(good_code, 200)
            self.assertEqual(json.loads(good_body.decode("utf-8"))["credits_granted"], 40000)

            # Duplicate delivery ignored idempotently
            dup_code, _, dup_body = self.router.handle_post(
                "/api/v1/webhooks/stripe",
                json.loads(event_payload),
                headers={"Stripe-Signature": f"t={ts},v1={sig}"},
                raw_body=event_payload,
            )
            self.assertEqual(dup_code, 200)
            self.assertEqual(json.loads(dup_body.decode("utf-8"))["status"], "duplicate_ignored")

    def test_07_scheduler_and_health_probes(self):
        code_r, _, body_r = self.router.handle_get("/readyz")
        self.assertEqual(code_r, 200)
        self.assertEqual(json.loads(body_r.decode("utf-8"))["status"], "ready")

        s1, _, b1 = self.router.handle_post("/api/v1/scheduler/start", {})
        self.assertEqual(s1, 200)
        self.assertTrue(json.loads(b1.decode("utf-8"))["scheduler"]["running"])

        run_res = self.router.scheduler.run_once()
        self.assertEqual(run_res["cycles_completed"], 1)

        s2, _, b2 = self.router.handle_post("/api/v1/scheduler/stop", {})
        self.assertEqual(s2, 200)
        self.assertFalse(json.loads(b2.decode("utf-8"))["scheduler"]["running"])

    def test_08_smtp_email_connect_test_and_drip_automation(self):
        sent_messages = []

        class _MockSMTP:
            def __init__(self, host, port, timeout=12):
                self.host = host
                self.port = port

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def ehlo(self):
                pass

            def starttls(self, context=None):
                pass

            def login(self, user, password):
                self.user = user

            def noop(self):
                pass

            def send_message(self, msg):
                sent_messages.append(msg)

        with patch("src.platform.integrations.outreach_clients.smtplib.SMTP", _MockSMTP):
            # 1. Connect & verify Gmail SMTP account
            c_code, _, c_body = self.router.handle_post(
                "/api/v1/email/connect",
                {
                    "provider": "smtp_email",
                    "host": "smtp.gmail.com",
                    "port": 587,
                    "username": "founder@contagious.ai",
                    "password": "app-password-16ch",
                    "verify": True,
                },
            )
            self.assertEqual(c_code, 200)
            self.assertTrue(json.loads(c_body.decode("utf-8"))["verified"])

            # 2. Send test email
            t_code, _, t_body = self.router.handle_post(
                "/api/v1/email/test",
                {"to_email": "prospect@acme.com"},
            )
            self.assertEqual(t_code, 200)
            self.assertTrue(json.loads(t_body.decode("utf-8"))["sent"])
            self.assertEqual(len(sent_messages), 1)
            self.assertIn("List-Unsubscribe", sent_messages[0])

            # 3. Launch multi-step drip campaign -> sends Step 1 immediately
            l_code, _, l_body = self.router.handle_post(
                "/api/v1/outreach",
                {
                    "kind": "email_outreach",
                    "target": "VP Marketing",
                    "recipient_emails": "alex@buyer.com",
                },
            )
            self.assertEqual(l_code, 200)
            self.assertEqual(len(sent_messages), 2)

            # 4. Fast-forward clock +3 days -> process_due_drips sends Step 2 automatically
            future_iso = "2099-01-01T00:00:00+00:00"
            d_code, _, d_body = self.router.handle_post(
                "/api/v1/outreach/process_drips",
                {"now_iso": future_iso},
            )
            self.assertEqual(d_code, 200)
            d_data = json.loads(d_body.decode("utf-8"))
            self.assertEqual(d_data["sent"], 1)
            self.assertEqual(len(sent_messages), 3)

    def test_09_instant_test_inbox_and_gmail_oauth(self):
        class _EmailMockClient(_MockHttpxClient):
            def post(self, url, **kwargs):
                if "api.nodemailer.com/user" in url:
                    return _MockResponse({"user": "ethereal_user@ethereal.email", "pass": "eth_pass", "smtp": {"host": "smtp.ethereal.email", "port": 587}, "web": "https://ethereal.email/messages"})
                if "oauth2.googleapis.com/token" in url:
                    return _MockResponse({"access_token": "ya29.gmail_token", "refresh_token": "1//refresh_tok"})
                if "gmail.googleapis.com" in url:
                    return _MockResponse({"id": "gmail_msg_01"})
                return super().post(url, **kwargs)

            def get(self, url, **kwargs):
                if "userinfo" in url:
                    return _MockResponse({"email": "founder@gmail.com"})
                return super().get(url, **kwargs)

        with patch("httpx.Client", _EmailMockClient):
            # Priority 0: Zero-jargon 1-click quick_enable (with mocked Ethereal fallback)
            q_code, _, q_body = self.router.handle_post(
                "/api/v1/email/quick_enable",
                {"display_name": "Kid Brand", "reply_to_email": "kid@gmail.com"},
            )
            self.assertEqual(q_code, 200)
            q_data = json.loads(q_body.decode("utf-8"))
            self.assertEqual(q_data["mode"], "instant_mailbox")
            self.assertEqual(q_data["reply_to"], "kid@gmail.com")

            i_code, _, i_body = self.router.handle_post("/api/v1/email/instant_test_inbox", {})
            self.assertEqual(i_code, 200)
            self.assertEqual(json.loads(i_body.decode("utf-8"))["email"], "ethereal_user@ethereal.email")

            # Configure Google OAuth App via UI endpoint (without polluting repo .env)
            cfg_code, _, cfg_body = self.router.handle_post(
                "/api/v1/email/oauth/google/config",
                {"client_id": "gcid", "client_secret": "gcsec", "persist_env": False},
            )
            self.assertEqual(cfg_code, 200)
            self.assertIn("accounts.google.com", json.loads(cfg_body.decode("utf-8"))["auth_url"])

            s_code, _, s_body = self.router.handle_get("/api/v1/email/oauth/google/start")
            self.assertEqual(s_code, 200)
            self.assertIn("accounts.google.com", json.loads(s_body.decode("utf-8"))["auth_url"])

            cb_code, _, _ = self.router.handle_get("/api/v1/email/oauth/google/callback", query={"code": ["auth_code_1"], "state": ["ws_default"]})
            self.assertEqual(cb_code, 200)

            t_code, _, t_body = self.router.handle_post("/api/v1/email/test", {"to_email": "lead@acme.com"})
            self.assertEqual(t_code, 200)
            self.assertEqual(json.loads(t_body.decode("utf-8"))["mode"], "live_gmail_oauth")

            # Rotating to a different OAuth client clears stale gmail_oauth token from the old client
            rot_code, _, _ = self.router.handle_post(
                "/api/v1/email/oauth/google/config",
                {"client_id": "gcid_new", "client_secret": "gcsec_new", "persist_env": False},
            )
            self.assertEqual(rot_code, 200)
            self.assertIsNone(self.db.get_decrypted_connection("ws_default", "gmail_oauth"))

            err_code, _, err_body = self.router.handle_get(
                "/api/v1/email/oauth/google/callback",
                query={"error": ["access_denied"], "error_description": ["App is in testing"]},
            )
            self.assertEqual(err_code, 400)
            self.assertIn("access_denied", err_body.decode("utf-8"))

            from src.platform.integrations.outreach_clients import _build_email_message

            gm_msg = _build_email_message(
                from_email="sender@gmail.com",
                to_email="lead@example.com",
                subject="Quick intro",
                text_body="Hi there,\n\nLine two here.",
                unsubscribe_url="https://contagious.ai/unsubscribe",
            )
            self.assertNotIn("List-Unsubscribe", gm_msg)
            self.assertIn("Date", gm_msg)
            self.assertIn("Message-ID", gm_msg)
            self.assertTrue(gm_msg.is_multipart())
            self.assertIn("<p style=", gm_msg.get_body(preferencelist=("html",)).get_content())

    def test_10_instagram_page_intelligence_agent_and_report(self):
        # 1. Analyze via user-supplied CSV post export + workspace internal data
        csv_posts = "\n".join([
            "caption,media_type,likes,comments,saves,shares,reach,timestamp",
            '"3 silent mistakes slowing growth\n\nSave this checklist! Comment START.",REELS,410,42,120,45,7800,2026-11-24T12:00:00Z',
            '"Customer case study: 3.4x lift in 14 days\n\nTap link in bio.",CAROUSEL_ALBUM,260,24,78,22,4200,2026-11-21T12:00:00Z',
            '"Happy Monday!",IMAGE,22,1,0,0,410,2026-11-18T12:00:00Z',
        ])
        a_code, _, a_body = self.router.handle_post(
            "/api/v1/instagram/analyze",
            {
                "handle": "https://instagram.com/contagious.studio/",
                "goal": "leads_and_sales",
                "competitors_raw": "@rival_brand",
                "custom_pillars_raw": "Mistakes & Teardowns: mistakes,checklist",
                "followers_count": 3200,
                "bio": "Contagious Studio | Growth Systems",
                "posts_raw": csv_posts.replace("Save this checklist! Comment START.", "Save this checklist! Comment START. #metaads #growth"),
                "internal_notes": "Focus on boutique retail buyers & DM leads",
                "include_internal_data": True,
            },
        )
        self.assertEqual(a_code, 200)
        audit = json.loads(a_body.decode("utf-8"))["audit"]
        self.assertEqual(audit["handle"], "contagious.studio")
        self.assertEqual(audit["data_source"], "user_post_export")
        self.assertEqual(audit["post_count"], 3)
        self.assertEqual(len(audit["post_analyses"]), 3)
        self.assertIn("REELS", audit["metrics_summary"]["format_breakdown"])
        self.assertIn("Mistakes & Teardowns", audit["metrics_summary"]["pillar_breakdown"])
        self.assertGreater(len(audit["metrics_summary"]["hashtag_leaderboard"]), 0)
        self.assertEqual(len(audit["metrics_summary"]["heatmap"]), 42)
        self.assertGreater(len(audit["metrics_summary"]["competitor_benchmark"]["competitors"]), 0)
        self.assertIn("# Instagram Page Intelligence Report: @contagious.studio", audit["report_markdown"])
        self.assertGreaterEqual(audit["overall_score"], 10)

        # CSV export & conversational AI Analyst Q&A
        csv_code, csv_ctype, csv_bytes = self.router.handle_get("/api/v1/instagram/export_csv", query={"audit_id": [audit["id"]]})
        self.assertEqual(csv_code, 200)
        self.assertIn("text/csv", csv_ctype)
        self.assertIn("er_by_followers_pct", csv_bytes.decode("utf-8"))

        ask_code, _, ask_body = self.router.handle_post("/api/v1/instagram/ask", {"question": "What are the best hashtags and competitors?"})
        self.assertEqual(ask_code, 200)
        self.assertIn("answer", json.loads(ask_body.decode("utf-8")))

        # 2. Verify persistence via GET /api/v1/instagram/audits
        g_code, _, g_body = self.router.handle_get("/api/v1/instagram/audits")
        self.assertEqual(g_code, 200)
        audits_list = json.loads(g_body.decode("utf-8"))["audits"]
        self.assertEqual(len(audits_list), 1)
        self.assertEqual(audits_list[0]["id"], audit["id"])

        # 3. Verify live Graph API path (with mocked Graph responses)
        class _IGMockClient(_MockHttpxClient):
            def get(self, url, **kwargs):
                params = kwargs.get("params") or {}
                fields = params.get("fields", "")
                if "/media" in url:
                    return _MockResponse({
                        "data": [
                            {
                                "id": "m_1",
                                "caption": "How to double conversions in 7 days\n\nSave this guide.",
                                "media_type": "VIDEO",
                                "media_product_type": "REELS",
                                "timestamp": "2026-11-25T10:00:00Z",
                                "like_count": 520,
                                "comments_count": 38,
                                "permalink": "https://instagram.com/p/m_1",
                            }
                        ]
                    })
                if "/stories" in url:
                    return _MockResponse({"data": [{"id": "s_1", "caption": "Daily poll! DM START", "timestamp": "2026-11-26T10:00:00Z"}]})
                if "/insights" in url:
                    if params.get("metric") == "follower_demographics":
                        return _MockResponse({"data": [{"total_value": {"breakdowns": [{"results": [{"dimension_values": ["25-34"], "value": 60}]}]}}]})
                    if "exits" in str(params.get("metric", "")):
                        return _MockResponse({"data": [{"name": "reach", "values": [{"value": 900}]}, {"name": "exits", "values": [{"value": 90}]}, {"name": "replies", "values": [{"value": 15}]}]})
                    return _MockResponse({"data": [{"name": "reach", "values": [{"value": 6400}]}, {"name": "saved", "values": [{"value": 110}]}]})
                if "business_discovery" in fields:
                    return _MockResponse({
                        "business_discovery": {
                            "username": "rival_live",
                            "name": "Rival Live",
                            "followers_count": 7200,
                            "media_count": 120,
                            "media": {"data": [{"id": "r_1", "caption": "Compare #growth", "media_type": "CAROUSEL_ALBUM", "like_count": 210, "comments_count": 14}]},
                        }
                    })
                if "biography" in fields:
                    return _MockResponse({
                        "id": "178414000001",
                        "username": "contagious.studio",
                        "name": "Contagious Studio",
                        "biography": "AI Growth Studio | DM START",
                        "followers_count": 5400,
                        "follows_count": 120,
                        "media_count": 48,
                        "website": "https://contagious.studio",
                    })
                return super().get(url, **kwargs)

        self.router.handle_post(
            "/api/v1/connections",
            {
                "provider": "instagram",
                "account_label": "@contagious.studio",
                "credentials": {"access_token": "ig_live_tok", "ig_user_id": "178414000001"},
            },
        )
        with patch("httpx.Client", _IGMockClient):
            l_code, _, l_body = self.router.handle_post(
                "/api/v1/instagram/analyze",
                {"handle": "@contagious.studio", "competitors_raw": "@rival_live", "goal": "follower_growth"},
            )
        self.assertEqual(l_code, 200)
        live_audit = json.loads(l_body.decode("utf-8"))["audit"]
        self.assertEqual(live_audit["data_source"], "live_graph_api")
        self.assertEqual(live_audit["post_analyses"][0]["saved"], 110)
        self.assertEqual(live_audit["metrics_summary"]["stories_summary"]["count"], 1)
        self.assertEqual(live_audit["metrics_summary"]["competitor_benchmark"]["competitors"][0]["data_source"], "live_business_discovery")

        # 4. Verify AI CMO Copilot & MCP routing for Instagram analysis + Q&A
        c_code, _, c_body = self.router.handle_post("/api/v1/cmo/chat", {"message": "Analyze @contagious.studio instagram page and give a report"})
        self.assertEqual(c_code, 200)
        c_data = json.loads(c_body.decode("utf-8"))
        self.assertTrue(any(ev.get("agent") == "instagram_audit_agent" for ev in c_data["tool_events"]))

        m_code, _, m_body = self.router.handle_post(
            "/mcp",
            {"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "analyze_instagram_page", "arguments": {"handle": "contagious.studio"}}},
        )
        self.assertEqual(m_code, 200)
        self.assertFalse(json.loads(m_body.decode("utf-8"))["result"]["isError"])

        m2_code, _, m2_body = self.router.handle_post(
            "/mcp",
            {"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "ask_instagram_analyst", "arguments": {"question": "What is my best posting time?"}}},
        )
        self.assertEqual(m2_code, 200)
        self.assertFalse(json.loads(m2_body.decode("utf-8"))["result"]["isError"])

        # 5. Verify full-caption CTA detection (>300 chars) & zero platform leak in customer copy
        long_cap = (
            "Detailed winter layering teardown covering shoulder seam pitch, collar interlining structure, and natural drape across studio daylight shots. "
            * 3
            + "\nDM us the word RARELINEN for direct blazer and shirt links."
        )
        self.assertGreater(len(long_cap), 300)
        self.assertEqual(self.router.supervisor.instagram_agent._detect_cta(long_cap), "DM Keyword")
        self.assertNotIn("Shopify", audit["recommendations"]["cmo_intelligence"]["suggestive_next_post_plan"].get("caption_copy", ""))

    def test_11_multi_brand_dynamic_audits_and_anti_leakage(self):
        """Ensure @bombayperfumery and unknown handles generate dynamic non-leaking gated reports while preserving @rarerabbit_in."""
        # 1. Fragrance brand (@bombayperfumery) including accidental self-handle in competitors
        b_code, _, b_body = self.router.handle_post(
            "/api/v1/instagram/analyze",
            {
                "handle": "@bombayperfumery",
                "competitors_raw": "@bombayperfumery, @isakfragrances, @boondfragrances, @nasoprofumi",
                "goal": "lead_generation",
            },
        )
        self.assertEqual(b_code, 200)
        b_audit = json.loads(b_body.decode("utf-8"))["audit"]
        b_rec = b_audit["recommendations"]
        b_cmo = b_rec["cmo_intelligence"]
        b_nxt = b_cmo["suggestive_next_post_plan"]
        b_comp = b_audit["metrics_summary"]["competitor_benchmark"]["competitors"]

        self.assertIn("fragrance", b_audit["profile"]["category"].lower())
        self.assertFalse(b_cmo["data_sufficiency"]["gate_passed"])
        self.assertTrue(b_rec["quality_gate_report"]["passed"], msg=f"Quality gate issues: {b_rec['quality_gate_report']}")

        # Core deliverable (Sections 1 & 2) + 1-row-per-field intake form must be populated
        self.assertTrue(b_nxt.get("owner_card"))
        self.assertTrue(b_nxt.get("product_featured"))
        self.assertEqual(len(b_nxt["carousel_auto_publish_tier"]["slides"]), 5)
        self.assertGreaterEqual(len(b_nxt.get("owner_intake_form", [])), 7)
        self.assertTrue(b_nxt.get("dm_automation_spec", {}).get("trigger_word"))
        self.assertNotEqual(b_cmo["bio_keyword"], b_cmo["post_keyword"])
        self.assertNotEqual(b_cmo["post_keyword"], "RARELINEN")

        # Posts #1 and #3 must have distinct fixes (pyramid vs layering)
        self.assertNotEqual(b_audit["post_analyses"][0]["recommendation"], b_audit["post_analyses"][2]["recommendation"])

        # Benchmark headline must disclose simulated nature
        self.assertIn("simulated", b_audit["metrics_summary"]["competitor_benchmark"]["opportunity_gap"].lower())

        # Scheduling must be strictly blocked on all calendar rows and follow ~3 posts/wk cadence
        b_cal = b_cmo["content_calendar_14_day"]
        self.assertLessEqual(len(b_cal), 10)
        self.assertTrue(all(not r["can_schedule"] for r in b_cal))
        self.assertTrue(all("blocked" in str(r["status"]).lower() for r in b_cal))

        # No Rare Rabbit leaks, guessed collection URLs, apparel leftovers, or raw API field names in owner copy
        b_json_low = json.dumps(b_rec, ensure_ascii=False).lower()
        for bad_tok in (
            "rarelinen", "rareguide", "navy blazer", "travel capsule runs",
            "not live rare rabbit", "mon, dec 7+", "rated 4.9/5",
            "10,000+ customers", "9 months refining", "the 60-second teardown",
            "show common frustration", "blueprint 1:", "winter layering saves",
            "/collections/perfumes", "/collections/discovery",
            "craft & fabric", "education & styling", "colors:",
        ):
            self.assertNotIn(bad_tok, b_json_low, msg=f"Unexpected leak/filler token: {bad_tok}")
        self.assertNotIn("CAROUSEL_ALBUM", json.dumps(b_rec, ensure_ascii=False))

        # No self-comparison, no apparel peer pillars, and no identical cloned peers
        peer_handles = [c["handle"].lower() for c in b_comp]
        self.assertNotIn("bombayperfumery", peer_handles)
        self.assertTrue(all(c["top_pillar"] not in ("Craft & Fabric", "Education & Styling") for c in b_comp))
        self.assertGreaterEqual(len({c["followers_count"] for c in b_comp}), 2)
        self.assertGreaterEqual(len({c["avg_public_er_pct"] for c in b_comp}), 2)

        # Mocked website catalog pre-fill test (Shopify /products.json + collection bio upgrade)
        class _SiteMockClient(_MockHttpxClient):
            def get(self, url, **kwargs):
                if "/products.json" in url:
                    return _MockResponse({
                        "products": [
                            {
                                "title": "Chai Musk Eau de Parfum",
                                "handle": "chai-musk",
                                "product_type": "Fine Fragrance",
                                "body_html": "<p>Warm spiced tea and musk</p>",
                                "variants": [{"title": "100ml", "price": "4100"}],
                            },
                            {
                                "title": "PONDICHERRY YELLOW",
                                "handle": "pondicherry-yellow",
                                "product_type": "Home Fragrance",
                                "tags": "candle, yellow",
                                "body_html": (
                                    "<p>Sun-warmed marigold and quiet afternoons in a coastal courtyard. "
                                    "A lingering memory captured for slow mornings. Burn on a heatproof tray.</p>"
                                ),
                                "variants": [{"title": "Default Title", "price": "1500.00"}],
                            },
                            {
                                "title": "MOON SET",
                                "handle": "moon-set",
                                "product_type": "Gift Set",
                                "tags": "gifting, limited",
                                "body_html": (
                                    "<p>Two evocative blends curated for evening gifting. "
                                    "Store away from direct sunlight.</p>"
                                ),
                                "variants": [
                                    {"title": "Devdar Spring", "price": "1500.00"},
                                    {"title": "Blushing Oud", "price": "1500.00"},
                                ],
                            },
                            {
                                "title": "Calling Card Gift Box",
                                "handle": "calling-card-gift-box",
                                "product_type": "Candle",
                                "body_html": "<p>Hand-poured scented candle in a brass keepsake tin.</p>",
                                "variants": [{"title": "Default Title", "price": "1500.00"}],
                            },
                            {
                                "title": "Discovery Sampler Box",
                                "handle": "discovery-sampler-box",
                                "product_type": "Discovery Kit",
                                "body_html": "<p>Sample set of studio vials</p>",
                                "variants": [{"title": "5 x 2ml", "price": "1250"}],
                            },
                        ]
                    })
                return _MockResponse(
                    '<html><head><meta name="description" content="Small-batch studio scents"></head>'
                    '<body><a href="/collections/bestsellers">Bestsellers</a></body></html>'
                )

        with patch("httpx.Client", _SiteMockClient):
            wp_code, _, wp_body = self.router.handle_post(
                "/api/v1/instagram/analyze",
                {"handle": "@bombayperfumery", "goal": "sales"},
            )
            wp_code_2, _, wp_body_2 = self.router.handle_post(
                "/api/v1/instagram/analyze",
                {"handle": "@bombayperfumery", "goal": "sales"},
            )
        self.assertEqual(wp_code, 200)
        self.assertEqual(wp_code_2, 200)
        wp_raw = wp_body.decode("utf-8")
        self.assertNotIn("standard bottle / size", wp_raw.lower())
        wp_payload = json.loads(wp_raw)
        wp_payload_2 = json.loads(wp_body_2.decode("utf-8"))
        wp_audit = wp_payload["audit"]
        wp_cmo = wp_audit["recommendations"]["cmo_intelligence"]
        self.assertTrue(wp_cmo["data_sufficiency"]["website_prefilled"])
        self.assertIn("Chai Musk", wp_cmo["suggestive_next_post_plan"]["product_featured"])
        self.assertIn("https://bombayperfumery.com/products/chai-musk", wp_cmo["suggestive_next_post_plan"]["dm_automation_spec"]["instant_response"])
        self.assertIn("/collections/bestsellers", wp_audit["recommendations"]["suggested_bio"])
        self.assertEqual(
            wp_audit["metrics_summary"]["avg_engagement_rate_pct"],
            wp_payload_2["audit"]["metrics_summary"]["avg_engagement_rate_pct"],
        )

        # Verify PONDICHERRY YELLOW & MOON SET classification, variant_options, and brand_copy
        catalog_items = wp_cmo["product_intelligence"]["full_catalog_apparel"]
        by_title = {item.get("hero_sku"): item for item in catalog_items if isinstance(item, dict)}
        self.assertIn("PONDICHERRY YELLOW", by_title)
        self.assertEqual(by_title["PONDICHERRY YELLOW"]["volumes"], "size unknown")
        self.assertIn("Candle", by_title["PONDICHERRY YELLOW"]["category"])
        self.assertTrue(by_title["PONDICHERRY YELLOW"].get("brand_copy"))
        self.assertTrue(by_title["PONDICHERRY YELLOW"]["brand_copy"].endswith("."))
        self.assertNotEqual(
            by_title["PONDICHERRY YELLOW"]["brand_copy"],
            by_title["PONDICHERRY YELLOW"].get("care_instructions"),
        )

        self.assertIn("MOON SET", by_title)
        self.assertEqual(by_title["MOON SET"]["category"], "Gift Box / Set")
        self.assertIn("Devdar Spring", by_title["MOON SET"].get("variant_options", ""))
        self.assertEqual(by_title["MOON SET"]["volumes"], "size unknown")
        self.assertNotIn("MOON SET", wp_cmo["suggestive_next_post_plan"]["product_featured"])

        self.assertIn("Discovery Sampler Box", by_title)
        self.assertEqual(by_title["Discovery Sampler Box"]["category"], "Sampler / Discovery Kit")
        self.assertFalse(wp_cmo["suggestive_next_post_plan"]["publish_placeholder_scan"]["publish_ready"])

        # Peer repeatability and non-cloning (@bellavitaorganic vs @neeshperfumes)
        bv_code, _, bv_body = self.router.handle_post(
            "/api/v1/instagram/analyze",
            {"handle": "@bellavitaorganic", "goal": "sales"},
        )
        np_code, _, np_body = self.router.handle_post(
            "/api/v1/instagram/analyze",
            {"handle": "@neeshperfumes", "goal": "sales"},
        )
        self.assertEqual(bv_code, 200)
        self.assertEqual(np_code, 200)
        bv_summary = json.loads(bv_body.decode("utf-8"))["audit"]["metrics_summary"]
        np_summary = json.loads(np_body.decode("utf-8"))["audit"]["metrics_summary"]
        self.assertNotEqual(
            bv_summary["avg_engagement_rate_pct"],
            np_summary["avg_engagement_rate_pct"],
        )

        # 2. Unknown brand (@aurabotanicals)
        u_code, _, u_body = self.router.handle_post(
            "/api/v1/instagram/analyze",
            {"handle": "@aurabotanicals", "goal": "sales"},
        )
        self.assertEqual(u_code, 200)
        u_audit = json.loads(u_body.decode("utf-8"))["audit"]
        u_rec = u_audit["recommendations"]
        self.assertTrue(u_rec["quality_gate_report"]["passed"], msg=f"Unknown brand gate issues: {u_rec['quality_gate_report']}")
        self.assertFalse(u_rec["cmo_intelligence"]["data_sufficiency"]["gate_passed"])
        self.assertTrue(u_rec["cmo_intelligence"]["suggestive_next_post_plan"].get("owner_card"))
        u_peers = u_audit["metrics_summary"]["competitor_benchmark"]["competitors"]
        self.assertGreaterEqual(len({c["followers_count"] for c in u_peers}), 2)

        # 3. Curated showcase (@rarerabbit_in) still intact
        r_code, _, r_body = self.router.handle_post(
            "/api/v1/instagram/analyze",
            {"handle": "@rarerabbit_in", "goal": "sales"},
        )
        self.assertEqual(r_code, 200)
        r_cmo = json.loads(r_body.decode("utf-8"))["audit"]["recommendations"]["cmo_intelligence"]
        self.assertTrue(r_cmo["data_sufficiency"]["gate_passed"])
        self.assertEqual(r_cmo["bio_keyword"], "RAREGUIDE")
        self.assertEqual(r_cmo["post_keyword"], "RARELINEN")


if __name__ == "__main__":
    unittest.main()
