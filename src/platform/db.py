"""
src/platform/db.py - Persistent Multi-Tenant Storage, Credit Ledger, and Vault
Uses SQLite WAL mode locally with schema aligned to migrations/001_initial_schema.sql.
"""

from __future__ import annotations
import hashlib
import json
import os
import secrets
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.platform.models import PLAN_TIERS
from src.platform.security import decrypt_credentials, encrypt_credentials, hash_password, verify_password

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "platform.db"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class PlatformDatabase:
    """Thread-safe SQLite WAL persistence layer for workspaces, creatives, campaigns, and credits."""

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = Path(db_path or os.environ.get("PLATFORM_DB_PATH", str(DEFAULT_DB_PATH)))
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()
        self._seed_default_workspace()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS organizations (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    plan_tier TEXT NOT NULL DEFAULT 'pro',
                    overage_enabled INTEGER NOT NULL DEFAULT 1,
                    overage_cap_cents INTEGER NOT NULL DEFAULT 10000,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS workspaces (
                    id TEXT PRIMARY KEY,
                    org_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    domain_url TEXT NOT NULL,
                    monthly_budget_cents INTEGER NOT NULL DEFAULT 300000,
                    autopilot_mode TEXT NOT NULL DEFAULT 'bounded_autopilot',
                    primary_goal TEXT NOT NULL DEFAULT 'purchases',
                    target_cpa_cents INTEGER NOT NULL DEFAULT 3000,
                    target_roas REAL NOT NULL DEFAULT 3.2,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (org_id) REFERENCES organizations(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS brand_kits (
                    workspace_id TEXT PRIMARY KEY,
                    brand_name TEXT NOT NULL,
                    tagline TEXT NOT NULL,
                    tone_of_voice TEXT NOT NULL,
                    colors_json TEXT NOT NULL,
                    fonts_json TEXT NOT NULL,
                    products_json TEXT NOT NULL,
                    icps_json TEXT NOT NULL,
                    competitors_json TEXT NOT NULL,
                    banned_claims_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS credit_ledger (
                    id TEXT PRIMARY KEY,
                    org_id TEXT NOT NULL,
                    workspace_id TEXT,
                    tx_type TEXT NOT NULL,
                    amount INTEGER NOT NULL,
                    reference_id TEXT NOT NULL,
                    description TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE (org_id, tx_type, reference_id)
                );

                CREATE TABLE IF NOT EXISTS ad_connections (
                    id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    account_label TEXT NOT NULL,
                    encrypted_credentials TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'connected',
                    created_at TEXT NOT NULL,
                    UNIQUE (workspace_id, provider)
                );

                CREATE TABLE IF NOT EXISTS creatives (
                    id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    format TEXT NOT NULL,
                    aspect_ratio TEXT NOT NULL,
                    actor_name TEXT NOT NULL,
                    voice_style TEXT NOT NULL,
                    hook_text TEXT NOT NULL,
                    body_script TEXT NOT NULL,
                    cta_text TEXT NOT NULL,
                    storyboard_json TEXT NOT NULL,
                    media_url TEXT NOT NULL,
                    thumbnail_url TEXT,
                    qa_score INTEGER NOT NULL,
                    qa_notes_json TEXT NOT NULL,
                    provider_mode TEXT NOT NULL,
                    credits_cost INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS landing_pages (
                    id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    slug TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    icp_name TEXT NOT NULL,
                    headline TEXT NOT NULL,
                    subheadline TEXT NOT NULL,
                    cta_text TEXT NOT NULL,
                    html_content TEXT NOT NULL,
                    pixel_id TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'published',
                    views INTEGER NOT NULL DEFAULT 0,
                    conversions INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS campaigns (
                    id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'paused',
                    daily_budget_cents INTEGER NOT NULL,
                    spend_cents INTEGER NOT NULL DEFAULT 0,
                    revenue_cents INTEGER NOT NULL DEFAULT 0,
                    impressions INTEGER NOT NULL DEFAULT 0,
                    clicks INTEGER NOT NULL DEFAULT 0,
                    conversions INTEGER NOT NULL DEFAULT 0,
                    frequency REAL NOT NULL DEFAULT 1.0,
                    creative_id TEXT,
                    landing_page_id TEXT,
                    external_campaign_id TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS outreach_campaigns (
                    id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    title TEXT NOT NULL,
                    audience_summary TEXT NOT NULL,
                    sequence_json TEXT NOT NULL,
                    recipient_count INTEGER NOT NULL,
                    sent_count INTEGER NOT NULL DEFAULT 0,
                    reply_or_scan_count INTEGER NOT NULL DEFAULT 0,
                    proof_url TEXT,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS approval_requests (
                    id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    agent_name TEXT NOT NULL,
                    action_type TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS agent_runs (
                    id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    agent_name TEXT NOT NULL,
                    workflow_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    input_json TEXT NOT NULL,
                    output_json TEXT NOT NULL,
                    duration_ms INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tracking_events (
                    id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    landing_page_id TEXT,
                    campaign_id TEXT,
                    event_name TEXT NOT NULL,
                    value_cents INTEGER NOT NULL DEFAULT 0,
                    utm_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS api_keys (
                    id TEXT PRIMARY KEY,
                    org_id TEXT NOT NULL,
                    label TEXT NOT NULL,
                    key_prefix TEXT NOT NULL,
                    key_hash TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    full_name TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS memberships (
                    user_id TEXT NOT NULL,
                    org_id TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'owner',
                    PRIMARY KEY (user_id, org_id)
                );

                CREATE TABLE IF NOT EXISTS outreach_leads (
                    id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    outreach_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    email TEXT,
                    company TEXT,
                    role TEXT,
                    address_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'enrolled',
                    current_step INTEGER NOT NULL DEFAULT 0,
                    next_send_at TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS stripe_events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    processed_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS instagram_audits (
                    id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    handle TEXT NOT NULL,
                    data_source TEXT NOT NULL,
                    overall_score INTEGER NOT NULL DEFAULT 0,
                    post_count INTEGER NOT NULL DEFAULT 0,
                    profile_json TEXT NOT NULL,
                    metrics_summary_json TEXT NOT NULL,
                    post_analyses_json TEXT NOT NULL,
                    internal_alignment_json TEXT NOT NULL,
                    recommendations_json TEXT NOT NULL,
                    report_markdown TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(outreach_leads)").fetchall()}
            if "current_step" not in cols:
                conn.execute("ALTER TABLE outreach_leads ADD COLUMN current_step INTEGER NOT NULL DEFAULT 0")
            if "next_send_at" not in cols:
                conn.execute("ALTER TABLE outreach_leads ADD COLUMN next_send_at TEXT")

    def _seed_default_workspace(self) -> None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT id FROM workspaces LIMIT 1").fetchone()
            if row:
                return
            org_id = "org_default"
            ws_id = "ws_default"
            now = _utc_now()
            conn.execute(
                "INSERT INTO organizations (id, name, plan_tier, overage_enabled, overage_cap_cents, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (org_id, "Acme Growth Org", "pro", 1, 20000, now),
            )
            conn.execute(
                """INSERT INTO workspaces
                   (id, org_id, name, domain_url, monthly_budget_cents, autopilot_mode, primary_goal, target_cpa_cents, target_roas, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (ws_id, org_id, "Acme Glow Skincare", "https://acmeglow.example.com", 600000, "bounded_autopilot", "purchases", 2800, 3.4, now),
            )
            conn.execute(
                """INSERT INTO brand_kits
                   (workspace_id, brand_name, tagline, tone_of_voice, colors_json, fonts_json, products_json, icps_json, competitors_json, banned_claims_json, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    ws_id,
                    "Acme Glow",
                    "Clinical-grade Vitamin C that actually absorbs.",
                    "Confident, clinical, approachable UGC",
                    json.dumps(["#0F172A", "#F59E0B", "#FFFBEB"]),
                    json.dumps(["Space Grotesk", "Inter"]),
                    json.dumps([
                        {
                            "name": "20% Vitamin C + Ferulic Serum",
                            "price_usd": 58.0,
                            "description": "Stabilized brightening serum for hyperpigmentation and daily radiance.",
                            "key_benefits": ["Visibly brighter skin in 14 days", "Fragrance-free dermatologist tested", "Airless UV-shield pump"],
                        }
                    ]),
                    json.dumps([
                        {
                            "name": "Skincare Enthusiasts (25-44)",
                            "demographics": "Urban professionals, skincare-conscious shoppers",
                            "pain_points": ["Sticky oxidized serums", "Paying $160+ for luxury labels"],
                            "buying_triggers": ["Before/after clinical proof", "60-day money-back guarantee"],
                        },
                        {
                            "name": "Minimalist Routine Builders",
                            "demographics": "Busy parents & founders wanting 2-step morning routine",
                            "pain_points": ["Too many steps", "Irritation from harsh acids"],
                            "buying_triggers": ["Single-step glow", "Clean ingredient list"],
                        },
                    ]),
                    json.dumps(["SkinCeuticals", "Drunk Elephant", "Summer Fridays"]),
                    json.dumps(["cures eczema", "100% guaranteed overnight results", "FDA approved drug"]),
                    now,
                ),
            )
            # Grant initial 20,000 Pro credits
            conn.execute(
                "INSERT INTO credit_ledger (id, org_id, workspace_id, tx_type, amount, reference_id, description, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (str(uuid.uuid4()), org_id, ws_id, "grant", 20000, "initial_pro_grant", "Monthly Pro Plan Credit Grant (20,000 credits)", now),
            )
            # Seed realistic active campaigns so Command Center & Causal Optimizer work immediately
            seed_campaigns = [
                ("cmp_meta_ugc", ws_id, "Meta Reels — UGC Hook Matrix v1", "meta_ads", "active", 6000, 42000, 176400, 48200, 1180, 31, 2.1, None, None, "meta_2385910"),
                ("cmp_google_search", ws_id, "Google Search — High-Intent Vitamin C", "google_ads", "active", 3500, 24500, 88200, 14900, 620, 18, 1.4, None, None, "gads_998120"),
                ("cmp_yt_shorts", ws_id, "YouTube Shorts — Derm Mythbuster", "youtube_ads", "active", 2500, 17500, 50750, 29400, 510, 10, 1.8, None, None, "yt_771204"),
                ("cmp_ctv_stream", ws_id, "Streaming TV — Hulu & Roku Spot", "streaming_tv", "paused", 5000, 0, 0, 0, 0, 0, 1.0, None, None, "ctv_pending"),
                ("cmp_email_b2b", ws_id, "Boutique Spa Wholesale Outreach", "email_outreach", "active", 500, 1200, 14500, 420, 118, 4, 1.0, None, None, "resend_seq_01"),
                ("cmp_direct_mail", ws_id, "Austin & NYC Postcard Drop (500)", "direct_mail", "active", 1500, 34000, 92800, 500, 64, 16, 1.0, None, None, "lob_batch_01"),
            ]
            for c in seed_campaigns:
                conn.execute(
                    """INSERT INTO campaigns
                       (id, workspace_id, name, channel, status, daily_budget_cents, spend_cents, revenue_cents, impressions, clicks, conversions, frequency, creative_id, landing_page_id, external_campaign_id, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (*c, now),
                )
            # Seed a pending approval proposal so Approval Queue is demonstrable out of the box
            conn.execute(
                """INSERT INTO approval_requests (id, workspace_id, agent_name, action_type, summary, payload_json, status, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    "apr_seed_01",
                    ws_id,
                    "autopilot_optimizer",
                    "budget_reallocation",
                    "Meta Reels ROAS is 4.20x vs YouTube Shorts 2.90x. Shift $15/day from YouTube Shorts to Meta Reels?",
                    json.dumps({"from_campaign_id": "cmp_yt_shorts", "to_campaign_id": "cmp_meta_ugc", "shift_daily_cents": 1500}),
                    "pending",
                    now,
                ),
            )
            # Seed default API key for MCP / REST testing
            raw_key = "rk_live_demo_contagious_render_001"
            key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
            conn.execute(
                "INSERT INTO api_keys (id, org_id, label, key_prefix, key_hash, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("key_seed_01", org_id, "Default Developer & MCP Key", "rk_live_demo...", key_hash, now),
            )
            # Seed default demo founder user
            conn.execute(
                "INSERT INTO users (id, email, password_hash, full_name, created_at) VALUES (?, ?, ?, ?, ?)",
                ("usr_default", "founder@contagious.ai", hash_password("contagious-demo"), "Demo Founder", now),
            )
            conn.execute(
                "INSERT INTO memberships (user_id, org_id, role) VALUES (?, ?, ?)",
                ("usr_default", org_id, "owner"),
            )

    def get_workspace(self, workspace_id: str = "ws_default") -> Dict[str, Any]:
        with self._lock, self._connect() as conn:
            ws = conn.execute("SELECT * FROM workspaces WHERE id = ?", (workspace_id,)).fetchone()
            if not ws:
                raise ValueError(f"Workspace {workspace_id} not found")
            org = conn.execute("SELECT * FROM organizations WHERE id = ?", (ws["org_id"],)).fetchone()
            brand = conn.execute("SELECT * FROM brand_kits WHERE workspace_id = ?", (workspace_id,)).fetchone()
            return {
                "workspace": dict(ws),
                "organization": dict(org) if org else {},
                "brand_kit": self._deserialize_brand(dict(brand)) if brand else None,
            }

    @staticmethod
    def _deserialize_brand(row: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "workspace_id": row["workspace_id"],
            "brand_name": row["brand_name"],
            "tagline": row["tagline"],
            "tone_of_voice": row["tone_of_voice"],
            "colors": json.loads(row["colors_json"]),
            "fonts": json.loads(row["fonts_json"]),
            "products": json.loads(row["products_json"]),
            "icps": json.loads(row["icps_json"]),
            "competitors": json.loads(row["competitors_json"]),
            "banned_claims": json.loads(row["banned_claims_json"]),
            "updated_at": row["updated_at"],
        }

    def upsert_workspace_and_brand(
        self,
        workspace_id: str,
        name: str,
        domain_url: str,
        monthly_budget_cents: int,
        autopilot_mode: str,
        primary_goal: str,
        target_cpa_cents: int,
        target_roas: float,
        brand_kit: Dict[str, Any],
    ) -> Dict[str, Any]:
        now = _utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """UPDATE workspaces
                   SET name = ?, domain_url = ?, monthly_budget_cents = ?, autopilot_mode = ?,
                       primary_goal = ?, target_cpa_cents = ?, target_roas = ?
                   WHERE id = ?""",
                (name, domain_url, monthly_budget_cents, autopilot_mode, primary_goal, target_cpa_cents, target_roas, workspace_id),
            )
            conn.execute(
                """INSERT INTO brand_kits
                   (workspace_id, brand_name, tagline, tone_of_voice, colors_json, fonts_json, products_json, icps_json, competitors_json, banned_claims_json, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(workspace_id) DO UPDATE SET
                     brand_name=excluded.brand_name,
                     tagline=excluded.tagline,
                     tone_of_voice=excluded.tone_of_voice,
                     colors_json=excluded.colors_json,
                     fonts_json=excluded.fonts_json,
                     products_json=excluded.products_json,
                     icps_json=excluded.icps_json,
                     competitors_json=excluded.competitors_json,
                     banned_claims_json=excluded.banned_claims_json,
                     updated_at=excluded.updated_at""",
                (
                    workspace_id,
                    brand_kit["brand_name"],
                    brand_kit.get("tagline", ""),
                    brand_kit.get("tone_of_voice", "Confident & clear"),
                    json.dumps(brand_kit.get("colors", ["#0F172A", "#F59E0B"])),
                    json.dumps(brand_kit.get("fonts", ["Inter"])),
                    json.dumps(brand_kit.get("products", [])),
                    json.dumps(brand_kit.get("icps", [])),
                    json.dumps(brand_kit.get("competitors", [])),
                    json.dumps(brand_kit.get("banned_claims", [])),
                    now,
                ),
            )
        return self.get_workspace(workspace_id)

    # --- Credit Ledger & Billing ---
    def get_credit_balance(self, org_id: str = "org_default") -> Dict[str, Any]:
        with self._lock, self._connect() as conn:
            org = conn.execute("SELECT * FROM organizations WHERE id = ?", (org_id,)).fetchone()
            tier_key = org["plan_tier"] if org else "pro"
            tier = PLAN_TIERS[tier_key]
            rows = conn.execute(
                "SELECT * FROM credit_ledger WHERE org_id = ? ORDER BY created_at DESC LIMIT 50",
                (org_id,),
            ).fetchall()
            balance = conn.execute(
                "SELECT COALESCE(SUM(amount), 0) AS bal FROM credit_ledger WHERE org_id = ?",
                (org_id,),
            ).fetchone()["bal"]
            return {
                "org_id": org_id,
                "plan_tier": tier_key,
                "plan_details": tier,
                "available_credits": int(balance),
                "overage_enabled": bool(org["overage_enabled"]) if org else True,
                "overage_cap_cents": int(org["overage_cap_cents"]) if org else 10000,
                "transactions": [dict(r) for r in rows],
            }

    def reserve_credits(self, org_id: str, workspace_id: str, amount: int, reference_id: str, description: str) -> bool:
        """Atomically reserves credits; returns False if insufficient balance and overage disabled."""
        if amount <= 0:
            return True
        with self._lock, self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM credit_ledger WHERE org_id = ? AND tx_type = 'reserve' AND reference_id = ?",
                (org_id, reference_id),
            ).fetchone()
            if existing:
                return True
            bal = conn.execute("SELECT COALESCE(SUM(amount), 0) AS bal FROM credit_ledger WHERE org_id = ?", (org_id,)).fetchone()["bal"]
            org = conn.execute("SELECT overage_enabled FROM organizations WHERE id = ?", (org_id,)).fetchone()
            overage_ok = bool(org["overage_enabled"]) if org else False
            if bal < amount and not overage_ok:
                return False
            conn.execute(
                "INSERT INTO credit_ledger (id, org_id, workspace_id, tx_type, amount, reference_id, description, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (str(uuid.uuid4()), org_id, workspace_id, "reserve", -abs(amount), reference_id, description, _utc_now()),
            )
            return True

    def refund_credits(self, org_id: str, workspace_id: str, amount: int, reference_id: str, description: str) -> None:
        if amount <= 0:
            return
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO credit_ledger (id, org_id, workspace_id, tx_type, amount, reference_id, description, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (str(uuid.uuid4()), org_id, workspace_id, "refund", abs(amount), reference_id, description, _utc_now()),
            )

    def change_plan(self, org_id: str, plan_tier: str, overage_enabled: Optional[bool] = None) -> Dict[str, Any]:
        if plan_tier not in PLAN_TIERS:
            raise ValueError(f"Unknown plan tier: {plan_tier}")
        with self._lock, self._connect() as conn:
            if overage_enabled is None:
                conn.execute("UPDATE organizations SET plan_tier = ? WHERE id = ?", (plan_tier, org_id))
            else:
                conn.execute(
                    "UPDATE organizations SET plan_tier = ?, overage_enabled = ? WHERE id = ?",
                    (plan_tier, 1 if overage_enabled else 0, org_id),
                )
        return self.get_credit_balance(org_id)

    # --- Connections ---
    def list_connections(self, workspace_id: str = "ws_default") -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, workspace_id, provider, account_label, status, created_at FROM ad_connections WHERE workspace_id = ?",
                (workspace_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def upsert_connection(self, workspace_id: str, provider: str, account_label: str, credentials: Dict[str, Any]) -> Dict[str, Any]:
        now = _utc_now()
        enc = encrypt_credentials(credentials)
        cid = f"conn_{provider}_{uuid.uuid4().hex[:8]}"
        with self._lock, self._connect() as conn:
            conn.execute(
                """INSERT INTO ad_connections (id, workspace_id, provider, account_label, encrypted_credentials, status, created_at)
                   VALUES (?, ?, ?, ?, ?, 'connected', ?)
                   ON CONFLICT(workspace_id, provider) DO UPDATE SET
                     account_label=excluded.account_label,
                     encrypted_credentials=excluded.encrypted_credentials,
                     status='connected'""",
                (cid, workspace_id, provider, account_label, enc, now),
            )
            row = conn.execute(
                "SELECT id, workspace_id, provider, account_label, status, created_at FROM ad_connections WHERE workspace_id = ? AND provider = ?",
                (workspace_id, provider),
            ).fetchone()
            return dict(row)

    def delete_connection(self, workspace_id: str, provider: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "DELETE FROM ad_connections WHERE workspace_id = ? AND provider = ?",
                (workspace_id, provider),
            )

    def get_decrypted_connection(self, workspace_id: str, provider: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT encrypted_credentials, account_label FROM ad_connections WHERE workspace_id = ? AND provider = ? AND status = 'connected'",
                (workspace_id, provider),
            ).fetchone()
            if not row:
                return None
            try:
                creds = decrypt_credentials(row["encrypted_credentials"])
                creds["_account_label"] = row["account_label"]
                return creds
            except Exception:
                return None

    # --- Creatives ---
    def save_creative(self, creative: Dict[str, Any]) -> Dict[str, Any]:
        now = creative.get("created_at") or _utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """INSERT INTO creatives
                   (id, workspace_id, title, format, aspect_ratio, actor_name, voice_style, hook_text, body_script, cta_text, storyboard_json, media_url, thumbnail_url, qa_score, qa_notes_json, provider_mode, credits_cost, status, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    creative["id"],
                    creative["workspace_id"],
                    creative["title"],
                    creative["format"],
                    creative["aspect_ratio"],
                    creative["actor_name"],
                    creative["voice_style"],
                    creative["hook_text"],
                    creative["body_script"],
                    creative["cta_text"],
                    json.dumps(creative["storyboard"]),
                    creative["media_url"],
                    creative.get("thumbnail_url"),
                    creative["qa_score"],
                    json.dumps(creative.get("qa_notes", [])),
                    creative.get("provider_mode", "sandbox"),
                    creative.get("credits_cost", 40),
                    creative.get("status", "ready"),
                    now,
                ),
            )
        creative["created_at"] = now
        return creative

    def list_creatives(self, workspace_id: str = "ws_default") -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM creatives WHERE workspace_id = ? ORDER BY created_at DESC",
                (workspace_id,),
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["storyboard"] = json.loads(d.pop("storyboard_json"))
                d["qa_notes"] = json.loads(d.pop("qa_notes_json"))
                out.append(d)
            return out

    # --- Landing Pages ---
    def save_landing_page(self, page: Dict[str, Any]) -> Dict[str, Any]:
        now = page.get("created_at") or _utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """INSERT INTO landing_pages
                   (id, workspace_id, slug, title, icp_name, headline, subheadline, cta_text, html_content, pixel_id, status, views, conversions, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    page["id"],
                    page["workspace_id"],
                    page["slug"],
                    page["title"],
                    page["icp_name"],
                    page["headline"],
                    page["subheadline"],
                    page["cta_text"],
                    page["html_content"],
                    page["pixel_id"],
                    page.get("status", "published"),
                    page.get("views", 0),
                    page.get("conversions", 0),
                    now,
                ),
            )
        page["created_at"] = now
        return page

    def get_landing_page_by_slug(self, slug: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM landing_pages WHERE slug = ?", (slug,)).fetchone()
            return dict(row) if row else None

    def list_landing_pages(self, workspace_id: str = "ws_default") -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, workspace_id, slug, title, icp_name, headline, subheadline, cta_text, pixel_id, status, views, conversions, created_at FROM landing_pages WHERE workspace_id = ? ORDER BY created_at DESC",
                (workspace_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def record_tracking_event(
        self,
        workspace_id: str,
        event_name: str,
        landing_page_id: Optional[str] = None,
        campaign_id: Optional[str] = None,
        value_cents: int = 0,
        utm: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        now = _utc_now()
        eid = f"evt_{uuid.uuid4().hex[:10]}"
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO tracking_events (id, workspace_id, landing_page_id, campaign_id, event_name, value_cents, utm_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (eid, workspace_id, landing_page_id, campaign_id, event_name, value_cents, json.dumps(utm or {}), now),
            )
            if landing_page_id:
                if event_name == "page_view":
                    conn.execute("UPDATE landing_pages SET views = views + 1 WHERE id = ?", (landing_page_id,))
                elif event_name in ("purchase", "lead", "conversion"):
                    conn.execute("UPDATE landing_pages SET conversions = conversions + 1 WHERE id = ?", (landing_page_id,))
            if campaign_id and event_name in ("purchase", "lead", "conversion"):
                conn.execute(
                    "UPDATE campaigns SET conversions = conversions + 1, revenue_cents = revenue_cents + ? WHERE id = ?",
                    (value_cents, campaign_id),
                )
        return {"event_id": eid, "event_name": event_name, "created_at": now}

    # --- Campaigns ---
    def save_campaign(self, campaign: Dict[str, Any]) -> Dict[str, Any]:
        now = campaign.get("created_at") or _utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """INSERT INTO campaigns
                   (id, workspace_id, name, channel, status, daily_budget_cents, spend_cents, revenue_cents, impressions, clicks, conversions, frequency, creative_id, landing_page_id, external_campaign_id, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    campaign["id"],
                    campaign["workspace_id"],
                    campaign["name"],
                    campaign["channel"],
                    campaign.get("status", "active"),
                    campaign["daily_budget_cents"],
                    campaign.get("spend_cents", 0),
                    campaign.get("revenue_cents", 0),
                    campaign.get("impressions", 0),
                    campaign.get("clicks", 0),
                    campaign.get("conversions", 0),
                    campaign.get("frequency", 1.0),
                    campaign.get("creative_id"),
                    campaign.get("landing_page_id"),
                    campaign.get("external_campaign_id"),
                    now,
                ),
            )
        campaign["created_at"] = now
        return campaign

    def list_campaigns(self, workspace_id: str = "ws_default") -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM campaigns WHERE workspace_id = ? ORDER BY created_at DESC",
                (workspace_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def update_campaign(self, campaign_id: str, **fields: Any) -> Optional[Dict[str, Any]]:
        if not fields:
            return None
        allowed = {"status", "daily_budget_cents", "spend_cents", "revenue_cents", "impressions", "clicks", "conversions", "frequency"}
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return None
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [campaign_id]
        with self._lock, self._connect() as conn:
            conn.execute(f"UPDATE campaigns SET {set_clause} WHERE id = ?", values)
            row = conn.execute("SELECT * FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
            return dict(row) if row else None

    # --- Outreach & Direct Mail ---
    def save_outreach_campaign(self, item: Dict[str, Any]) -> Dict[str, Any]:
        now = item.get("created_at") or _utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """INSERT INTO outreach_campaigns
                   (id, workspace_id, kind, title, audience_summary, sequence_json, recipient_count, sent_count, reply_or_scan_count, proof_url, status, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    item["id"],
                    item["workspace_id"],
                    item["kind"],
                    item["title"],
                    item["audience_summary"],
                    json.dumps(item["sequence"]),
                    item["recipient_count"],
                    item.get("sent_count", 0),
                    item.get("reply_or_scan_count", 0),
                    item.get("proof_url"),
                    item.get("status", "active"),
                    now,
                ),
            )
        item["created_at"] = now
        return item

    def list_outreach_campaigns(self, workspace_id: str = "ws_default") -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM outreach_campaigns WHERE workspace_id = ? ORDER BY created_at DESC",
                (workspace_id,),
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["sequence"] = json.loads(d.pop("sequence_json"))
                out.append(d)
            return out

    # --- Approvals & Agent Logs ---
    def create_approval(self, workspace_id: str, agent_name: str, action_type: str, summary: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        aid = f"apr_{uuid.uuid4().hex[:10]}"
        now = _utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO approval_requests (id, workspace_id, agent_name, action_type, summary, payload_json, status, created_at) VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)",
                (aid, workspace_id, agent_name, action_type, summary, json.dumps(payload), now),
            )
        return {"id": aid, "workspace_id": workspace_id, "agent_name": agent_name, "action_type": action_type, "summary": summary, "payload": payload, "status": "pending", "created_at": now}

    def list_approvals(self, workspace_id: str = "ws_default", status: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM approval_requests WHERE workspace_id = ? AND status = ? ORDER BY created_at DESC",
                    (workspace_id, status),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM approval_requests WHERE workspace_id = ? ORDER BY created_at DESC LIMIT 30",
                    (workspace_id,),
                ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["payload"] = json.loads(d.pop("payload_json"))
                out.append(d)
            return out

    def update_approval_status(self, approval_id: str, status: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            conn.execute("UPDATE approval_requests SET status = ? WHERE id = ?", (status, approval_id))
            row = conn.execute("SELECT * FROM approval_requests WHERE id = ?", (approval_id,)).fetchone()
            if not row:
                return None
            d = dict(row)
            d["payload"] = json.loads(d.pop("payload_json"))
            return d

    def log_agent_run(
        self,
        workspace_id: str,
        agent_name: str,
        workflow_name: str,
        status: str,
        summary: str,
        input_data: Dict[str, Any],
        output_data: Dict[str, Any],
        duration_ms: int = 0,
    ) -> Dict[str, Any]:
        rid = f"run_{uuid.uuid4().hex[:10]}"
        now = _utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """INSERT INTO agent_runs (id, workspace_id, agent_name, workflow_name, status, summary, input_json, output_json, duration_ms, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (rid, workspace_id, agent_name, workflow_name, status, summary, json.dumps(input_data), json.dumps(output_data), duration_ms, now),
            )
        return {"id": rid, "agent_name": agent_name, "workflow_name": workflow_name, "status": status, "summary": summary, "duration_ms": duration_ms, "created_at": now}

    def list_agent_runs(self, workspace_id: str = "ws_default", limit: int = 30) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, workspace_id, agent_name, workflow_name, status, summary, duration_ms, created_at FROM agent_runs WHERE workspace_id = ? ORDER BY created_at DESC LIMIT ?",
                (workspace_id, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    # --- API Keys ---
    def list_api_keys(self, org_id: str = "org_default") -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, org_id, label, key_prefix, created_at FROM api_keys WHERE org_id = ? ORDER BY created_at DESC",
                (org_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def create_api_key(self, org_id: str, label: str) -> Dict[str, Any]:
        raw_key = f"rk_live_{secrets.token_urlsafe(24)}"
        key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
        prefix = raw_key[:14] + "..."
        kid = f"key_{uuid.uuid4().hex[:10]}"
        now = _utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO api_keys (id, org_id, label, key_prefix, key_hash, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (kid, org_id, label, prefix, key_hash, now),
            )
        return {"id": kid, "label": label, "key_prefix": prefix, "api_key": raw_key, "created_at": now}

    def verify_api_key(self, raw_key: str) -> bool:
        key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT id FROM api_keys WHERE key_hash = ?", (key_hash,)).fetchone()
            return row is not None

    # --- Users, Auth & Multi-Tenant Workspaces ---
    def create_user(self, email: str, password: str, full_name: str, org_name: Optional[str] = None) -> Dict[str, Any]:
        clean_email = email.strip().lower()
        if not clean_email or "@" not in clean_email:
            raise ValueError("Valid email address is required.")
        if len(password) < 6:
            raise ValueError("Password must be at least 6 characters.")
        now = _utc_now()
        user_id = f"usr_{uuid.uuid4().hex[:10]}"
        org_id = f"org_{uuid.uuid4().hex[:10]}"
        ws_id = f"ws_{uuid.uuid4().hex[:10]}"
        pw_hash = hash_password(password)
        with self._lock, self._connect() as conn:
            existing = conn.execute("SELECT id FROM users WHERE email = ?", (clean_email,)).fetchone()
            if existing:
                raise ValueError("An account with this email already exists.")
            conn.execute(
                "INSERT INTO users (id, email, password_hash, full_name, created_at) VALUES (?, ?, ?, ?, ?)",
                (user_id, clean_email, pw_hash, full_name.strip() or clean_email.split("@")[0], now),
            )
            conn.execute(
                "INSERT INTO organizations (id, name, plan_tier, overage_enabled, overage_cap_cents, created_at) VALUES (?, ?, 'starter', 1, 10000, ?)",
                (org_id, org_name or f"{full_name.strip() or 'Growth'} Org", now),
            )
            conn.execute(
                "INSERT INTO memberships (user_id, org_id, role) VALUES (?, ?, 'owner')",
                (user_id, org_id),
            )
            conn.execute(
                """INSERT INTO workspaces
                   (id, org_id, name, domain_url, monthly_budget_cents, autopilot_mode, primary_goal, target_cpa_cents, target_roas, created_at)
                   VALUES (?, ?, ?, 'https://example.com', 300000, 'bounded_autopilot', 'purchases', 3000, 3.0, ?)""",
                (ws_id, org_id, f"{full_name.strip() or 'My'} Brand", now),
            )
            conn.execute(
                "INSERT INTO credit_ledger (id, org_id, workspace_id, tx_type, amount, reference_id, description, created_at) VALUES (?, ?, ?, 'grant', 8000, ?, 'Initial Starter Plan Grant (8,000 credits)', ?)",
                (str(uuid.uuid4()), org_id, ws_id, f"signup_{user_id}", now),
            )
        return {"user_id": user_id, "email": clean_email, "full_name": full_name, "org_id": org_id, "workspace_id": ws_id, "role": "owner"}

    def authenticate_user(self, email: str, password: str) -> Optional[Dict[str, Any]]:
        clean_email = email.strip().lower()
        with self._lock, self._connect() as conn:
            u = conn.execute("SELECT * FROM users WHERE email = ?", (clean_email,)).fetchone()
            if not u or not verify_password(password, u["password_hash"]):
                return None
            mem = conn.execute("SELECT org_id, role FROM memberships WHERE user_id = ? LIMIT 1", (u["id"],)).fetchone()
            org_id = mem["org_id"] if mem else "org_default"
            ws = conn.execute("SELECT id FROM workspaces WHERE org_id = ? ORDER BY created_at ASC LIMIT 1", (org_id,)).fetchone()
            return {
                "user_id": u["id"],
                "email": u["email"],
                "full_name": u["full_name"],
                "org_id": org_id,
                "workspace_id": ws["id"] if ws else "ws_default",
                "role": mem["role"] if mem else "owner",
            }

    def list_user_workspaces(self, org_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if org_id:
                rows = conn.execute("SELECT id, org_id, name, domain_url, autopilot_mode FROM workspaces WHERE org_id = ? ORDER BY created_at ASC", (org_id,)).fetchall()
            else:
                rows = conn.execute("SELECT id, org_id, name, domain_url, autopilot_mode FROM workspaces ORDER BY created_at ASC").fetchall()
            return [dict(r) for r in rows]

    def create_workspace(self, org_id: str, name: str, domain_url: str = "https://example.com") -> Dict[str, Any]:
        ws_id = f"ws_{uuid.uuid4().hex[:10]}"
        now = _utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """INSERT INTO workspaces
                   (id, org_id, name, domain_url, monthly_budget_cents, autopilot_mode, primary_goal, target_cpa_cents, target_roas, created_at)
                   VALUES (?, ?, ?, ?, 300000, 'bounded_autopilot', 'purchases', 3000, 3.2, ?)""",
                (ws_id, org_id, name, domain_url, now),
            )
        return self.get_workspace(ws_id)

    def grant_credits(self, org_id: str, workspace_id: Optional[str], amount: int, reference_id: str, description: str) -> None:
        if amount <= 0:
            return
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO credit_ledger (id, org_id, workspace_id, tx_type, amount, reference_id, description, created_at) VALUES (?, ?, ?, 'grant', ?, ?, ?, ?)",
                (str(uuid.uuid4()), org_id, workspace_id, int(amount), reference_id, description, _utc_now()),
            )

    def record_stripe_event(self, event_id: str, event_type: str) -> bool:
        """Returns True if event is newly recorded, False if already processed (idempotent)."""
        with self._lock, self._connect() as conn:
            existing = conn.execute("SELECT event_id FROM stripe_events WHERE event_id = ?", (event_id,)).fetchone()
            if existing:
                return False
            conn.execute(
                "INSERT INTO stripe_events (event_id, event_type, processed_at) VALUES (?, ?, ?)",
                (event_id, event_type, _utc_now()),
            )
            return True

    # --- Outreach Leads & Stats ---
    def save_outreach_leads(self, workspace_id: str, outreach_id: str, leads: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        now = _utc_now()
        saved: List[Dict[str, Any]] = []
        with self._lock, self._connect() as conn:
            for ld in leads:
                lid = f"lead_{uuid.uuid4().hex[:10]}"
                step = int(ld.get("current_step", 0))
                next_at = ld.get("next_send_at")
                status = ld.get("status", "enrolled")
                conn.execute(
                    """INSERT INTO outreach_leads (id, workspace_id, outreach_id, name, email, company, role, address_json, status, current_step, next_send_at, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        lid,
                        workspace_id,
                        outreach_id,
                        ld.get("name", "Contact"),
                        ld.get("email"),
                        ld.get("company"),
                        ld.get("role"),
                        json.dumps(ld.get("address", {})),
                        status,
                        step,
                        next_at,
                        now,
                    ),
                )
                saved.append({**ld, "id": lid, "current_step": step, "next_send_at": next_at, "status": status})
        return saved

    def update_outreach_lead_step(self, lead_id: str, current_step: int, next_send_at: Optional[str], status: str = "enrolled") -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE outreach_leads SET current_step = ?, next_send_at = ?, status = ? WHERE id = ?",
                (current_step, next_send_at, status, lead_id),
            )

    def list_due_outreach_leads(self, workspace_id: str, now_iso: Optional[str] = None) -> List[Dict[str, Any]]:
        cutoff = now_iso or _utc_now()
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """SELECT * FROM outreach_leads
                   WHERE workspace_id = ? AND status = 'enrolled' AND next_send_at IS NOT NULL AND next_send_at <= ?""",
                (workspace_id, cutoff),
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["address"] = json.loads(d.pop("address_json"))
                out.append(d)
            return out

    def list_outreach_leads(self, workspace_id: str, outreach_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if outreach_id:
                rows = conn.execute("SELECT * FROM outreach_leads WHERE workspace_id = ? AND outreach_id = ?", (workspace_id, outreach_id)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM outreach_leads WHERE workspace_id = ? ORDER BY created_at DESC LIMIT 100", (workspace_id,)).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["address"] = json.loads(d.pop("address_json"))
                out.append(d)
            return out

    def update_outreach_stats(self, outreach_id: str, sent_delta: int = 0, reply_delta: int = 0) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE outreach_campaigns SET sent_count = sent_count + ?, reply_or_scan_count = reply_or_scan_count + ? WHERE id = ?",
                (sent_delta, reply_delta, outreach_id),
            )

    # --- Instagram Page Intelligence Audits ---
    def save_instagram_audit(self, audit: Dict[str, Any]) -> Dict[str, Any]:
        aid = audit.get("id") or f"ig_{uuid.uuid4().hex[:10]}"
        now = audit.get("created_at") or _utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """INSERT INTO instagram_audits
                   (id, workspace_id, handle, data_source, overall_score, post_count,
                    profile_json, metrics_summary_json, post_analyses_json,
                    internal_alignment_json, recommendations_json, report_markdown, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    aid,
                    audit["workspace_id"],
                    audit["handle"],
                    audit["data_source"],
                    int(audit.get("overall_score", 0)),
                    int(audit.get("post_count", 0)),
                    json.dumps(audit.get("profile", {})),
                    json.dumps(audit.get("metrics_summary", {})),
                    json.dumps(audit.get("post_analyses", [])),
                    json.dumps(audit.get("internal_alignment", {})),
                    json.dumps(audit.get("recommendations", {})),
                    audit.get("report_markdown", ""),
                    now,
                ),
            )
        return {**audit, "id": aid, "created_at": now}

    def list_instagram_audits(self, workspace_id: str = "ws_default", limit: int = 20) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM instagram_audits WHERE workspace_id = ? ORDER BY created_at DESC LIMIT ?",
                (workspace_id, int(limit)),
            ).fetchall()
            out: List[Dict[str, Any]] = []
            for r in rows:
                d = dict(r)
                d["profile"] = json.loads(d.pop("profile_json"))
                d["metrics_summary"] = json.loads(d.pop("metrics_summary_json"))
                d["post_analyses"] = json.loads(d.pop("post_analyses_json"))
                d["internal_alignment"] = json.loads(d.pop("internal_alignment_json"))
                d["recommendations"] = json.loads(d.pop("recommendations_json"))

                # Ensure cmo_intelligence is attached
                cmo = d["recommendations"].get("cmo_intelligence")
                if not cmo:
                    try:
                        from src.platform.agents.brand_resolver import resolve_brand_profile, build_cmo_performance_intelligence
                        bp = resolve_brand_profile(d.get("handle", ""))
                        cmo = build_cmo_performance_intelligence(bp, d["metrics_summary"], d["post_analyses"])
                        d["recommendations"]["cmo_intelligence"] = cmo
                    except Exception:
                        pass
                d["cmo_intelligence"] = cmo
                out.append(d)
            return out
