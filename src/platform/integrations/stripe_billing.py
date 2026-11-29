"""
src/platform/integrations/stripe_billing.py - Live Stripe Checkout, Ad-Spend Fee Metering & Webhooks
"""

from __future__ import annotations
import json
import os
from typing import Any, Dict, Optional
import httpx

from src.platform.db import PlatformDatabase
from src.platform.models import PLAN_TIERS
from src.platform.security import verify_stripe_signature


class StripeBillingClient:
    """Handles Stripe Checkout Sessions, Ad-Spend Management Fees, and Verified Webhooks."""

    BASE_URL = "https://api.stripe.com/v1"

    def __init__(self, secret_key: str):
        self.secret_key = secret_key

    @classmethod
    def from_env(cls) -> Optional["StripeBillingClient"]:
        key = os.environ.get("STRIPE_SECRET_KEY")
        return cls(key) if key else None

    def create_checkout_session(
        self,
        org_id: str,
        plan_tier: str,
        success_url: str,
        cancel_url: str,
    ) -> Dict[str, Any]:
        if plan_tier not in PLAN_TIERS:
            raise ValueError(f"Invalid plan_tier '{plan_tier}'")
        tier = PLAN_TIERS[plan_tier]
        price_cents = int(tier["monthly_price_usd"] * 100)

        with httpx.Client(timeout=20.0) as client:
            r = client.post(
                f"{self.BASE_URL}/checkout/sessions",
                auth=(self.secret_key, ""),
                data={
                    "mode": "subscription",
                    "success_url": success_url,
                    "cancel_url": cancel_url,
                    "client_reference_id": org_id,
                    "metadata[org_id]": org_id,
                    "metadata[plan_tier]": plan_tier,
                    "line_items[0][price_data][currency]": "usd",
                    "line_items[0][price_data][unit_amount]": str(price_cents),
                    "line_items[0][price_data][recurring][interval]": "month",
                    "line_items[0][price_data][product_data][name]": f"Contagious AI CMO — {tier['name']} Plan",
                    "line_items[0][quantity]": "1",
                },
            )
            r.raise_for_status()
            data = r.json()
            return {"mode": "live", "session_id": data["id"], "checkout_url": data["url"]}

    def charge_ad_spend_fee(self, stripe_customer_id: str, ad_spend_cents: int, plan_tier: str) -> Dict[str, Any]:
        fee_pct = float(PLAN_TIERS.get(plan_tier, PLAN_TIERS["pro"])["ad_spend_fee_pct"])
        fee_cents = max(50, int(round(ad_spend_cents * (fee_pct / 100.0))))
        with httpx.Client(timeout=15.0) as client:
            r = client.post(
                f"{self.BASE_URL}/invoiceitems",
                auth=(self.secret_key, ""),
                data={
                    "customer": stripe_customer_id,
                    "amount": str(fee_cents),
                    "currency": "usd",
                    "description": f"Contagious Ad-Spend Management Fee ({fee_pct:.0f}% on ${ad_spend_cents/100:.2f})",
                },
            )
            r.raise_for_status()
            return {"mode": "live", "invoice_item_id": r.json()["id"], "fee_cents": fee_cents}

    @staticmethod
    def process_webhook(db: PlatformDatabase, payload_bytes: bytes, sig_header: str) -> Dict[str, Any]:
        webhook_secret = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
        if webhook_secret:
            if not verify_stripe_signature(payload_bytes, sig_header, webhook_secret):
                raise ValueError("Invalid Stripe-Signature webhook header.")

        event = json.loads(payload_bytes.decode("utf-8"))
        event_id = event.get("id")
        event_type = event.get("type", "")
        if not event_id:
            raise ValueError("Missing Stripe event id.")

        is_new = db.record_stripe_event(event_id, event_type)
        if not is_new:
            return {"status": "duplicate_ignored", "event_id": event_id}

        obj = (event.get("data") or {}).get("object") or {}
        meta = obj.get("metadata") or {}
        org_id = meta.get("org_id") or obj.get("client_reference_id") or "org_default"
        plan_tier = meta.get("plan_tier")

        if event_type in ("checkout.session.completed", "invoice.paid") and plan_tier in PLAN_TIERS:
            db.change_plan(org_id, plan_tier)
            grant_amt = int(PLAN_TIERS[plan_tier]["monthly_credits"])
            db.grant_credits(
                org_id=org_id,
                workspace_id=None,
                amount=grant_amt,
                reference_id=f"stripe_{event_id}",
                description=f"Stripe {PLAN_TIERS[plan_tier]['name']} Plan Credit Grant ({grant_amt:,} credits)",
            )
            return {"status": "processed", "org_id": org_id, "plan_tier": plan_tier, "credits_granted": grant_amt}

        return {"status": "ignored_event_type", "event_type": event_type}
