"""
src/platform/integrations/outreach_clients.py - Live Apollo, Resend, SMTP Email Account & Lob REST Clients
"""

from __future__ import annotations
import base64
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
import html as html_lib
import os
import smtplib
import ssl
from typing import Any, Dict, List, Optional
import httpx

from src.platform.db import PlatformDatabase


def _plain_to_clean_html(text_body: str) -> str:
    """Render normalized plain-text paragraphs into crisp, non-spammy conversational HTML."""
    blocks = [b.strip() for b in (text_body or "").replace("\r\n", "\n").split("\n\n") if b.strip()]
    if not blocks:
        blocks = [text_body or ""]
    paras = []
    for blk in blocks:
        escaped = html_lib.escape(blk).replace("\n", "<br>")
        paras.append(f'<p style="margin:0 0 14px 0;">{escaped}</p>')
    return (
        '<!DOCTYPE html><html><body style="margin:0;padding:0;font-family:-apple-system,BlinkMacSystemFont,'
        "'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:15px;line-height:1.6;color:#18181b;\">"
        f'<div style="max-width:600px;padding:8px 0;">{"".join(paras)}</div></body></html>'
    )


def _build_email_message(
    *,
    from_email: str,
    to_email: str,
    subject: str,
    text_body: str,
    display_name: Optional[str] = None,
    reply_to: Optional[str] = None,
    unsubscribe_url: Optional[str] = None,
    include_message_id: bool = True,
) -> EmailMessage:
    """Build an RFC-5322 compliant multipart/alternative email with plain text and clean HTML."""
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((display_name, from_email)) if display_name else from_email
    msg["To"] = to_email
    msg["Date"] = formatdate(localtime=True)
    if include_message_id:
        sender_domain = from_email.split("@")[1] if "@" in from_email else "localhost"
        msg["Message-ID"] = make_msgid(domain=sender_domain)
    if reply_to:
        msg["Reply-To"] = reply_to
    if unsubscribe_url and not (from_email.lower().endswith("@gmail.com") and "contagious.ai" in unsubscribe_url):
        msg["List-Unsubscribe"] = f"<{unsubscribe_url}>"
    msg.set_content(text_body)
    msg.add_alternative(_plain_to_clean_html(text_body), subtype="html")
    return msg


class ApolloLeadsClient:
    """Enriches B2B ICP leads via Apollo.io API."""

    BASE_URL = "https://api.apollo.io/v1/mixed_people/api_search"

    def __init__(self, api_key: str):
        self.api_key = api_key

    @classmethod
    def from_env(cls) -> Optional["ApolloLeadsClient"]:
        key = os.environ.get("APOLLO_API_KEY")
        return cls(key) if key else None

    def search_leads(self, target_role: str, limit: int = 10) -> List[Dict[str, Any]]:
        with httpx.Client(timeout=15.0) as client:
            r = client.post(
                self.BASE_URL,
                headers={"X-Api-Key": self.api_key, "Content-Type": "application/json"},
                json={"person_titles": [target_role], "per_page": min(25, max(1, limit))},
            )
            r.raise_for_status()
            people = r.json().get("people", [])
            leads: List[Dict[str, Any]] = []
            for p in people:
                email = p.get("email")
                if not email:
                    continue
                leads.append(
                    {
                        "name": p.get("name") or f"{p.get('first_name', '')} {p.get('last_name', '')}".strip() or "Decision Maker",
                        "email": email,
                        "company": (p.get("organization") or {}).get("name", "Partner Co"),
                        "role": p.get("title") or target_role,
                    }
                )
            return leads


