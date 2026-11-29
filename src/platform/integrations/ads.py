"""
src/platform/integrations/ads.py - Live Meta Marketing API (v21.0) & Google Ads API (v18) Clients
Resolves credentials from the workspace's encrypted vault first, falling back to environment variables.
"""

from __future__ import annotations
import os
from typing import Any, Dict, Optional
import httpx

from src.platform.db import PlatformDatabase


class MetaAdsClient:
    """Real Meta Graph Marketing API v21.0 client."""

    GRAPH_BASE = "https://graph.facebook.com/v21.0"

    def __init__(self, access_token: str, ad_account_id: str, page_id: str = ""):
        self.access_token = access_token
        self.ad_account_id = ad_account_id.replace("act_", "")
        self.page_id = page_id

    @classmethod
    def from_workspace(cls, db: PlatformDatabase, workspace_id: str) -> Optional["MetaAdsClient"]:
        creds = db.get_decrypted_connection(workspace_id, "meta_ads") or {}
        token = creds.get("access_token") or os.environ.get("META_ADS_ACCESS_TOKEN")
        acct = creds.get("ad_account_id") or os.environ.get("META_AD_ACCOUNT_ID")
        page_id = creds.get("page_id") or os.environ.get("META_PAGE_ID", "")
        if token and acct:
            return cls(access_token=token, ad_account_id=acct, page_id=page_id)
        return None

    def create_campaign(self, name: str, daily_budget_cents: int, initial_status: str = "PAUSED") -> Dict[str, Any]:
        status = "ACTIVE" if initial_status.lower() == "active" else "PAUSED"
        with httpx.Client(timeout=20.0) as client:
            c_resp = client.post(
                f"{self.GRAPH_BASE}/act_{self.ad_account_id}/campaigns",
                data={
                    "name": name,
                    "objective": "OUTCOME_SALES",
                    "status": status,
                    "special_ad_categories": "[]",
                    "access_token": self.access_token,
                },
            )
            c_resp.raise_for_status()
            campaign_id = c_resp.json()["id"]

            a_resp = client.post(
                f"{self.GRAPH_BASE}/act_{self.ad_account_id}/adsets",
                data={
                    "name": f"{name} — Broad Targeting AdSet",
                    "campaign_id": campaign_id,
                    "daily_budget": str(max(100, daily_budget_cents)),
                    "billing_event": "IMPRESSIONS",
                    "optimization_goal": "OFFSITE_CONVERSIONS",
                    "targeting": '{"geo_locations":{"countries":["US"]}}',
                    "status": status,
                    "access_token": self.access_token,
                },
            )
            a_resp.raise_for_status()
            adset_id = a_resp.json()["id"]
            return {"mode": "live", "external_campaign_id": campaign_id, "adset_id": adset_id}

    def update_campaign(self, external_campaign_id: str, status: Optional[str] = None, daily_budget_cents: Optional[int] = None) -> bool:
        data: Dict[str, Any] = {"access_token": self.access_token}
        if status is not None:
            data["status"] = "ACTIVE" if status.lower() == "active" else "PAUSED"
        if daily_budget_cents is not None:
            data["daily_budget"] = str(max(100, daily_budget_cents))
        with httpx.Client(timeout=15.0) as client:
            r = client.post(f"{self.GRAPH_BASE}/{external_campaign_id}", data=data)
            r.raise_for_status()
            return bool(r.json().get("success", True))

    def fetch_insights(self, external_campaign_id: str) -> Optional[Dict[str, Any]]:
        with httpx.Client(timeout=15.0) as client:
            r = client.get(
                f"{self.GRAPH_BASE}/{external_campaign_id}/insights",
                params={
                    "fields": "spend,impressions,clicks,actions,action_values",
                    "date_preset": "last_7d",
                    "access_token": self.access_token,
                },
            )
            r.raise_for_status()
            rows = r.json().get("data", [])
            if not rows:
                return None
            row = rows[0]
            spend_cents = int(round(float(row.get("spend", 0)) * 100))
            impressions = int(row.get("impressions", 0))
            clicks = int(row.get("clicks", 0))
            conversions = 0
            for act in row.get("actions", []):
                if act.get("action_type") in ("purchase", "offsite_conversion.fb_pixel_purchase", "lead"):
                    conversions += int(float(act.get("value", 0)))
            rev_cents = 0
            for av in row.get("action_values", []):
                if av.get("action_type") in ("purchase", "offsite_conversion.fb_pixel_purchase"):
                    rev_cents += int(round(float(av.get("value", 0)) * 100))
            return {
                "spend_cents": spend_cents,
                "revenue_cents": rev_cents,
                "impressions": impressions,
                "clicks": clicks,
                "conversions": conversions,
            }


