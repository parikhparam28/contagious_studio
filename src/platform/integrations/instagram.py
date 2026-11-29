"""
src/platform/integrations/instagram.py - Instagram Graph API Client & Flexible Post Export Parser
Supports live Meta/Instagram Graph API v21.0 (own Business/Creator page + Business Discovery),
user-supplied CSV/JSON post exports, and clean handle normalization.
"""

from __future__ import annotations
import csv
import io
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse
import httpx

from src.platform.db import PlatformDatabase


def normalize_instagram_handle(raw: Optional[str]) -> str:
    """Normalize '@handle' or 'https://instagram.com/handle/' into a clean lowercase username."""
    val = (raw or "").strip()
    if not val:
        return ""
    if "instagram.com" in val.lower():
        parsed = urlparse(val if val.startswith(("http://", "https://")) else f"https://{val}")
        parts = [p for p in parsed.path.split("/") if p]
        val = parts[0] if parts else ""
    val = val.lstrip("@").split("?")[0].split("/")[0].strip()
    return re.sub(r"[^A-Za-z0-9._]", "", val).lower()


def _to_int(val: Any, default: int = 0) -> int:
    if val is None or val == "":
        return default
    if isinstance(val, (int, float)):
        return max(0, int(val))
    cleaned = re.sub(r"[^\d.]", "", str(val).strip())
    if not cleaned:
        return default
    raw_u = str(val).strip().lower()
    num = float(cleaned)
    if raw_u.endswith("k"):
        num *= 1000
    elif raw_u.endswith("m"):
        num *= 1_000_000
    return max(0, int(round(num)))


def _normalize_media_type(raw_type: Optional[str], product_type: Optional[str] = None) -> str:
    t = (raw_type or "").strip().upper()
    p = (product_type or "").strip().upper()
    if "STOR" in p or "STOR" in t:
        return "STORIES"
    if "REEL" in p or "REEL" in t or t == "VIDEO":
        return "REELS"
    if "CAROUSEL" in t or "SIDECAR" in t or "ALBUM" in t:
        return "CAROUSEL_ALBUM"
    return "IMAGE"


def parse_custom_pillars(raw: Optional[str]) -> Dict[str, Tuple[str, ...]]:
    """Parse user custom content-pillar rules like 'Social Proof: review,case study | Offers: discount,launch'."""
    out: Dict[str, Tuple[str, ...]] = {}
    if not raw or not raw.strip():
        return out
    for chunk in re.split(r"[\n|;]+", raw.strip()):
        if ":" not in chunk:
            continue
        name, kw_str = chunk.split(":", 1)
        clean_name = name.strip()
        kws = tuple(k.strip().lower() for k in kw_str.split(",") if k.strip())
        if clean_name and kws:
            out[clean_name] = kws
    return out


def normalize_post_record(raw: Dict[str, Any], idx: int = 0) -> Dict[str, Any]:
    """Normalize heterogeneous post objects (Graph API, Meta CSV, or JSON) to one canonical schema."""
    caption = str(
        raw.get("caption")
        or raw.get("Description")
        or raw.get("description")
        or raw.get("text")
        or raw.get("body")
        or ""
    ).strip()
    media_type = _normalize_media_type(
        raw.get("media_type") or raw.get("type") or raw.get("format") or raw.get("Post type"),
        raw.get("media_product_type"),
    )
    likes = _to_int(raw.get("like_count") if "like_count" in raw else (raw.get("likes") or raw.get("Likes")))
    comments = _to_int(
        raw.get("comments_count") if "comments_count" in raw else (raw.get("comments") or raw.get("Comments"))
    )
    saves = _to_int(raw.get("saved") if "saved" in raw else (raw.get("saves") or raw.get("Saves")))
    shares = _to_int(raw.get("shares") if "shares" in raw else raw.get("Shares"))
    views = _to_int(raw.get("plays") or raw.get("views") or raw.get("video_views") or raw.get("Views"))
    reach = _to_int(
        raw.get("reach")
        or raw.get("Reach")
        or raw.get("impressions")
        or raw.get("Impressions")
        or views
    )
    duration_sec = _to_int(raw.get("duration_sec") or raw.get("video_duration") or raw.get("duration"))
    exits = _to_int(raw.get("exits"))
    taps_forward = _to_int(raw.get("taps_forward"))
    taps_back = _to_int(raw.get("taps_back"))
    replies = _to_int(raw.get("replies"))
    boost_flag = raw.get("is_boosted") or raw.get("boosted") or raw.get("ad_id") or ""
    is_boosted = str(boost_flag).strip().lower() in ("1", "true", "yes", "boosted") or (
        isinstance(boost_flag, str) and len(boost_flag) > 4 and boost_flag.isdigit()
    )
    timestamp = str(
        raw.get("timestamp")
        or raw.get("Publish time")
        or raw.get("date")
        or raw.get("created_at")
        or ""
    ).strip()
    permalink = str(raw.get("permalink") or raw.get("Permalink") or raw.get("url") or "").strip()
    return {
        "id": str(raw.get("id") or raw.get("Post ID") or f"ig_post_{idx + 1}"),
        "caption": caption,
        "media_type": media_type,
        "like_count": likes,
        "comments_count": comments,
        "saved": saves,
        "shares": shares,
        "views": views,
        "reach": reach,
        "duration_sec": duration_sec,
        "exits": exits,
        "taps_forward": taps_forward,
        "taps_back": taps_back,
        "replies": replies,
        "is_boosted": is_boosted,
        "timestamp": timestamp,
        "permalink": permalink,
    }