class ResendEmailClient:
    """Sends CAN-SPAM compliant outbound emails via Resend API."""

    BASE_URL = "https://api.resend.com/emails"

    def __init__(self, api_key: str, from_email: str, reply_to: Optional[str] = None, display_name: Optional[str] = None):
        self.api_key = api_key
        self.from_email = from_email
        self.reply_to = reply_to
        self.display_name = display_name

    @classmethod
    def from_workspace(cls, db: PlatformDatabase, workspace_id: str) -> Optional["ResendEmailClient"]:
        creds = db.get_decrypted_connection(workspace_id, "resend") or {}
        key = creds.get("api_key") or os.environ.get("RESEND_API_KEY")
        from_email = creds.get("from_email") or os.environ.get("RESEND_FROM_EMAIL", "onboarding@resend.dev")
        return cls(key, from_email, reply_to=creds.get("reply_to"), display_name=creds.get("display_name")) if key else None

    def send_email(self, to_email: str, subject: str, text_body: str, unsubscribe_url: str = "https://contagious.ai/unsubscribe") -> Dict[str, Any]:
        sender_hdr = f"{self.display_name} <{self.from_email}>" if self.display_name else self.from_email
        body: Dict[str, Any] = {
            "from": sender_hdr,
            "to": [to_email],
            "subject": subject,
            "text": text_body,
            "html": _plain_to_clean_html(text_body),
            "headers": {"List-Unsubscribe": f"<{unsubscribe_url}>"},
        }
        if self.reply_to:
            body["reply_to"] = self.reply_to
        with httpx.Client(timeout=15.0) as client:
            r = client.post(
                self.BASE_URL,
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json=body,
            )
            r.raise_for_status()
            return {"mode": "live_resend", "id": r.json().get("id")}