class GoogleAdsClient:
    """Real Google Ads REST API v18 client (Search & YouTube)."""

    ADS_BASE = "https://googleads.googleapis.com/v18"

    def __init__(
        self,
        developer_token: str,
        client_id: str,
        client_secret: str,
        refresh_token: str,
        customer_id: str,
        login_customer_id: str = "",
    ):
        self.developer_token = developer_token
        self.client_id = client_id
        self.client_secret = client_secret
        self.refresh_token = refresh_token
        self.customer_id = customer_id.replace("-", "")
        self.login_customer_id = login_customer_id.replace("-", "")

    @classmethod
    def from_workspace(cls, db: PlatformDatabase, workspace_id: str) -> Optional["GoogleAdsClient"]:
        creds = db.get_decrypted_connection(workspace_id, "google_ads") or db.get_decrypted_connection(workspace_id, "youtube_ads") or {}
        dev_tok = creds.get("developer_token") or os.environ.get("GOOGLE_ADS_DEVELOPER_TOKEN")
        cid = creds.get("client_id") or os.environ.get("GOOGLE_ADS_CLIENT_ID")
        csec = creds.get("client_secret") or os.environ.get("GOOGLE_ADS_CLIENT_SECRET")
        rtok = creds.get("refresh_token") or os.environ.get("GOOGLE_ADS_REFRESH_TOKEN")
        cust = creds.get("customer_id") or os.environ.get("GOOGLE_ADS_CUSTOMER_ID")
        login_cust = creds.get("login_customer_id") or os.environ.get("GOOGLE_ADS_LOGIN_CUSTOMER_ID", "")
        if dev_tok and cid and csec and rtok and cust:
            return cls(dev_tok, cid, csec, rtok, cust, login_cust)
        return None

    def _get_access_token(self, client: httpx.Client) -> str:
        r = client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "refresh_token": self.refresh_token,
                "grant_type": "refresh_token",
            },
        )
        r.raise_for_status()
        return r.json()["access_token"]

    def _headers(self, access_token: str) -> Dict[str, str]:
        h = {
            "Authorization": f"Bearer {access_token}",
            "developer-token": self.developer_token,
            "Content-Type": "application/json",
        }
        if self.login_customer_id:
            h["login-customer-id"] = self.login_customer_id
        return h

    def create_campaign(self, name: str, daily_budget_cents: int, channel: str = "google_ads", initial_status: str = "PAUSED") -> Dict[str, Any]:
        g_status = "ENABLED" if initial_status.lower() == "active" else "PAUSED"
        advertising_channel = "VIDEO" if channel == "youtube_ads" else "SEARCH"
        with httpx.Client(timeout=20.0) as client:
            headers = self._headers(self._get_access_token(client))
            b_resp = client.post(
                f"{self.ADS_BASE}/customers/{self.customer_id}/campaignBudgets:mutate",
                headers=headers,
                json={
                    "operations": [
                        {
                            "create": {
                                "name": f"{name} Budget",
                                "amountMicros": str(max(100, daily_budget_cents) * 10_000),
                                "deliveryMethod": "STANDARD",
                            }
                        }
                    ]
                },
            )
            b_resp.raise_for_status()
            budget_rn = b_resp.json()["results"][0]["resourceName"]

            c_resp = client.post(
                f"{self.ADS_BASE}/customers/{self.customer_id}/campaigns:mutate",
                headers=headers,
                json={
                    "operations": [
                        {
                            "create": {
                                "name": name,
                                "advertisingChannelType": advertising_channel,
                                "status": g_status,
                                "campaignBudget": budget_rn,
                                "manualCpc": {},
                            }
                        }
                    ]
                },
            )
            c_resp.raise_for_status()
            camp_rn = c_resp.json()["results"][0]["resourceName"]
            ext_id = camp_rn.split("/")[-1]
            return {"mode": "live", "external_campaign_id": ext_id, "resource_name": camp_rn}

    def fetch_insights(self, external_campaign_id: str) -> Optional[Dict[str, Any]]:
        query = (
            f"SELECT campaign.id, metrics.cost_micros, metrics.impressions, metrics.clicks, "
            f"metrics.conversions, metrics.conversions_value FROM campaign "
            f"WHERE campaign.id = {external_campaign_id} AND segments.date DURING LAST_7_DAYS"
        )
        with httpx.Client(timeout=20.0) as client:
            headers = self._headers(self._get_access_token(client))
            r = client.post(
                f"{self.ADS_BASE}/customers/{self.customer_id}/googleAds:searchStream",
                headers=headers,
                json={"query": query},
            )
            r.raise_for_status()
            batches = r.json()
            if not batches or not batches[0].get("results"):
                return None
            m = batches[0]["results"][0].get("metrics", {})
            return {
                "spend_cents": int(round(int(m.get("costMicros", 0)) / 10_000.0)),
                "revenue_cents": int(round(float(m.get("conversionsValue", 0)) * 100)),
                "impressions": int(m.get("impressions", 0)),
                "clicks": int(m.get("clicks", 0)),
                "conversions": int(round(float(m.get("conversions", 0)))),
            }