def parse_posts_input(posts_raw: str = "", posts_list: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """Parse JSON, CSV/TSV, or pipe/line-delimited post exports into canonical post dicts."""
    if posts_list and isinstance(posts_list, list):
        return [normalize_post_record(p, i) for i, p in enumerate(posts_list) if isinstance(p, dict)]

    raw = (posts_raw or "").strip()
    if not raw:
        return []

    if raw.startswith(("[", "{")):
        try:
            loaded = json.loads(raw)
            if isinstance(loaded, dict):
                loaded = loaded.get("posts") or loaded.get("data") or loaded.get("media") or []
            if isinstance(loaded, list):
                return [normalize_post_record(p, i) for i, p in enumerate(loaded) if isinstance(p, dict)]
        except Exception:
            pass

    lines = [ln for ln in raw.splitlines() if ln.strip()]
    if not lines:
        return []

    # Detect CSV / TSV header
    first_lower = lines[0].lower()
    if any(sep in lines[0] for sep in (",", "\t")) and any(
        hdr in first_lower for hdr in ("caption", "description", "like", "comment", "media", "type", "reach", "date", "post")
    ):
        delimiter = "\t" if ("\t" in lines[0] and "," not in lines[0]) else ","
        reader = csv.DictReader(io.StringIO(raw), delimiter=delimiter)
        parsed = [normalize_post_record(dict(row), i) for i, row in enumerate(reader) if any(str(v or "").strip() for v in row.values())]
        if parsed:
            return parsed

    # Flexible fallback: "caption | type | likes | comments | saves | reach" or plain line per post
    out: List[Dict[str, Any]] = []
    for i, ln in enumerate(lines):
        if "|" in ln:
            parts = [p.strip() for p in ln.split("|")]
            out.append(
                normalize_post_record(
                    {
                        "caption": parts[0] if len(parts) > 0 else "",
                        "media_type": parts[1] if len(parts) > 1 else "IMAGE",
                        "like_count": parts[2] if len(parts) > 2 else 0,
                        "comments_count": parts[3] if len(parts) > 3 else 0,
                        "saved": parts[4] if len(parts) > 4 else 0,
                        "reach": parts[5] if len(parts) > 5 else 0,
                    },
                    i,
                )
            )
        else:
            out.append(normalize_post_record({"caption": ln}, i))
    return out


class InstagramGraphClient:
    """Fetches Instagram Business/Creator profile and media posts via Meta Graph API v21.0."""

    GRAPH_BASE = "https://graph.facebook.com/v21.0"

    def __init__(self, access_token: str, ig_user_id: str = "", page_id: str = ""):
        self.access_token = access_token.strip()
        self.ig_user_id = ig_user_id.strip()
        self.page_id = page_id.strip()

    @classmethod
    def from_workspace(cls, db: PlatformDatabase, workspace_id: str) -> Optional["InstagramGraphClient"]:
        for provider in ("instagram", "social_organic", "meta_ads"):
            creds = db.get_decrypted_connection(workspace_id, provider) or {}
            token = creds.get("access_token") or creds.get("token")
            ig_id = creds.get("ig_user_id") or creds.get("instagram_account_id") or creds.get("instagram_id") or ""
            page_id = creds.get("page_id") or ""
            if token:
                return cls(access_token=str(token), ig_user_id=str(ig_id), page_id=str(page_id))
        env_token = os.environ.get("INSTAGRAM_ACCESS_TOKEN") or os.environ.get("META_ADS_ACCESS_TOKEN")
        env_ig = os.environ.get("INSTAGRAM_BUSINESS_ID") or os.environ.get("IG_USER_ID") or ""
        env_page = os.environ.get("META_PAGE_ID") or ""
        if env_token:
            return cls(access_token=env_token, ig_user_id=env_ig, page_id=env_page)
        return None

    def _resolve_ig_user_id(self, client: httpx.Client) -> str:
        if self.ig_user_id:
            return self.ig_user_id
        if self.page_id:
            r = client.get(
                f"{self.GRAPH_BASE}/{self.page_id}",
                params={"fields": "instagram_business_account", "access_token": self.access_token},
            )
            r.raise_for_status()
            ig_acct = (r.json().get("instagram_business_account") or {}).get("id")
            if ig_acct:
                self.ig_user_id = str(ig_acct)
                return self.ig_user_id
        acct_resp = client.get(
            f"{self.GRAPH_BASE}/me/accounts",
            params={"fields": "id,name,instagram_business_account", "access_token": self.access_token},
        )
        acct_resp.raise_for_status()
        for page in acct_resp.json().get("data", []):
            ig_acct = (page.get("instagram_business_account") or {}).get("id")
            if ig_acct:
                self.ig_user_id = str(ig_acct)
                return self.ig_user_id
        raise ValueError("No Instagram Business Account linked to this Meta token.")

    def _enrich_post_insights(self, client: httpx.Client, media_id: str, media_type: str) -> Dict[str, int]:
        if media_type == "STORIES":
            metrics = "reach,exits,replies,taps_forward,taps_back"
        elif media_type == "REELS":
            metrics = "reach,saved,shares,plays"
        else:
            metrics = "reach,saved"
        try:
            r = client.get(
                f"{self.GRAPH_BASE}/{media_id}/insights",
                params={"metric": metrics, "access_token": self.access_token},
            )
            if r.status_code >= 400:
                return {}
            out: Dict[str, int] = {}
            for item in r.json().get("data", []):
                name = item.get("name")
                vals = item.get("values") or []
                if name and vals:
                    val = _to_int(vals[0].get("value"))
                    out["views" if name == "plays" else name] = val
            return out
        except Exception:
            return {}

    def _fetch_business_discovery_account(
        self,
        client: httpx.Client,
        ig_id: str,
        target_handle: str,
        max_posts: int,
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        clean_target = normalize_instagram_handle(target_handle)
        bd_fields = (
            f"business_discovery.username({clean_target})"
            "{username,name,biography,followers_count,follows_count,media_count,website,"
            "media.limit(50){id,caption,media_type,media_product_type,timestamp,like_count,comments_count,permalink}}"
        )
        bd_r = client.get(
            f"{self.GRAPH_BASE}/{ig_id}",
            params={"fields": bd_fields, "access_token": self.access_token},
        )
        bd_r.raise_for_status()
        bd = bd_r.json().get("business_discovery") or {}
        media_block = bd.get("media") or {}
        raw_posts = list(media_block.get("data") or [])
        after = ((media_block.get("paging") or {}).get("cursors") or {}).get("after")
        while after and len(raw_posts) < max_posts:
            next_fields = (
                f"business_discovery.username({clean_target})"
                f"{{media.after({after}).limit(50)"
                "{id,caption,media_type,media_product_type,timestamp,like_count,comments_count,permalink}}"
            )
            nr = client.get(
                f"{self.GRAPH_BASE}/{ig_id}",
                params={"fields": next_fields, "access_token": self.access_token},
            )
            if nr.status_code >= 400:
                break
            m2 = (nr.json().get("business_discovery") or {}).get("media") or {}
            batch = m2.get("data") or []
            if not batch:
                break
            raw_posts.extend(batch)
            after = ((m2.get("paging") or {}).get("cursors") or {}).get("after")

        profile = {
            "username": bd.get("username") or clean_target,
            "name": bd.get("name") or clean_target,
            "biography": bd.get("biography") or "",
            "followers_count": _to_int(bd.get("followers_count")),
            "follows_count": _to_int(bd.get("follows_count")),
            "media_count": _to_int(bd.get("media_count")) or len(raw_posts),
            "website": bd.get("website") or "",
        }
        posts = [normalize_post_record(p, i) for i, p in enumerate(raw_posts[:max_posts])]
        return profile, posts

    def _fetch_own_stories(self, client: httpx.Client, ig_id: str) -> List[Dict[str, Any]]:
        try:
            sr = client.get(
                f"{self.GRAPH_BASE}/{ig_id}/stories",
                params={"fields": "id,caption,media_type,media_product_type,timestamp,permalink", "access_token": self.access_token},
            )
            if sr.status_code >= 400:
                return []
            stories: List[Dict[str, Any]] = []
            for idx, item in enumerate(sr.json().get("data") or []):
                item["media_type"] = "STORIES"
                norm = normalize_post_record(item, idx)
                norm.update(self._enrich_post_insights(client, norm["id"], "STORIES"))
                stories.append(norm)
            return stories
        except Exception:
            return []

    def _fetch_demographics(self, client: httpx.Client, ig_id: str) -> Dict[str, Any]:
        demo: Dict[str, Any] = {}
        for breakdown in ("age", "gender", "country", "city"):
            try:
                dr = client.get(
                    f"{self.GRAPH_BASE}/{ig_id}/insights",
                    params={
                        "metric": "follower_demographics",
                        "period": "lifetime",
                        "metric_type": "total_value",
                        "breakdown": breakdown,
                        "access_token": self.access_token,
                    },
                )
                if dr.status_code >= 400:
                    continue
                data_list = dr.json().get("data") or []
                if not data_list:
                    continue
                breakdowns = ((data_list[0].get("total_value") or {}).get("breakdowns") or [])
                if not breakdowns:
                    continue
                pairs = {}
                for res in breakdowns[0].get("results") or []:
                    dims = res.get("dimension_values") or []
                    if dims:
                        pairs[str(dims[0])] = _to_int(res.get("value"))
                if pairs:
                    demo[breakdown] = pairs
            except Exception:
                continue
        return demo

    def fetch_profile_and_posts(
        self,
        target_handle: Optional[str] = None,
        max_posts: int = 100,
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]], str]:
        """Fetch full profile and paginated posts via Graph API (own account or Business Discovery)."""
        bundle = self.fetch_full_account_snapshot(target_handle=target_handle, max_posts=max_posts)
        return bundle["profile"], bundle["posts"], bundle["data_source"]

    def fetch_full_account_snapshot(
        self,
        target_handle: Optional[str] = None,
        competitor_handles: Optional[List[str]] = None,
        max_posts: int = 100,
    ) -> Dict[str, Any]:
        """Fetch profile, feed posts, active Stories, audience demographics, and competitor snapshots."""
        clean_target = normalize_instagram_handle(target_handle)
        with httpx.Client(timeout=20.0) as client:
            ig_id = self._resolve_ig_user_id(client)
            own_prof_r = client.get(
                f"{self.GRAPH_BASE}/{ig_id}",
                params={
                    "fields": "id,username,name,biography,followers_count,follows_count,media_count,website,profile_picture_url",
                    "access_token": self.access_token,
                },
            )
            own_prof_r.raise_for_status()
            own_prof = own_prof_r.json()
            own_username = normalize_instagram_handle(own_prof.get("username"))

            if clean_target and clean_target != own_username:
                profile, posts = self._fetch_business_discovery_account(client, ig_id, clean_target, max_posts)
                data_source = "live_business_discovery"
                stories: List[Dict[str, Any]] = []
                demographics: Dict[str, Any] = {}
            else:
                raw_posts = []
                url: Optional[str] = f"{self.GRAPH_BASE}/{ig_id}/media"
                params: Optional[Dict[str, Any]] = {
                    "fields": "id,caption,media_type,media_product_type,timestamp,like_count,comments_count,permalink",
                    "limit": min(50, max_posts),
                    "access_token": self.access_token,
                }
                while url and len(raw_posts) < max_posts:
                    mr = client.get(url, params=params)
                    mr.raise_for_status()
                    mdata = mr.json()
                    batch = mdata.get("data") or []
                    if not batch:
                        break
                    raw_posts.extend(batch)
                    url = (mdata.get("paging") or {}).get("next")
                    params = None

                posts = []
                for i, rp in enumerate(raw_posts[:max_posts]):
                    norm = normalize_post_record(rp, i)
                    insights = self._enrich_post_insights(client, norm["id"], norm["media_type"])
                    norm.update({k: v for k, v in insights.items() if v})
                    posts.append(norm)

                stories = self._fetch_own_stories(client, ig_id)
                demographics = self._fetch_demographics(client, ig_id)
                profile = {
                    "username": own_prof.get("username") or clean_target or "instagram_account",
                    "name": own_prof.get("name") or own_prof.get("username") or "Instagram Page",
                    "biography": own_prof.get("biography") or "",
                    "followers_count": _to_int(own_prof.get("followers_count")),
                    "follows_count": _to_int(own_prof.get("follows_count")),
                    "media_count": _to_int(own_prof.get("media_count")) or len(posts),
                    "website": own_prof.get("website") or "",
                }
                data_source = "live_graph_api"

            competitors: List[Dict[str, Any]] = []
            for comp in (competitor_handles or [])[:5]:
                c_handle = normalize_instagram_handle(comp)
                if not c_handle or c_handle == normalize_instagram_handle(profile["username"]):
                    continue
                try:
                    c_prof, c_posts = self._fetch_business_discovery_account(client, ig_id, c_handle, min(50, max_posts))
                    competitors.append({"profile": c_prof, "posts": c_posts, "data_source": "live_business_discovery"})
                except Exception:
                    continue

            return {
                "profile": profile,
                "posts": posts,
                "stories": stories,
                "demographics": demographics,
                "competitors": competitors,
                "data_source": data_source,
            }