class SmtpEmailClient:
    """Sends CAN-SPAM compliant emails directly through a connected Gmail/Outlook/Custom SMTP account."""

    def __init__(self, host: str, port: int, username: str, password: str, from_email: Optional[str] = None, reply_to: Optional[str] = None, display_name: Optional[str] = None):
        self.host = host.strip()
        self.port = int(port)
        self.username = username.strip()
        raw_pw = password
        if "gmail" in self.host.lower() and len(raw_pw.replace(" ", "")) == 16:
            raw_pw = raw_pw.replace(" ", "")
        self.password = raw_pw
        self.from_email = (from_email or username).strip()
        self.reply_to = reply_to
        self.display_name = display_name

    @staticmethod
    def _ssl_context() -> ssl.SSLContext:
        try:
            import certifi
            return ssl.create_default_context(cafile=certifi.where())
        except Exception:
            return ssl.create_default_context()

    @classmethod
    def from_workspace(cls, db: PlatformDatabase, workspace_id: str) -> Optional["SmtpEmailClient"]:
        creds = db.get_decrypted_connection(workspace_id, "smtp_email") or {}
        host = creds.get("host") or os.environ.get("SMTP_HOST")
        port = creds.get("port") or os.environ.get("SMTP_PORT", "587")
        user = creds.get("username") or os.environ.get("SMTP_USERNAME")
        pw = creds.get("password") or os.environ.get("SMTP_PASSWORD")
        from_email = creds.get("from_email") or os.environ.get("SMTP_FROM_EMAIL") or user
        if host and user and pw:
            return cls(host=host, port=int(port), username=user, password=pw, from_email=from_email)
        return None

    def test_connection(self) -> Dict[str, Any]:
        ctx = self._ssl_context()
        stage = "connect"
        try:
            if self.port == 465:
                with smtplib.SMTP_SSL(self.host, self.port, context=ctx, timeout=12) as server:
                    stage = "login"
                    server.login(self.username, self.password)
                    stage = "noop"
                    server.noop()
            else:
                with smtplib.SMTP(self.host, self.port, timeout=12) as server:
                    server.ehlo()
                    server.starttls(context=ctx)
                    server.ehlo()
                    stage = "login"
                    server.login(self.username, self.password)
                    stage = "noop"
                    server.noop()
        except smtplib.SMTPAuthenticationError as exc:
            if "gmail" in self.host.lower():
                raise ValueError(
                    "Gmail rejected the login (535). Regular Gmail passwords do not work over SMTP—enable 2-Step Verification and use a 16-character Google App Password (myaccount.google.com/apppasswords)."
                ) from exc
            raise ValueError(f"SMTP authentication failed ({exc.smtp_code}): check email address, App Password, or SMTP AUTH setting.") from exc
        except smtplib.SMTPServerDisconnected as exc:
            if stage == "login":
                if "gmail" in self.host.lower():
                    raise ValueError(
                        "Gmail connected cleanly over TLS, then rejected your credentials during login (535 BadCredentials) and closed the socket. You MUST use a 16-character Google App Password (myaccount.google.com/apppasswords) with 2-Step Verification enabled—not your regular Gmail password."
                    ) from exc
                raise ValueError(
                    f"{self.host}:{self.port} connected, then closed during login—check your username/password or App Password."
                ) from exc
            raise ValueError(f"Connection closed by {self.host}:{self.port} during {stage}: {exc}") from exc
        except smtplib.SMTPException as exc:
            raise ValueError(f"SMTP error at {self.host}:{self.port}: {exc}") from exc
        except (TimeoutError, OSError) as exc:
            raise ValueError(f"Could not reach {self.host}:{self.port} ({exc}). Try port 465 for SSL or check your network/firewall.") from exc
        return {"verified": True, "host": self.host, "port": self.port, "username": self.username}

    def send_email(self, to_email: str, subject: str, text_body: str, unsubscribe_url: Optional[str] = "https://contagious.ai/unsubscribe") -> Dict[str, Any]:
        msg = _build_email_message(
            from_email=self.from_email,
            to_email=to_email,
            subject=subject,
            text_body=text_body,
            display_name=self.display_name,
            reply_to=self.reply_to,
            unsubscribe_url=unsubscribe_url,
            include_message_id=True,
        )

        ctx = self._ssl_context()
        if self.port == 465:
            with smtplib.SMTP_SSL(self.host, self.port, context=ctx, timeout=15) as server:
                server.login(self.username, self.password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(self.host, self.port, timeout=15) as server:
                server.ehlo()
                server.starttls(context=ctx)
                server.ehlo()
                server.login(self.username, self.password)
                server.send_message(msg)
        return {"mode": "live_smtp", "from": self.from_email, "to": to_email}


class GmailOAuthClient:
    """Sends emails via Gmail REST API v1 using a workspace's encrypted OAuth refresh token (no App Password needed)."""

    TOKEN_URL = "https://oauth2.googleapis.com/token"
    SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"

    def __init__(self, client_id: str, client_secret: str, refresh_token: str, from_email: str, reply_to: Optional[str] = None, display_name: Optional[str] = None):
        self.client_id = client_id
        self.client_secret = client_secret
        self.refresh_token = refresh_token
        self.from_email = from_email
        self.reply_to = reply_to
        self.display_name = display_name

    @classmethod
    def from_workspace(cls, db: PlatformDatabase, workspace_id: str) -> Optional["GmailOAuthClient"]:
        creds = db.get_decrypted_connection(workspace_id, "gmail_oauth") or {}
        app_creds = db.get_decrypted_connection(workspace_id, "google_oauth_app") or {}
        cid = creds.get("client_id") or app_creds.get("client_id") or os.environ.get("GOOGLE_OAUTH_CLIENT_ID") or os.environ.get("GOOGLE_ADS_CLIENT_ID")
        csec = creds.get("client_secret") or app_creds.get("client_secret") or os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET") or os.environ.get("GOOGLE_ADS_CLIENT_SECRET")
        rtok = creds.get("refresh_token")
        from_email = creds.get("from_email") or "me"
        if cid and csec and rtok:
            return cls(cid, csec, rtok, from_email)
        return None

    def _get_access_token(self, client: httpx.Client) -> str:
        r = client.post(
            self.TOKEN_URL,
            data={
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "refresh_token": self.refresh_token,
                "grant_type": "refresh_token",
            },
        )
        r.raise_for_status()
        return r.json()["access_token"]

    def send_email(self, to_email: str, subject: str, text_body: str, unsubscribe_url: Optional[str] = "https://contagious.ai/unsubscribe") -> Dict[str, Any]:
        msg = _build_email_message(
            from_email=self.from_email,
            to_email=to_email,
            subject=subject,
            text_body=text_body,
            display_name=self.display_name,
            reply_to=self.reply_to,
            unsubscribe_url=unsubscribe_url,
            include_message_id=False,
        )
        raw_b64 = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")

        with httpx.Client(timeout=15.0) as client:
            token = self._get_access_token(client)
            r = client.post(
                self.SEND_URL,
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json={"raw": raw_b64},
            )
            if r.status_code >= 400:
                try:
                    err_msg = r.json().get("error", {}).get("message") or r.text
                except Exception:
                    err_msg = r.text
                raise ValueError(f"Gmail API error ({r.status_code}): {err_msg}")
            return {"mode": "live_gmail_oauth", "id": r.json().get("id"), "from": self.from_email, "to": to_email}


class UnifiedEmailSender:
    """Resolves Gmail OAuth, Contagious Managed Email, connected SMTP account, or Resend."""

    @classmethod
    def from_workspace(cls, db: PlatformDatabase, workspace_id: str) -> Optional[Any]:
        gmail = GmailOAuthClient.from_workspace(db, workspace_id)
        if gmail:
            return gmail
        managed = db.get_decrypted_connection(workspace_id, "managed_email")
        if managed:
            if managed.get("backend") == "resend" and os.environ.get("RESEND_API_KEY"):
                return ResendEmailClient(
                    api_key=os.environ["RESEND_API_KEY"],
                    from_email=managed.get("from_email") or os.environ.get("RESEND_FROM_EMAIL", "onboarding@resend.dev"),
                    reply_to=managed.get("reply_to"),
                    display_name=managed.get("display_name"),
                )
            if managed.get("host") and managed.get("username") and managed.get("password"):
                return SmtpEmailClient(
                    host=managed["host"],
                    port=int(managed.get("port", 587)),
                    username=managed["username"],
                    password=managed["password"],
                    from_email=managed.get("from_email") or managed["username"],
                    reply_to=managed.get("reply_to"),
                    display_name=managed.get("display_name"),
                )
        smtp = SmtpEmailClient.from_workspace(db, workspace_id)
        if smtp:
            return smtp
        return ResendEmailClient.from_workspace(db, workspace_id)


class LobDirectMailClient:
    """Submits physical 6x9 postcards via Lob API v1."""

    BASE_URL = "https://api.lob.com/v1/postcards"

    def __init__(self, api_key: str):
        self.api_key = api_key

    @classmethod
    def from_workspace(cls, db: PlatformDatabase, workspace_id: str) -> Optional["LobDirectMailClient"]:
        creds = db.get_decrypted_connection(workspace_id, "lob") or {}
        key = creds.get("api_key") or os.environ.get("LOB_API_KEY")
        return cls(key) if key else None

    def create_postcard(
        self,
        description: str,
        to_address: Dict[str, str],
        from_address: Dict[str, str],
        front_html: str,
        back_html: str,
    ) -> Dict[str, Any]:
        auth_b64 = base64.b64encode(f"{self.api_key}:".encode("utf-8")).decode("ascii")
        with httpx.Client(timeout=20.0) as client:
            r = client.post(
                self.BASE_URL,
                headers={"Authorization": f"Basic {auth_b64}", "Content-Type": "application/json"},
                json={
                    "description": description,
                    "to": to_address,
                    "from": from_address,
                    "front": front_html,
                    "back": back_html,
                    "size": "6x9",
                    "use_type": "marketing",
                },
            )
            r.raise_for_status()
            data = r.json()
            return {"mode": "live", "lob_id": data.get("id"), "url": data.get("url")}
