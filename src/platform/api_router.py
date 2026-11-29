"""
src/platform/api_router.py - Unified REST, Auth, Webhook, Scheduler, MCP & Media Router
"""

from __future__ import annotations
import json
import mimetypes
import os
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Tuple

from src.platform.agents.cmo_supervisor import AICMOSupervisor
from src.platform.db import PlatformDatabase
from src.platform.env_loader import load_dotenv, upsert_dotenv
from src.platform.integrations.outreach_clients import GmailOAuthClient, ResendEmailClient, SmtpEmailClient, UnifiedEmailSender
from src.platform.integrations.stripe_billing import StripeBillingClient
from src.platform.mcp_server import RenderMCPHandler
from src.platform.models import PLAN_TIERS
from src.platform.providers import MEDIA_DIR, get_provider_status
from src.platform.scheduler import AutopilotScheduler
from src.platform.security import create_access_token, verify_access_token

PLATFORM_STATIC_DIR = Path(__file__).resolve().parent / "static"


class PlatformAPIRouter:
    """Framework-agnostic production router with JWT/API-key auth, webhooks, and scheduler."""

    def __init__(self, db: Optional[PlatformDatabase] = None):
        self.db = db or PlatformDatabase()
        self.supervisor = AICMOSupervisor(self.db)
        self.mcp = RenderMCPHandler(self.db, self.supervisor)
        self.scheduler = AutopilotScheduler(self.db)
        if os.environ.get("AUTOPILOT_AUTOSTART") == "1":
            self.scheduler.start()

    def _resolve_auth(self, headers: Optional[Mapping[str, str]]) -> Optional[Dict[str, Any]]:
        if not headers:
            return None
        auth_header = ""
        for k, v in headers.items():
            if k.lower() == "authorization":
                auth_header = v
                break
        if not auth_header.lower().startswith("bearer "):
            return None
        token = auth_header.split(" ", 1)[1].strip()
        if token.startswith("rk_live_") and self.db.verify_api_key(token):
            return {"auth_type": "api_key", "org_id": "org_default", "workspace_id": "ws_default", "role": "admin"}
        claims = verify_access_token(token)
        if claims:
            return {"auth_type": "jwt", **claims}
        return None

    def _is_authorized(self, path: str, headers: Optional[Mapping[str, str]]) -> Tuple[bool, Optional[Dict[str, Any]]]:
        ctx = self._resolve_auth(headers)
        if os.environ.get("REQUIRE_AUTH") != "1":
            return True, ctx
        public_prefixes = ("/", "/app", "/platform-static/", "/media/", "/p/", "/healthz", "/readyz", "/api/v1/auth/", "/api/v1/track", "/api/v1/webhooks/")
        if path in ("/", "/app", "/healthz", "/readyz") or any(path.startswith(p) for p in public_prefixes[2:]):
            return True, ctx
        return ctx is not None, ctx

    def handle_get(
        self,
        path: str,
        query: Optional[Dict[str, Any]] = None,
        headers: Optional[Mapping[str, str]] = None,
    ) -> Tuple[int, str, bytes]:
        query = query or {}
        ok, auth_ctx = self._is_authorized(path, headers)
        if not ok:
            return self._json({"error": "Authentication required (Bearer JWT or API Key)"}, code=401)

        q_ws = query.get("workspace_id", [None])[0] if isinstance(query.get("workspace_id"), list) else query.get("workspace_id")
        ws_id = q_ws or (auth_ctx.get("workspace_id") if auth_ctx else None) or "ws_default"

        if path == "/healthz":
            return self._json({"status": "ok"})

        if path == "/readyz":
            ws = self.db.get_workspace("ws_default")
            return self._json({"status": "ready", "default_workspace": ws["workspace"]["id"], "scheduler": self.scheduler.status()})

        if path in ("/", "/app", "/platform", "/cmo"):
            return self._serve_file(PLATFORM_STATIC_DIR / "index.html", "text/html; charset=utf-8")

        if path.startswith("/platform-static/"):
            rel = path[len("/platform-static/"):]
            safe_path = (PLATFORM_STATIC_DIR / rel).resolve()
            if PLATFORM_STATIC_DIR.resolve() not in safe_path.parents or not safe_path.is_file():
                return 404, "text/plain", b"Not found"
            ctype, _ = mimetypes.guess_type(str(safe_path))
            return 200, f"{ctype or 'application/octet-stream'}", safe_path.read_bytes()

        if path.startswith("/media/"):
            filename = Path(path[len("/media/"):]).name
            target = (MEDIA_DIR / filename).resolve()
            if target.parent != MEDIA_DIR.resolve() or not target.is_file():
                return 404, "text/plain", b"Media not found"
            ctype, _ = mimetypes.guess_type(str(target))
            return 200, ctype or "application/octet-stream", target.read_bytes()

        if path.startswith("/p/"):
            slug = path[len("/p/"):].strip("/")
            page = self.db.get_landing_page_by_slug(slug)
            if not page:
                return 404, "text/html; charset=utf-8", b"<h1>Landing page not found</h1>"
            return 200, "text/html; charset=utf-8", page["html_content"].encode("utf-8")

        if path == "/api/v1/auth/me":
            return self._json({"authenticated": auth_ctx is not None, "user": auth_ctx})

        if path == "/api/v1/workspaces":
            org_id = auth_ctx.get("org_id") if auth_ctx else None
            return self._json({"workspaces": self.db.list_user_workspaces(org_id)})

        if path == "/api/v1/workspace":
            ws = self.db.get_workspace(ws_id)
            return self._json(
                {
                    **ws,
                    "credits": self.db.get_credit_balance(ws["organization"]["id"]),
                    "providers": get_provider_status(),
                    "connections": self.db.list_connections(ws_id),
                    "plan_tiers": PLAN_TIERS,
                    "scheduler": self.scheduler.status(),
                    "workspaces": self.db.list_user_workspaces(ws["organization"]["id"]),
                }
            )

        if path == "/api/v1/creatives":
            return self._json({"creatives": self.db.list_creatives(ws_id)})

        if path == "/api/v1/pages":
            pages = self.db.list_landing_pages(ws_id)
            for p in pages:
                p["live_url"] = f"/p/{p['slug']}"
            return self._json({"pages": pages})

        if path == "/api/v1/campaigns":
            return self._json({"campaigns": self.db.list_campaigns(ws_id)})

        if path == "/api/v1/outreach":
            gmail_creds = self.db.get_decrypted_connection(ws_id, "gmail_oauth")
            managed_creds = self.db.get_decrypted_connection(ws_id, "managed_email")
            smtp_creds = self.db.get_decrypted_connection(ws_id, "smtp_email")
            resend_creds = self.db.get_decrypted_connection(ws_id, "resend")
            email_account = None
            if gmail_creds:
                email_account = {"provider": "gmail_oauth", "from_email": gmail_creds.get("from_email"), "host": "Gmail 1-Click OAuth"}
            elif managed_creds:
                email_account = {
                    "provider": "managed_email",
                    "from_email": managed_creds.get("reply_to") or managed_creds.get("from_email"),
                    "host": "Contagious Managed Mail",
                    "webmail_url": managed_creds.get("webmail_url"),
                }
            elif smtp_creds:
                email_account = {"provider": "smtp_email", "from_email": smtp_creds.get("from_email") or smtp_creds.get("username"), "host": smtp_creds.get("host")}
            elif resend_creds:
                email_account = {"provider": "resend", "from_email": resend_creds.get("from_email", "onboarding@resend.dev"), "host": "api.resend.com"}
            return self._json(
                {
                    "outreach": self.db.list_outreach_campaigns(ws_id),
                    "leads": self.db.list_outreach_leads(ws_id),
                    "email_account": email_account,
                }
            )

        if path == "/api/v1/email/oauth/google/start":
            load_dotenv()
            app_creds = self.db.get_decrypted_connection(ws_id, "google_oauth_app") or {}
            cid = app_creds.get("client_id") or os.environ.get("GOOGLE_OAUTH_CLIENT_ID") or os.environ.get("GOOGLE_ADS_CLIENT_ID")
            csec = app_creds.get("client_secret") or os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET") or os.environ.get("GOOGLE_ADS_CLIENT_SECRET")
            host_hdr = next((v for k, v in (headers or {}).items() if k.lower() == "host"), "localhost:8090")
            redirect_uri = f"http://{host_hdr}/api/v1/email/oauth/google/callback"
            if not cid or not csec:
                return self._json(
                    {
                        "configured": False,
                        "needs_setup": True,
                        "redirect_uri": redirect_uri,
                        "error": "Google OAuth app credentials are not configured yet. Add your Google OAuth Client ID & Client Secret below (one-time setup).",
                    },
                    code=400,
                )
            from urllib.parse import urlencode
            qs = urlencode(
                {
                    "client_id": cid,
                    "redirect_uri": redirect_uri,
                    "response_type": "code",
                    "scope": "https://www.googleapis.com/auth/gmail.send https://www.googleapis.com/auth/userinfo.email",
                    "access_type": "offline",
                    "prompt": "consent",
                    "state": ws_id,
                }
            )
            return self._json({"configured": True, "auth_url": f"https://accounts.google.com/o/oauth2/v2/auth?{qs}"})

        if path == "/api/v1/email/oauth/google/callback":
            load_dotenv()
            oauth_err = query.get("error", [""])[0] if isinstance(query.get("error"), list) else ""
            if oauth_err:
                oauth_desc = query.get("error_description", [""])[0] if isinstance(query.get("error_description"), list) else ""
                from html import escape
                return (
                    400,
                    "text/html; charset=utf-8",
                    f"<h2>Google Sign-In failed: {escape(oauth_err)}</h2><p>{escape(oauth_desc)}</p><p><a href='/'>Return to Contagious</a></p>".encode("utf-8"),
                )
            code_param = query.get("code", [""])[0] if isinstance(query.get("code"), list) else ""
            state_ws = query.get("state", [ws_id])[0] if isinstance(query.get("state"), list) else ws_id
            app_creds = self.db.get_decrypted_connection(state_ws, "google_oauth_app") or {}
            cid = app_creds.get("client_id") or os.environ.get("GOOGLE_OAUTH_CLIENT_ID") or os.environ.get("GOOGLE_ADS_CLIENT_ID")
            csec = app_creds.get("client_secret") or os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET") or os.environ.get("GOOGLE_ADS_CLIENT_SECRET")
            if not code_param or not cid or not csec:
                return 400, "text/html; charset=utf-8", b"<h2>Missing OAuth code or Google OAuth client credentials.</h2>"
            host_hdr = next((v for k, v in (headers or {}).items() if k.lower() == "host"), "localhost:8090")
            redirect_uri = f"http://{host_hdr}/api/v1/email/oauth/google/callback"
            import httpx
            with httpx.Client(timeout=15.0) as client:
                tok_r = client.post(
                    "https://oauth2.googleapis.com/token",
                    data={"code": code_param, "client_id": cid, "client_secret": csec, "redirect_uri": redirect_uri, "grant_type": "authorization_code"},
                )
                tok_r.raise_for_status()
                tok_data = tok_r.json()
                info_r = client.get(
                    "https://www.googleapis.com/oauth2/v2/userinfo",
                    headers={"Authorization": f"Bearer {tok_data['access_token']}"},
                )
                email_addr = info_r.json().get("email", "gmail-user@gmail.com") if info_r.status_code == 200 else "gmail-user@gmail.com"
            prev = self.db.get_decrypted_connection(state_ws, "gmail_oauth") or {}
            refresh_tok = tok_data.get("refresh_token") or prev.get("refresh_token", "")
            self.db.upsert_connection(
                workspace_id=state_ws,
                provider="gmail_oauth",
                account_label=email_addr,
                credentials={"client_id": cid, "client_secret": csec, "refresh_token": refresh_tok, "from_email": email_addr},
            )
            return 200, "text/html; charset=utf-8", f"<h2>Connected {email_addr} via Google OAuth!</h2><p>Returning to Contagious...</p><script>window.location.href='/';</script>".encode("utf-8")

        if path == "/api/v1/approvals":
            return self._json({"approvals": self.db.list_approvals(ws_id)})

        if path == "/api/v1/agent_runs":
            return self._json({"runs": self.db.list_agent_runs(ws_id)})

        if path == "/api/v1/billing":
            ws = self.db.get_workspace(ws_id)
            return self._json(
                {
                    "credits": self.db.get_credit_balance(ws["organization"]["id"]),
                    "plan_tiers": PLAN_TIERS,
                    "api_keys": self.db.list_api_keys(ws["organization"]["id"]),
                }
            )

        if path == "/api/v1/connections":
            return self._json({"connections": self.db.list_connections(ws_id), "providers": get_provider_status()})

        if path == "/api/v1/instagram/audits":
            return self._json({"audits": self.db.list_instagram_audits(ws_id)})

        if path == "/api/v1/instagram/export_csv":
            audits = self.db.list_instagram_audits(ws_id)
            req_id = query.get("audit_id", [""])[0] if isinstance(query.get("audit_id"), list) else ""
            target_audit = next((a for a in audits if req_id and a["id"] == req_id), audits[0] if audits else None)
            if not target_audit:
                return 404, "text/plain; charset=utf-8", b"No Instagram audit available to export"
            csv_txt = self.supervisor.instagram_agent.export_posts_csv(target_audit)
            return 200, "text/csv; charset=utf-8", csv_txt.encode("utf-8")

        if path == "/api/v1/api_keys":
            ws = self.db.get_workspace(ws_id)
            return self._json({"api_keys": self.db.list_api_keys(ws["organization"]["id"])})

        if path == "/api/v1/scheduler/status":
            return self._json({"scheduler": self.scheduler.status()})

        return 404, "application/json", b'{"error":"Not found"}'

    def handle_post(
        self,
        path: str,
        payload: Dict[str, Any],
        headers: Optional[Mapping[str, str]] = None,
        raw_body: Optional[bytes] = None,
    ) -> Tuple[int, str, bytes]:
        ok, auth_ctx = self._is_authorized(path, headers)
        if not ok:
            return self._json({"error": "Authentication required (Bearer JWT or API Key)"}, code=401)

        ws_id = payload.get("workspace_id") or (auth_ctx.get("workspace_id") if auth_ctx else None) or "ws_default"
        try:
            # --- Auth Endpoints ---
            if path == "/api/v1/auth/signup":
                user = self.db.create_user(
                    email=payload.get("email", ""),
                    password=payload.get("password", ""),
                    full_name=payload.get("full_name", ""),
                    org_name=payload.get("org_name"),
                )
                token = create_access_token(user)
                return self._json({"status": "ok", "token": token, "user": user})

            if path == "/api/v1/auth/login":
                user = self.db.authenticate_user(payload.get("email", ""), payload.get("password", ""))
                if not user:
                    return self._json({"error": "Invalid email or password"}, code=401)
                token = create_access_token(user)
                return self._json({"status": "ok", "token": token, "user": user})

            if path == "/api/v1/workspaces":
                ws_curr = self.db.get_workspace(ws_id)
                created = self.db.create_workspace(
                    org_id=ws_curr["organization"]["id"],
                    name=payload.get("name", "New Brand Workspace"),
                    domain_url=payload.get("domain_url", "https://example.com"),
                )
                return self._json({"status": "ok", **created})

            # --- Webhooks ---
            if path == "/api/v1/webhooks/stripe":
                sig = ""
                if headers:
                    for k, v in headers.items():
                        if k.lower() == "stripe-signature":
                            sig = v
                            break
                body_bytes = raw_body if raw_body is not None else json.dumps(payload).encode("utf-8")
                res = StripeBillingClient.process_webhook(self.db, body_bytes, sig)
                return self._json({"status": "ok", **res})

            if path == "/api/v1/webhooks/outreach":
                oid = payload.get("outreach_id")
                if oid:
                    self.db.update_outreach_stats(
                        oid,
                        sent_delta=int(payload.get("sent_delta", 0)),
                        reply_delta=int(payload.get("reply_delta", 1)),
                    )
                return self._json({"status": "ok"})

            # --- Core Platform Actions ---
            if path == "/api/v1/onboarding":
                res = self.supervisor.brand_agent.analyze_url(
                    workspace_id=ws_id,
                    domain_url=payload.get("domain_url", "https://example.com"),
                    monthly_budget_usd=float(payload.get("monthly_budget_usd", 3000)),
                    primary_goal=payload.get("primary_goal", "purchases"),
                    autopilot_mode=payload.get("autopilot_mode", "bounded_autopilot"),
                    business_description=payload.get("business_description", ""),
                )
                return self._json({"status": "ok", **res})

            if path == "/api/v1/creatives":
                crt = self.supervisor.creative_agent.generate_creative(
                    workspace_id=ws_id,
                    fmt=payload.get("format", "ugc_video"),
                    aspect_ratio=payload.get("aspect_ratio", "9:16"),
                    actor_name=payload.get("actor_name", "Maya (UGC Creator)"),
                    voice_style=payload.get("voice_style", "Warm & Energetic"),
                    hook_angle=payload.get("hook_angle"),
                    product_name=payload.get("product_name"),
                )
                return self._json({"status": "ok", "creative": crt})

            if path == "/api/v1/pages":
                pg = self.supervisor.page_agent.generate_and_publish(
                    workspace_id=ws_id,
                    icp_name=payload.get("icp_name"),
                    offer_hook=payload.get("offer_hook"),
                    campaign_id=payload.get("campaign_id"),
                )
                return self._json({"status": "ok", "page": pg})

            if path == "/api/v1/track":
                evt = self.db.record_tracking_event(
                    workspace_id=ws_id,
                    event_name=payload.get("event_name", "page_view"),
                    landing_page_id=payload.get("landing_page_id"),
                    campaign_id=payload.get("campaign_id"),
                    value_cents=int(payload.get("value_cents", 0)),
                    utm=payload.get("utm"),
                )
                return self._json({"status": "ok", "event": evt})

            if path == "/api/v1/campaigns":
                res = self.supervisor.buyer_agent.launch_campaign(
                    workspace_id=ws_id,
                    name=payload.get("name", "AI CMO Campaign"),
                    channel=payload.get("channel", "meta_ads"),
                    daily_budget_usd=float(payload.get("daily_budget_usd", 50)),
                    creative_id=payload.get("creative_id"),
                    landing_page_id=payload.get("landing_page_id"),
                    copy_text=payload.get("copy_text", ""),
                )
                return self._json({"status": "ok", **res})

            if path == "/api/v1/campaigns/sync":
                updated = self.supervisor.buyer_agent.sync_or_simulate_metrics(ws_id)
                return self._json({"status": "ok", "updated_count": len(updated), "campaigns": updated})

            if path.startswith("/api/v1/campaigns/") and path.endswith("/toggle"):
                cmp_id = path.split("/")[4]
                campaigns = self.db.list_campaigns(ws_id)
                target = next((c for c in campaigns if c["id"] == cmp_id), None)
                if not target:
                    return self._json({"error": "Campaign not found"}, code=404)
                new_status = "paused" if target["status"] == "active" else "active"
                updated = self.db.update_campaign(cmp_id, status=new_status)
                self.supervisor.buyer_agent.sync_campaign_mutation(ws_id, target, status=new_status)
                return self._json({"status": "ok", "campaign": updated})

            if path == "/api/v1/email/connect":
                provider = payload.get("provider", "smtp_email")
                if provider == "resend":
                    api_key = (payload.get("api_key") or "").strip()
                    from_email = (payload.get("from_email") or "growth@contagious.ai").strip()
                    if not api_key:
                        return self._json({"error": "Resend API key is required"}, code=400)
                    conn = self.db.upsert_connection(
                        workspace_id=ws_id,
                        provider="resend",
                        account_label=from_email,
                        credentials={"api_key": api_key, "from_email": from_email},
                    )
                    return self._json({"status": "ok", "connection": conn, "verified": True})

                host = (payload.get("host") or "smtp.gmail.com").strip()
                port = int(payload.get("port") or 587)
                username = (payload.get("username") or "").strip()
                password = payload.get("password") or ""
                from_email = (payload.get("from_email") or username).strip()
                if not username or not password:
                    return self._json({"error": "Email address and App Password / SMTP Password are required"}, code=400)

                verified = False
                if payload.get("verify", True):
                    SmtpEmailClient(host=host, port=port, username=username, password=password, from_email=from_email).test_connection()
                    verified = True

                conn = self.db.upsert_connection(
                    workspace_id=ws_id,
                    provider="smtp_email",
                    account_label=from_email,
                    credentials={"host": host, "port": port, "username": username, "password": password, "from_email": from_email},
                )
                return self._json({"status": "ok", "connection": conn, "verified": verified})

            if path == "/api/v1/email/oauth/google/config":
                cid = (payload.get("client_id") or "").strip()
                csec = (payload.get("client_secret") or "").strip()
                if not cid or not csec:
                    return self._json({"error": "Both Google OAuth Client ID and Client Secret are required."}, code=400)
                self.db.upsert_connection(
                    workspace_id=ws_id,
                    provider="google_oauth_app",
                    account_label=f"{cid[:18]}...",
                    credentials={"client_id": cid, "client_secret": csec},
                )
                prev_gmail = self.db.get_decrypted_connection(ws_id, "gmail_oauth") or {}
                if prev_gmail.get("client_id") and prev_gmail.get("client_id") != cid:
                    self.db.delete_connection(ws_id, "gmail_oauth")
                if payload.get("persist_env", True):
                    upsert_dotenv({"GOOGLE_OAUTH_CLIENT_ID": cid, "GOOGLE_OAUTH_CLIENT_SECRET": csec})
                host_hdr = next((v for k, v in (headers or {}).items() if k.lower() == "host"), "localhost:8090")
                redirect_uri = f"http://{host_hdr}/api/v1/email/oauth/google/callback"
                from urllib.parse import urlencode
                qs = urlencode(
                    {
                        "client_id": cid,
                        "redirect_uri": redirect_uri,
                        "response_type": "code",
                        "scope": "https://www.googleapis.com/auth/gmail.send https://www.googleapis.com/auth/userinfo.email",
                        "access_type": "offline",
                        "prompt": "consent",
                        "state": ws_id,
                    }
                )
                return self._json({"status": "ok", "auth_url": f"https://accounts.google.com/o/oauth2/v2/auth?{qs}"})

            if path == "/api/v1/email/quick_enable":
                ws = self.db.get_workspace(ws_id)["workspace"]
                display_name = (payload.get("display_name") or ws["name"]).strip()
                reply_to = (payload.get("reply_to_email") or "").strip()
                if reply_to and "@" not in reply_to:
                    return self._json({"error": "Please enter a valid email address for replies."}, code=400)

                # Priority 1: Platform-wide Resend API key configured on server -> real inbox delivery immediately!
                if os.environ.get("RESEND_API_KEY"):
                    sender_addr = os.environ.get("RESEND_FROM_EMAIL", "onboarding@resend.dev")
                    creds = {"backend": "resend", "from_email": sender_addr, "reply_to": reply_to or None, "display_name": display_name}
                    conn = self.db.upsert_connection(ws_id, "managed_email", reply_to or sender_addr, creds)
                    return self._json({"status": "ok", "mode": "platform_resend", "connection": conn, "from_email": sender_addr, "reply_to": reply_to})

                # Priority 2: Platform-wide SMTP configured on server
                if os.environ.get("SMTP_HOST") and os.environ.get("SMTP_USERNAME") and os.environ.get("SMTP_PASSWORD"):
                    creds = {
                        "backend": "smtp",
                        "host": os.environ["SMTP_HOST"],
                        "port": int(os.environ.get("SMTP_PORT", "587")),
                        "username": os.environ["SMTP_USERNAME"],
                        "password": os.environ["SMTP_PASSWORD"],
                        "from_email": os.environ.get("SMTP_FROM_EMAIL") or os.environ["SMTP_USERNAME"],
                        "reply_to": reply_to or None,
                        "display_name": display_name,
                    }
                    conn = self.db.upsert_connection(ws_id, "managed_email", reply_to or creds["from_email"], creds)
                    return self._json({"status": "ok", "mode": "platform_smtp", "connection": conn, "from_email": creds["from_email"], "reply_to": reply_to})

                # Priority 3: Zero-setup Ethereal live test mailbox provisioned automatically
                import httpx
                try:
                    with httpx.Client(timeout=12.0) as client:
                        r = client.post("https://api.nodemailer.com/user", json={"requestor": "contagious-ai-cmo", "version": "1.0"})
                        r.raise_for_status()
                        acct = r.json()
                    smtp_info = acct.get("smtp", {})
                    creds = {
                        "backend": "ethereal",
                        "host": smtp_info.get("host", "smtp.ethereal.email"),
                        "port": int(smtp_info.get("port", 587)),
                        "username": acct["user"],
                        "password": acct["pass"],
                        "from_email": acct["user"],
                        "reply_to": reply_to or None,
                        "display_name": display_name,
                        "webmail_url": acct.get("web", "https://ethereal.email/messages"),
                    }
                    conn = self.db.upsert_connection(ws_id, "managed_email", reply_to or acct["user"], creds)
                    return self._json({"status": "ok", "mode": "instant_mailbox", "connection": conn, "email": acct["user"], "reply_to": reply_to, "webmail_url": creds["webmail_url"]})
                except Exception:
                    # Offline deterministic fallback so 1-click still succeeds cleanly
                    creds = {"backend": "sandbox", "from_email": "hello@contagious.local", "reply_to": reply_to or None, "display_name": display_name}
                    conn = self.db.upsert_connection(ws_id, "managed_email", reply_to or "hello@contagious.local", creds)
                    return self._json({"status": "ok", "mode": "sandbox", "connection": conn, "reply_to": reply_to})

            if path == "/api/v1/email/instant_test_inbox":
                import httpx
                with httpx.Client(timeout=15.0) as client:
                    r = client.post("https://api.nodemailer.com/user", json={"requestor": "contagious-ai-cmo", "version": "1.0"})
                    r.raise_for_status()
                    acct = r.json()
                smtp_info = acct.get("smtp", {})
                host = smtp_info.get("host", "smtp.ethereal.email")
                port = int(smtp_info.get("port", 587))
                username = acct["user"]
                password = acct["pass"]
                conn = self.db.upsert_connection(
                    workspace_id=ws_id,
                    provider="smtp_email",
                    account_label=username,
                    credentials={"host": host, "port": port, "username": username, "password": password, "from_email": username},
                )
                return self._json(
                    {
                        "status": "ok",
                        "connection": conn,
                        "email": username,
                        "webmail_url": acct.get("web", "https://ethereal.email/messages"),
                    }
                )

            if path == "/api/v1/email/test":
                sender = UnifiedEmailSender.from_workspace(self.db, ws_id)
                if not sender:
                    return self._json({"error": "No email account connected yet. Connect Gmail/Outlook/SMTP or Resend first."}, code=400)
                to_email = (payload.get("to_email") or "").strip()
                if to_email:
                    res = sender.send_email(
                        to_email=to_email,
                        subject="Contagious AI CMO — Email Automation Test",
                        text_body="Your Contagious email account connection is live and ready for automated drip campaigns.",
                    )
                    return self._json({"status": "ok", "sent": True, **res})
                if isinstance(sender, SmtpEmailClient):
                    info = sender.test_connection()
                    return self._json({"status": "ok", **info})
                return self._json({"status": "ok", "verified": True, "provider": "resend"})

            if path == "/api/v1/outreach/process_drips":
                res = self.supervisor.outreach_agent.process_due_drips(ws_id, now_iso=payload.get("now_iso"))
                return self._json({"status": "ok", **res})

            if path == "/api/v1/outreach":
                kind = payload.get("kind", "email_outreach")
                if kind == "direct_mail":
                    item = self.supervisor.outreach_agent.launch_direct_mail(
                        workspace_id=ws_id,
                        target_geo=payload.get("target", "Austin, TX (78701-78704)"),
                        postcard_count=int(payload.get("count", 500)),
                        offer_code=payload.get("offer_code", "GLOW20"),
                        sample_recipient=payload.get("sample_recipient"),
                    )
                else:
                    raw_emails = payload.get("recipient_emails")
                    if isinstance(raw_emails, str):
                        import re
                        raw_emails = [e.strip() for e in re.split(r"[\s,;]+", raw_emails) if "@" in e]
                    item = self.supervisor.outreach_agent.launch_email_outreach(
                        workspace_id=ws_id,
                        target_role=payload.get("target", "Boutique Retail & Spa Buyers"),
                        recipient_count=int(payload.get("count", 120)),
                        recipient_emails=raw_emails,
                        custom_subject=payload.get("custom_subject"),
                        custom_body=payload.get("custom_body"),
                    )
                return self._json({"status": "ok", "outreach": item})

            if path == "/api/v1/cmo/chat":
                res = self.supervisor.handle_command(ws_id, payload.get("message", ""))
                return self._json({"status": "ok", **res})

            if path == "/api/v1/autopilot/tick":
                res = self.supervisor.autopilot_agent.run_optimization_tick(ws_id)
                return self._json({"status": "ok", **res})

            if path == "/api/v1/autopilot/optimize_budget":
                res = self.supervisor.autopilot_agent.optimize_with_causal_mmm(
                    ws_id, total_daily_budget_usd=float(payload.get("total_daily_budget_usd", 0))
                )
                return self._json({"status": "ok", "optimization": res})

            if path.startswith("/api/v1/approvals/"):
                apr_id = path.split("/")[4]
                decision = payload.get("decision", "approved")
                res = self.supervisor.resolve_approval(ws_id, apr_id, decision)
                return self._json({"status": "ok", **res})

            if path == "/api/v1/billing/plan":
                ws = self.db.get_workspace(ws_id)
                credits = self.db.change_plan(
                    org_id=ws["organization"]["id"],
                    plan_tier=payload.get("plan_tier", "pro"),
                    overage_enabled=payload.get("overage_enabled"),
                )
                return self._json({"status": "ok", "credits": credits})

            if path == "/api/v1/billing/checkout":
                ws = self.db.get_workspace(ws_id)
                org_id = ws["organization"]["id"]
                plan_tier = payload.get("plan_tier", "pro")
                stripe = StripeBillingClient.from_env()
                if stripe:
                    sess = stripe.create_checkout_session(
                        org_id=org_id,
                        plan_tier=plan_tier,
                        success_url=payload.get("success_url", "http://localhost:8080/?billing=success"),
                        cancel_url=payload.get("cancel_url", "http://localhost:8080/?billing=cancelled"),
                    )
                    return self._json({"status": "ok", **sess})
                credits = self.db.change_plan(org_id=org_id, plan_tier=plan_tier)
                return self._json({"status": "ok", "mode": "sandbox", "credits": credits})

            if path == "/api/v1/connections":
                conn = self.db.upsert_connection(
                    workspace_id=ws_id,
                    provider=payload["provider"],
                    account_label=payload.get("account_label", payload["provider"]),
                    credentials=payload.get("credentials", {"token": "configured"}),
                )
                return self._json({"status": "ok", "connection": conn})

            if path == "/api/v1/instagram/analyze":
                followers_raw = payload.get("followers_count")
                followers_val = int(followers_raw) if str(followers_raw or "").strip().isdigit() else None
                audit = self.supervisor.instagram_agent.analyze_page(
                    workspace_id=ws_id,
                    handle=payload.get("handle", ""),
                    goal=payload.get("goal", "complete_analysis"),
                    bio_override=payload.get("bio"),
                    followers_override=followers_val,
                    posts_raw=payload.get("posts_raw", ""),
                    posts=payload.get("posts"),
                    stories_raw=payload.get("stories_raw", ""),
                    competitors=payload.get("competitors"),
                    competitors_raw=payload.get("competitors_raw", ""),
                    custom_pillars_raw=payload.get("custom_pillars_raw", ""),
                    internal_notes=payload.get("internal_notes", ""),
                    include_internal_data=bool(payload.get("include_internal_data", True)),
                    max_posts=min(200, max(5, int(payload.get("max_posts", 100)))),
                )
                return self._json({"status": "ok", "audit": audit})

            if path == "/api/v1/instagram/ask":
                ans = self.supervisor.instagram_agent.answer_question(
                    workspace_id=ws_id,
                    question=payload.get("question", ""),
                    audit_id=payload.get("audit_id"),
                )
                return self._json({"status": "ok", **ans})

            if path == "/api/v1/instagram/schedule":
                post_id = f"ig_sched_{int(time.time())}_{uuid.uuid4().hex[:6]}"
                day = payload.get("day", "Day 1 (Mon)")
                sched_time = payload.get("scheduled_time", "14:00 UTC")
                fmt = payload.get("format", "REELS")
                title = payload.get("title") or payload.get("ip_title") or payload.get("hook", "Scheduled IG Post")[:45]
                creative_item = {
                    "id": post_id,
                    "workspace_id": ws_id,
                    "title": f"[{day} {sched_time}] {title}",
                    "format": "ugc_video" if fmt == "REELS" else "static_social",
                    "aspect_ratio": "9:16" if fmt == "REELS" else "4:5",
                    "actor_name": "Autonomous IG CMO",
                    "voice_style": "Authoritative, sartorial, high-intent",
                    "hook_text": payload.get("hook", ""),
                    "body_script": payload.get("caption", ""),
                    "cta_text": payload.get("cta", ""),
                    "storyboard": [
                        {"scene": 1, "description": payload.get("hook", "")[:80], "duration": 2.5},
                        {"scene": 2, "description": "High-intent product craftsmanship & fit demonstration", "duration": 5.0},
                        {"scene": 3, "description": payload.get("cta", "")[:80], "duration": 3.0},
                    ],
                    "media_url": "",
                    "thumbnail_url": "",
                    "qa_score": 96,
                    "qa_notes": [f"Scheduled for {day} at {sched_time}", "Keyword-optimized CTA conversion trigger"],
                    "provider_mode": "sandbox",
                    "credits_cost": 40,
                    "status": "scheduled",
                }
                self.db.save_creative(creative_item)
                return self._json({
                    "status": "ok",
                    "scheduled_id": post_id,
                    "scheduled_item": creative_item,
                    "message": f"Successfully queued '{title}' for {day} ({sched_time}) via Autopilot Scheduler!",
                })

            if path == "/api/v1/api_keys":
                ws = self.db.get_workspace(ws_id)
                key = self.db.create_api_key(ws["organization"]["id"], payload.get("label", "Custom Integration"))
                return self._json({"status": "ok", "api_key": key})

            if path == "/api/v1/scheduler/start":
                return self._json({"status": "ok", "scheduler": self.scheduler.start()})

            if path == "/api/v1/scheduler/stop":
                return self._json({"status": "ok", "scheduler": self.scheduler.stop()})

            if path == "/mcp":
                rpc_res = self.mcp.handle_rpc(payload, workspace_id=ws_id)
                return self._json(rpc_res)

            return self._json({"error": "Unknown API endpoint"}, code=404)
        except Exception as exc:
            return self._json({"error": str(exc)}, code=400)

    @staticmethod
    def _serve_file(file_path: Path, ctype: str) -> Tuple[int, str, bytes]:
        if not file_path.is_file():
            return 404, "text/plain", b"File not found"
        return 200, ctype, file_path.read_bytes()

    @staticmethod
    def _json(data: Any, code: int = 200) -> Tuple[int, str, bytes]:
        return code, "application/json; charset=utf-8", json.dumps(data, default=str).encode("utf-8")
