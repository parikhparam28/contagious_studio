"""
src/platform/agents/instagram_audit.py - Full Instagram Page Intelligence & Audit Agent
Analyzes an Instagram profile, every post on the page, user goals/notes, and internal
Contagious workspace data (Brand DNA, Creative Studio hooks, Paid Ads ROAS, Landing Pages)
to synthesize a complete diagnostic report and actionable growth roadmap.
"""

from __future__ import annotations
from collections import Counter
from datetime import datetime, timedelta, timezone
import re
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

from src.platform.db import PlatformDatabase
from src.platform.integrations.instagram import (
    InstagramGraphClient,
    normalize_instagram_handle,
    parse_posts_input,
)
from src.platform.providers import GeminiProvider

PILLAR_KEYWORDS = {
    "UGC & Proof": ("review", "customer", "case study", "testimonial", "result", "before", "after", "tried", "switched", "real"),
    "Educational / How-To": ("how to", "step", "guide", "tip", "mistake", "why", "secret", "framework", "learn", "checklist", "3 ways", "5 things"),
    "Product & Offer": ("launch", "drop", "shop", "off", "%", "price", "bundle", "offer", "link in bio", "available", "order", "new"),
    "Founder & BTS": ("founder", "behind the scenes", "day in", "built", "story", "team", "studio", "honest", "journey"),
}

CTA_PATTERNS = (
    ("DM Keyword", re.compile(r"\b(dm|message)\b.{0,24}\b(us|me|word|comment)\b", re.IGNORECASE)),
    ("Link in Bio", re.compile(r"\b(link in bio|bio link|tap the link|check bio)\b", re.IGNORECASE)),
    ("Save / Share Prompt", re.compile(r"\b(save this|bookmark|share this|send this to)\b", re.IGNORECASE)),
    ("Comment Prompt", re.compile(r"\b(comment|drop a|let me know|which one|what do you think)\b", re.IGNORECASE)),
)


class InstagramAuditAgent:
    """Autonomous Instagram Intelligence Agent unifying post analytics + internal CMO data."""

    name = "instagram_audit_agent"

    def __init__(self, db: PlatformDatabase):
        self.db = db

    def analyze_page(
        self,
        workspace_id: str,
        handle: str = "",
        goal: str = "leads_and_sales",
        bio_override: Optional[str] = None,
        followers_override: Optional[int] = None,
        posts_raw: str = "",
        posts: Optional[List[Dict[str, Any]]] = None,
        internal_notes: str = "",
        include_internal_data: bool = True,
        max_posts: int = 100,
    ) -> Dict[str, Any]:
        t0 = time.time()
        clean_handle = normalize_instagram_handle(handle)
        internal_ctx = self._collect_internal_context(workspace_id) if include_internal_data else self._empty_internal_context(workspace_id)
        if not clean_handle:
            brand_slug = re.sub(r"[^a-z0-9_]", "", internal_ctx["brand_name"].lower().replace(" ", "_"))
            clean_handle = brand_slug or "brand_official"

        profile, normalized_posts, data_source, ingest_note = self._ingest_instagram_data(
            workspace_id=workspace_id,
            clean_handle=clean_handle,
            posts_raw=posts_raw,
            posts_list=posts,
            internal_ctx=internal_ctx,
            max_posts=max_posts,
        )

        if bio_override and bio_override.strip():
            profile["biography"] = bio_override.strip()
        if followers_override and int(followers_override) > 0:
            profile["followers_count"] = int(followers_override)

        followers = max(1, int(profile.get("followers_count") or 0) or self._estimate_followers_from_posts(normalized_posts))
        profile["followers_count"] = followers

        post_analyses = [
            self._analyze_single_post(p, idx, followers, internal_ctx)
            for idx, p in enumerate(normalized_posts)
        ]
        metrics_summary = self._summarize_metrics(profile, post_analyses)
        profile_audit = self._audit_profile(profile, internal_ctx, goal)
        internal_alignment = self._evaluate_internal_alignment(profile, post_analyses, metrics_summary, internal_ctx)
        recommendations = self._synthesize_recommendations(
            profile=profile,
            profile_audit=profile_audit,
            metrics_summary=metrics_summary,
            post_analyses=post_analyses,
            internal_alignment=internal_alignment,
            internal_ctx=internal_ctx,
            goal=goal,
            internal_notes=internal_notes,
        )

        overall_score = self._compute_overall_score(profile_audit, metrics_summary, internal_alignment)
        recommendations["scorecard"] = {
            "overall_score": overall_score,
            "grade": "A" if overall_score >= 85 else ("B" if overall_score >= 70 else ("C" if overall_score >= 55 else "D")),
            "profile_conversion_score": profile_audit["bio_score"],
            "content_engagement_score": metrics_summary["engagement_score"],
            "hook_cta_score": metrics_summary["hook_cta_score"],
            "internal_data_alignment_score": internal_alignment["alignment_score"],
        }

        report_markdown = self._render_markdown_report(
            profile=profile,
            data_source=data_source,
            ingest_note=ingest_note,
            goal=goal,
            internal_notes=internal_notes,
            scorecard=recommendations["scorecard"],
            profile_audit=profile_audit,
            metrics_summary=metrics_summary,
            post_analyses=post_analyses,
            internal_alignment=internal_alignment,
            recommendations=recommendations,
            internal_ctx=internal_ctx,
        )

        audit_record = self.db.save_instagram_audit(
            {
                "id": f"ig_{uuid.uuid4().hex[:10]}",
                "workspace_id": workspace_id,
                "handle": profile["username"],
                "data_source": data_source,
                "overall_score": overall_score,
                "post_count": len(post_analyses),
                "profile": {**profile, "audit": profile_audit},
                "metrics_summary": metrics_summary,
                "post_analyses": post_analyses,
                "internal_alignment": internal_alignment,
                "recommendations": recommendations,
                "report_markdown": report_markdown,
            }
        )

        duration_ms = int((time.time() - t0) * 1000)
        self.db.log_agent_run(
            workspace_id=workspace_id,
            agent_name=self.name,
            workflow_name="instagram_page_audit",
            status="completed",
            summary=(
                f"Audited @{profile['username']} across {len(post_analyses)} posts "
                f"({data_source}, score {overall_score}/100, avg ER {metrics_summary['avg_engagement_rate_pct']:.2f}%)."
            ),
            input_data={"handle": profile["username"], "goal": goal, "include_internal_data": include_internal_data},
            output_data={
                "audit_id": audit_record["id"],
                "overall_score": overall_score,
                "post_count": len(post_analyses),
                "data_source": data_source,
            },
            duration_ms=duration_ms,
        )
        return {**audit_record, "ingest_note": ingest_note}

    def _empty_internal_context(self, workspace_id: str) -> Dict[str, Any]:
        ws = self.db.get_workspace(workspace_id)["workspace"]
        return {
            "enabled": False,
            "brand_name": ws["name"],
            "tagline": "",
            "tone_of_voice": "",
            "domain_url": ws["domain_url"],
            "icps": [],
            "products": [],
            "banned_claims": [],
            "creatives": [],
            "top_hooks": [],
            "campaigns": [],
            "best_channel": None,
            "landing_pages": [],
            "outreach_campaigns": [],
            "summary_metrics": {"total_spend_usd": 0.0, "total_revenue_usd": 0.0, "blended_roas": 0.0},
        }

    def _collect_internal_context(self, workspace_id: str) -> Dict[str, Any]:
        ws_bundle = self.db.get_workspace(workspace_id)
        ws = ws_bundle["workspace"]
        kit = ws_bundle.get("brand_kit") or {}
        creatives = self.db.list_creatives(workspace_id)
        campaigns = self.db.list_campaigns(workspace_id)
        pages = self.db.list_landing_pages(workspace_id)
        outreach = self.db.list_outreach_campaigns(workspace_id)

        total_spend = sum(c.get("spend_cents", 0) for c in campaigns) / 100.0
        total_rev = sum(c.get("revenue_cents", 0) for c in campaigns) / 100.0
        blended_roas = round(total_rev / total_spend, 2) if total_spend > 0 else 0.0

        channel_perf: Dict[str, Dict[str, float]] = {}
        for c in campaigns:
            ch = c.get("channel", "unknown")
            bucket = channel_perf.setdefault(ch, {"spend": 0.0, "rev": 0.0, "conversions": 0.0})
            bucket["spend"] += c.get("spend_cents", 0) / 100.0
            bucket["rev"] += c.get("revenue_cents", 0) / 100.0
            bucket["conversions"] += c.get("conversions", 0)

        best_channel = None
        best_roas = -1.0
        for ch, vals in channel_perf.items():
            roas = (vals["rev"] / vals["spend"]) if vals["spend"] > 0 else 0.0
            if roas > best_roas:
                best_roas = roas
                best_channel = {"channel": ch, "roas": round(roas, 2), "spend_usd": round(vals["spend"], 2)}

        sorted_creatives = sorted(creatives, key=lambda x: x.get("qa_score", 0), reverse=True)
        top_hooks = [c.get("hook_text") for c in sorted_creatives if c.get("hook_text")][:5]

        return {
            "enabled": True,
            "brand_name": kit.get("brand_name") or ws["name"],
            "tagline": kit.get("tagline") or "",
            "tone_of_voice": kit.get("tone_of_voice") or "Direct, authentic, benefit-led",
            "domain_url": ws["domain_url"],
            "icps": kit.get("icps") or [],
            "products": kit.get("products") or [],
            "banned_claims": kit.get("banned_claims") or [],
            "creatives": creatives,
            "top_hooks": top_hooks,
            "campaigns": campaigns,
            "best_channel": best_channel,
            "landing_pages": pages,
            "outreach_campaigns": outreach,
            "summary_metrics": {
                "total_spend_usd": round(total_spend, 2),
                "total_revenue_usd": round(total_rev, 2),
                "blended_roas": blended_roas,
                "creatives_count": len(creatives),
                "landing_pages_count": len(pages),
                "outreach_count": len(outreach),
            },
        }

    def _ingest_instagram_data(
        self,
        workspace_id: str,
        clean_handle: str,
        posts_raw: str,
        posts_list: Optional[List[Dict[str, Any]]],
        internal_ctx: Dict[str, Any],
        max_posts: int,
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]], str, str]:
        # 1. Explicit user-supplied posts (JSON / CSV / structured list) always take precedence if provided
        parsed_user_posts = parse_posts_input(posts_raw=posts_raw, posts_list=posts_list)
        if parsed_user_posts:
            profile = {
                "username": clean_handle,
                "name": internal_ctx["brand_name"],
                "biography": f"{internal_ctx['brand_name']} — {internal_ctx['tagline']}".strip(" —"),
                "followers_count": 0,
                "follows_count": 0,
                "media_count": len(parsed_user_posts),
                "website": internal_ctx["domain_url"],
            }
            return (
                profile,
                parsed_user_posts[:max_posts],
                "user_post_export",
                f"Analyzed {len(parsed_user_posts[:max_posts])} posts provided directly via user CSV/JSON input.",
            )

        # 2. Live Meta / Instagram Graph API when connected
        ig_client = InstagramGraphClient.from_workspace(self.db, workspace_id)
        if ig_client:
            try:
                profile, live_posts, mode = ig_client.fetch_profile_and_posts(target_handle=clean_handle, max_posts=max_posts)
                if live_posts:
                    return (
                        profile,
                        live_posts,
                        mode,
                        f"Fetched {len(live_posts)} live posts directly from Instagram Graph API ({mode}).",
                    )
            except Exception as exc:
                note = f"Instagram Graph API call returned '{exc}'; generated workspace-derived audit baseline instead."
                profile, bench_posts = self._build_workspace_benchmark_posts(clean_handle, internal_ctx)
                return profile, bench_posts, "internal_workspace_benchmark", note

        # 3. Workspace-derived benchmark baseline (clearly labeled; never pretends to be scraped IG data)
        profile, bench_posts = self._build_workspace_benchmark_posts(clean_handle, internal_ctx)
        note = (
            "No live Instagram Graph API token or CSV/JSON post export was supplied, so this report analyzes "
            "a workspace-calibrated baseline built from your Brand DNA, Creative Studio assets, and paid ad signals. "
            "Connect Meta/Instagram in Setup or paste/upload your post CSV/JSON for live account scoring."
        )
        return profile, bench_posts, "internal_workspace_benchmark", note

    def _build_workspace_benchmark_posts(
        self,
        handle: str,
        internal_ctx: Dict[str, Any],
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        brand = internal_ctx["brand_name"]
        tagline = internal_ctx["tagline"] or f"Upgrade your workflow with {brand}"
        creatives = internal_ctx.get("creatives") or []
        now = datetime.now(timezone.utc)

        seed_posts: List[Dict[str, Any]] = []
        # Turn workspace creatives into organic benchmark posts if available
        for i, c in enumerate(creatives[:4]):
            days_ago = (i + 1) * 3
            mtype = "REELS" if "video" in c.get("format", "") or "spot" in c.get("format", "") else "IMAGE"
            seed_posts.append(
                {
                    "id": f"bench_{c.get('id', i)}",
                    "caption": f"{c.get('hook_text', tagline)}\n\n{c.get('body_script', '')}\n\n{c.get('cta_text', 'Link in bio.')} #{brand.lower().replace(' ', '')} #growth",
                    "media_type": mtype,
                    "like_count": 140 + (c.get("qa_score", 80) * 2) if mtype == "REELS" else 65,
                    "comments_count": 22 if mtype == "REELS" else 6,
                    "saved": 38 if mtype == "REELS" else 9,
                    "shares": 19 if mtype == "REELS" else 3,
                    "reach": 3200 if mtype == "REELS" else 980,
                    "timestamp": (now - timedelta(days=days_ago)).isoformat(),
                    "permalink": f"https://instagram.com/{handle}",
                }
            )

        # Pad up to 8 diverse posts across Reels, Carousels, and Static Images
        defaults = [
            (
                f"3 mistakes teams make before switching to {brand}\n\nMost teams waste hours on fragmented tools. Save this checklist so you avoid all three.\n\nComment 'CHECKLIST' and we'll DM the full guide. #marketing #growth #{brand.lower().replace(' ', '')}",
                "CAROUSEL_ALBUM",
                290, 34, 86, 27, 4600, 2,
            ),
            (
                f"Behind the scenes building {brand}: why we obsessed over faster onboarding and real results.\n\nWhat feature should we ship next?",
                "REELS",
                215, 29, 41, 18, 3800, 6,
            ),
            (
                f"New offer live now — {tagline}. Shop today.",
                "IMAGE",
                28, 1, 2, 0, 520, 11,
            ),
            (
                f"Real customer result: how one partner cut acquisition waste by 31% in 14 days with {brand}.\n\nTap the link in bio to see the full breakdown. #casestudy #b2b #ugc",
                "CAROUSEL_ALBUM",
                245, 24, 62, 16, 3900, 15,
            ),
            (
                f"Happy Monday from the {brand} studio!",
                "IMAGE",
                19, 0, 0, 0, 390, 20,
            ),
        ]
        for j, (cap, mtype, lk, cm, sv, sh, rch, days_ago) in enumerate(defaults):
            if len(seed_posts) >= 8:
                break
            seed_posts.append(
                {
                    "id": f"bench_def_{j + 1}",
                    "caption": cap,
                    "media_type": mtype,
                    "like_count": lk,
                    "comments_count": cm,
                    "saved": sv,
                    "shares": sh,
                    "reach": rch,
                    "timestamp": (now - timedelta(days=days_ago)).isoformat(),
                    "permalink": f"https://instagram.com/{handle}",
                }
            )

        profile = {
            "username": handle,
            "name": brand,
            "biography": f"{brand} | {tagline}",
            "followers_count": 2400,
            "follows_count": 180,
            "media_count": len(seed_posts),
            "website": internal_ctx["domain_url"],
        }
        return profile, seed_posts

    @staticmethod
    def _estimate_followers_from_posts(posts: List[Dict[str, Any]]) -> int:
        if not posts:
            return 1000
        avg_eng = sum(p["like_count"] + p["comments_count"] for p in posts) / max(1, len(posts))
        return max(500, int(round(avg_eng * 28)))

    def _classify_pillar(self, caption: str) -> str:
        low = (caption or "").lower()
        for pillar, keywords in PILLAR_KEYWORDS.items():
            if any(k in low for k in keywords):
                return pillar
        return "Community / General"

    def _detect_cta(self, caption: str) -> str:
        for label, pat in CTA_PATTERNS:
            if pat.search(caption or ""):
                return label
        return "None"

    def _score_hook(self, caption: str) -> int:
        first_line = (caption or "").splitlines()[0][:125].strip() if caption else ""
        if not first_line:
            return 15
        score = 45
        if len(first_line) >= 25:
            score += 12
        if any(ch.isdigit() for ch in first_line):
            score += 15
        if "?" in first_line:
            score += 12
        if any(w in first_line.lower() for w in ("mistake", "stop", "secret", "how", "why", "truth", "behind", "result", "cut", "fast")):
            score += 16
        if any(w in first_line.lower() for w in ("happy monday", "check this out", "new post")):
            score -= 18
        return max(10, min(100, score))

    def _analyze_single_post(
        self,
        post: Dict[str, Any],
        idx: int,
        followers: int,
        internal_ctx: Dict[str, Any],
    ) -> Dict[str, Any]:
        caption = post.get("caption") or ""
        likes = int(post.get("like_count", 0))
        comments = int(post.get("comments_count", 0))
        saves = int(post.get("saved", 0))
        shares = int(post.get("shares", 0))
        reach = int(post.get("reach", 0))
        total_interactions = likes + comments + saves + shares
        denom = reach if reach > 0 else followers
        er_pct = round((total_interactions / max(1, denom)) * 100.0, 2)
        weighted_score = likes + (comments * 2) + (saves * 3) + (shares * 3)

        hook_line = caption.splitlines()[0][:110] if caption.strip() else "(No caption)"
        hook_score = self._score_hook(caption)
        pillar = self._classify_pillar(caption)
        cta_type = self._detect_cta(caption)
        hashtags = re.findall(r"#[A-Za-z0-9_]+", caption)
        hashtag_count = len(hashtags)

        # Compliance check against Brand DNA banned claims
        banned_hits = [
            b for b in internal_ctx.get("banned_claims", [])
            if b and b.lower() in caption.lower()
        ]
        icp_terms = [
            (icp.get("name") or "").split()[0].lower()
            for icp in internal_ctx.get("icps", [])
            if icp.get("name")
        ]
        icp_aligned = bool(
            internal_ctx["brand_name"].lower() in caption.lower()
            or any(t in caption.lower() for t in icp_terms)
            or pillar in ("UGC & Proof", "Educational / How-To", "Product & Offer")
        )

        # Concrete per-post diagnosis & recommendation
        notes: List[str] = []
        if hook_score < 60:
            notes.append("Weak opening line before '...more' fold; rewrite with a clear pain point or number.")
        if cta_type == "None":
            notes.append("Missing CTA—add a DM keyword or save prompt to drive profile clicks & leads.")
        if hashtag_count == 0:
            notes.append("Add 3-5 niche search keywords/hashtags for Instagram Explore SEO.")
        elif hashtag_count > 15:
            notes.append(f"Too many hashtags ({hashtag_count}); trim to 4-7 high-intent tags.")
        if banned_hits:
            notes.append(f"Compliance warning: contains banned claim(s) {banned_hits} — edit before boosting as Meta Ad.")
        if post["media_type"] == "IMAGE" and weighted_score < 120:
            notes.append("Static image underperformed—repackage into a 5-slide Carousel or 15s Reel.")

        tier = "Top Winner" if (er_pct >= 4.0 or weighted_score >= 300) else ("Solid" if (er_pct >= 1.8 or weighted_score >= 120) else "Underperformer")
        if tier == "Top Winner" and not banned_hits:
            notes.insert(0, "High-intent winner—repurpose as a Meta Ads paid creative + pin to profile.")

        return {
            "index": idx + 1,
            "id": post["id"],
            "timestamp": post.get("timestamp", ""),
            "media_type": post["media_type"],
            "hook_preview": hook_line,
            "caption_length": len(caption),
            "pillar": pillar,
            "cta_type": cta_type,
            "hashtag_count": hashtag_count,
            "hook_score": hook_score,
            "like_count": likes,
            "comments_count": comments,
            "saved": saves,
            "shares": shares,
            "reach": reach,
            "total_interactions": total_interactions,
            "engagement_rate_pct": er_pct,
            "weighted_score": weighted_score,
            "icp_aligned": icp_aligned,
            "compliance_ok": not bool(banned_hits),
            "tier": tier,
            "recommendation": " ".join(notes[:2]) if notes else "Strong post structure; replicate hook format.",
            "permalink": post.get("permalink", ""),
        }

    def _summarize_metrics(self, profile: Dict[str, Any], analyses: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not analyses:
            return {
                "post_count": 0,
                "avg_engagement_rate_pct": 0.0,
                "avg_likes": 0.0,
                "avg_comments": 0.0,
                "avg_saves": 0.0,
                "avg_hook_score": 0,
                "cta_coverage_pct": 0.0,
                "format_breakdown": {},
                "pillar_breakdown": {},
                "best_format": "REELS",
                "worst_format": "IMAGE",
                "posts_per_week": 0.0,
                "best_posting_days": [],
                "engagement_score": 40,
                "hook_cta_score": 40,
            }

        n = len(analyses)
        avg_er = round(sum(p["engagement_rate_pct"] for p in analyses) / n, 2)
        avg_likes = round(sum(p["like_count"] for p in analyses) / n, 1)
        avg_comments = round(sum(p["comments_count"] for p in analyses) / n, 1)
        avg_saves = round(sum(p["saved"] for p in analyses) / n, 1)
        avg_hook = round(sum(p["hook_score"] for p in analyses) / n)
        cta_pct = round((sum(1 for p in analyses if p["cta_type"] != "None") / n) * 100.0, 1)

        fmt_groups: Dict[str, List[Dict[str, Any]]] = {}
        pillar_groups: Dict[str, List[Dict[str, Any]]] = {}
        day_scores: Dict[str, List[float]] = {}
        parsed_dates: List[datetime] = []

        for p in analyses:
            fmt_groups.setdefault(p["media_type"], []).append(p)
            pillar_groups.setdefault(p["pillar"], []).append(p)
            ts = p.get("timestamp") or ""
            if ts:
                try:
                    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                    parsed_dates.append(dt)
                    day_scores.setdefault(dt.strftime("%A"), []).append(p["engagement_rate_pct"])
                except Exception:
                    pass

        format_breakdown = {
            fmt: {
                "count": len(items),
                "avg_er_pct": round(sum(x["engagement_rate_pct"] for x in items) / len(items), 2),
                "avg_weighted_score": round(sum(x["weighted_score"] for x in items) / len(items), 1),
            }
            for fmt, items in fmt_groups.items()
        }
        pillar_breakdown = {
            pil: {
                "count": len(items),
                "avg_er_pct": round(sum(x["engagement_rate_pct"] for x in items) / len(items), 2),
            }
            for pil, items in pillar_groups.items()
        }

        best_fmt = max(format_breakdown.items(), key=lambda kv: kv[1]["avg_weighted_score"])[0]
        worst_fmt = min(format_breakdown.items(), key=lambda kv: kv[1]["avg_weighted_score"])[0]

        posts_per_week = 0.0
        if len(parsed_dates) >= 2:
            span_days = max(1.0, (max(parsed_dates) - min(parsed_dates)).total_seconds() / 86400.0)
            posts_per_week = round((len(parsed_dates) / span_days) * 7.0, 1)
        elif n > 0:
            posts_per_week = float(n)

        best_days = [
            d for d, _ in sorted(
                ((k, sum(v) / len(v)) for k, v in day_scores.items()),
                key=lambda kv: kv[1],
                reverse=True,
            )[:3]
        ]

        eng_score = min(100, max(25, int(round(30 + avg_er * 11))))
        hook_cta_score = min(100, max(20, int(round(avg_hook * 0.65 + cta_pct * 0.35))))

        top_posts = sorted(analyses, key=lambda x: x["weighted_score"], reverse=True)[:3]
        weak_posts = sorted(analyses, key=lambda x: x["weighted_score"])[:3]

        return {
            "post_count": n,
            "avg_engagement_rate_pct": avg_er,
            "avg_likes": avg_likes,
            "avg_comments": avg_comments,
            "avg_saves": avg_saves,
            "avg_hook_score": avg_hook,
            "cta_coverage_pct": cta_pct,
            "format_breakdown": format_breakdown,
            "pillar_breakdown": pillar_breakdown,
            "best_format": best_fmt,
            "worst_format": worst_fmt,
            "posts_per_week": posts_per_week,
            "best_posting_days": best_days,
            "top_posts": top_posts,
            "weak_posts": weak_posts,
            "engagement_score": eng_score,
            "hook_cta_score": hook_cta_score,
        }

    def _audit_profile(self, profile: Dict[str, Any], internal_ctx: Dict[str, Any], goal: str) -> Dict[str, Any]:
        bio = (profile.get("biography") or "").strip()
        website = (profile.get("website") or "").strip()
        pages = internal_ctx.get("landing_pages") or []
        gaps: List[str] = []
        score = 50

        if len(bio) >= 35:
            score += 15
        else:
            gaps.append("Bio is too short to communicate clear who-you-help value in under 3 seconds.")

        if website:
            score += 15
            if pages and not any((pg.get("slug") or "") in website for pg in pages):
                gaps.append("Profile link points to root domain instead of a tracked Contagious CAPI landing page.")
                score -= 5
        else:
            gaps.append("Missing external website / Link-in-Bio funnel URL.")

        if any(w in bio.lower() for w in ("dm", "shop", "try", "book", "get", "start", "free", "click")):
            score += 12
        else:
            gaps.append(f"Bio lacks a conversion CTA tailored to your goal ({goal.replace('_', ' ')}).")

        if internal_ctx.get("brand_name", "").lower() in (profile.get("name") or "").lower() or bio:
            score += 8

        return {
            "bio_score": max(15, min(100, score)),
            "has_website_link": bool(website),
            "bio_length": len(bio),
            "gaps": gaps,
        }

    def _evaluate_internal_alignment(
        self,
        profile: Dict[str, Any],
        analyses: List[Dict[str, Any]],
        metrics_summary: Dict[str, Any],
        internal_ctx: Dict[str, Any],
    ) -> Dict[str, Any]:
        if not internal_ctx.get("enabled"):
            return {
                "alignment_score": 50,
                "unused_creative_hooks": [],
                "landing_page_gap": "Internal workspace telemetry disabled for this run.",
                "paid_social_synergy": "Enable internal data integration to link paid ROAS with organic IG posts.",
                "compliance_violations": 0,
            }

        all_captions = " ".join((p.get("hook_preview") or "") for p in analyses).lower()
        top_hooks = internal_ctx.get("top_hooks") or []
        unused_hooks = [
            h for h in top_hooks
            if h and h[:20].lower() not in all_captions
        ]

        pages = internal_ctx.get("landing_pages") or []
        website = (profile.get("website") or "").lower()
        if pages and not any((pg.get("slug") or "") in website for pg in pages):
            landing_gap = f"Published CAPI page '{pages[0].get('live_url')}' exists internally but isn't connected as your IG bio link."
        elif not pages:
            landing_gap = "No Contagious CAPI landing page is published yet to capture high-intent Instagram bio clicks."
        else:
            landing_gap = "Instagram bio link is aligned with your tracked Contagious landing page."

        best_ch = internal_ctx.get("best_channel")
        if best_ch:
            synergy = (
                f"Internal best paid channel is {best_ch['channel']} at {best_ch['roas']:.2f}x ROAS "
                f"(${best_ch['spend_usd']:.0f} spend); your highest-ER organic format is {metrics_summary['best_format']}."
            )
        else:
            synergy = f"No live paid ad telemetry yet; launch top {metrics_summary['best_format']} posts as Meta Ads experiments."

        violations = sum(1 for p in analyses if not p["compliance_ok"])
        icp_ratio = sum(1 for p in analyses if p["icp_aligned"]) / max(1, len(analyses))
        score = int(round(45 + icp_ratio * 35 - min(20, len(unused_hooks) * 5) - (10 if violations else 0) + (15 if pages else 0)))

        return {
            "alignment_score": max(15, min(100, score)),
            "unused_creative_hooks": unused_hooks[:3],
            "landing_page_gap": landing_gap,
            "paid_social_synergy": synergy,
            "compliance_violations": violations,
            "icp_alignment_pct": round(icp_ratio * 100.0, 1),
        }

    def _synthesize_recommendations(
        self,
        profile: Dict[str, Any],
        profile_audit: Dict[str, Any],
        metrics_summary: Dict[str, Any],
        post_analyses: List[Dict[str, Any]],
        internal_alignment: Dict[str, Any],
        internal_ctx: Dict[str, Any],
        goal: str,
        internal_notes: str,
    ) -> Dict[str, Any]:
        brand = internal_ctx["brand_name"]
        icp_name = internal_ctx["icps"][0]["name"] if internal_ctx.get("icps") else "growth-focused buyers"
        tagline = internal_ctx.get("tagline") or f"Helping {icp_name} scale faster"
        best_fmt = metrics_summary["best_format"]
        worst_fmt = metrics_summary["worst_format"]
        pages = internal_ctx.get("landing_pages") or []
        target_link = pages[0].get("live_url") if pages else internal_ctx["domain_url"]
        top_hooks = internal_ctx.get("top_hooks") or []

        fallback_bio = (
            f"{brand} | {tagline}\n"
            f"Built for {icp_name}\n"
            f"DM 'START' or tap below -> {target_link}"
        )

        # Optionally enhance recommendations with live Gemini when API key exists
        if GeminiProvider.is_configured():
            compact_posts = [
                {
                    "type": p["media_type"],
                    "pillar": p["pillar"],
                    "hook": p["hook_preview"][:80],
                    "er_pct": p["engagement_rate_pct"],
                    "likes": p["like_count"],
                    "comments": p["comments_count"],
                    "saves": p["saved"],
                    "cta": p["cta_type"],
                }
                for p in post_analyses[:15]
            ]
            prompt = (
                f"Audit Instagram @{profile['username']} (goal={goal}, followers={profile['followers_count']}).\n"
                f"Current Bio: {profile.get('biography')}\n"
                f"Internal Brand Kit: {brand} | Tagline: {tagline} | Top Creative Hooks: {top_hooks[:3]}\n"
                f"Internal Telemetry Note: {internal_alignment['paid_social_synergy']} | {internal_alignment['landing_page_gap']}\n"
                f"User Notes: {internal_notes}\n"
                f"Posts Sample: {compact_posts}\n\n"
                "Return strict JSON with keys:\n"
                "- executive_summary (string, 2-3 crisp sentences)\n"
                "- suggested_bio (string, max 150 chars with line breaks & CTA)\n"
                "- priority_actions (list of 5 objects {priority: 'P0'|'P1'|'P2', area, recommendation, expected_impact})\n"
                "- next_7_posts (list of 7 objects {day, format, pillar, hook, cta})"
            )
            llm_res, _ = GeminiProvider.generate_json(
                prompt=prompt,
                system_instruction="You are an elite Instagram Growth Strategist & Autonomous AI CMO.",
            )
            if isinstance(llm_res, dict) and isinstance(llm_res.get("priority_actions"), list):
                return {
                    "executive_summary": str(llm_res.get("executive_summary") or ""),
                    "suggested_bio": str(llm_res.get("suggested_bio") or fallback_bio),
                    "priority_actions": llm_res["priority_actions"][:6],
                    "next_7_posts": llm_res.get("next_7_posts") or self._default_next_7_posts(brand, icp_name, best_fmt, top_hooks),
                    "amplification_plan": self._build_amplification_plan(post_analyses, internal_ctx),
                }

        unused = internal_alignment.get("unused_creative_hooks") or []
        cta_cov = metrics_summary["cta_coverage_pct"]
        exec_summary = (
            f"@{profile['username']} was audited across {metrics_summary['post_count']} posts "
            f"(avg engagement {metrics_summary['avg_engagement_rate_pct']:.2f}%, {metrics_summary['posts_per_week']} posts/week). "
            f"{best_fmt} clearly outperforms {worst_fmt}, while {100 - cta_cov:.0f}% of audited posts miss an explicit conversion CTA "
            f"and {len(unused)} proven Creative Studio hooks remain untested organically."
        )

        actions = [
            {
                "priority": "P0",
                "area": "Profile & Funnel Conversion",
                "recommendation": f"Update bio CTA and point profile URL directly to tracked funnel ({target_link}).",
                "expected_impact": "+25-40% bio-to-landing-page conversion attribution",
            },
            {
                "priority": "P0",
                "area": "Format Allocation",
                "recommendation": f"Shift 70% of weekly calendar to {best_fmt} & save-worthy Carousels; phase down low-reach {worst_fmt} filler posts.",
                "expected_impact": "+1.8x average non-follower reach & saves",
            },
            {
                "priority": "P1",
                "area": "Hook & First-Line Retention",
                "recommendation": f"Avg hook score is {metrics_summary['avg_hook_score']}/100. Deploy internal winning hook(s): '{unused[0]}'" if unused else "Rewrite first 125 chars with specific numbers, pain points, or contrarian claims.",
                "expected_impact": "+30% '...more' caption expansion & 3-second Reel hold rate",
            },
            {
                "priority": "P1",
                "area": "Lead Capture & DM Automation",
                "recommendation": f"Only {cta_cov:.0f}% of posts include a CTA. Add DM keyword triggers ('DM START') or save prompts on every post.",
                "expected_impact": "2-3x inbound profile DMs and warm email opt-ins",
            },
            {
                "priority": "P2",
                "area": "Paid & Organic Cross-Pollination",
                "recommendation": internal_alignment["paid_social_synergy"],
                "expected_impact": "Lower blended CAC by whitelisting top organic posts in Meta Ads",
            },
        ]

        return {
            "executive_summary": exec_summary,
            "suggested_bio": fallback_bio,
            "priority_actions": actions,
            "next_7_posts": self._default_next_7_posts(brand, icp_name, best_fmt, top_hooks),
            "amplification_plan": self._build_amplification_plan(post_analyses, internal_ctx),
        }

    def _default_next_7_posts(
        self,
        brand: str,
        icp_name: str,
        best_fmt: str,
        top_hooks: List[str],
    ) -> List[Dict[str, str]]:
        h1 = top_hooks[0] if top_hooks else f"3 silent bottlenecks slowing down {icp_name} (and the 10-min fix)"
        h2 = top_hooks[1] if len(top_hooks) > 1 else f"How a real partner cut wasted spend using {brand}"
        return [
            {"day": "Day 1", "format": best_fmt, "pillar": "Hook & Problem", "hook": h1, "cta": "Comment 'GUIDE' for the checklist"},
            {"day": "Day 3", "format": "CAROUSEL_ALBUM", "pillar": "Educational / How-To", "hook": f"Step-by-step teardown: what high-converting {icp_name} do differently", "cta": "Save this post for your next audit"},
            {"day": "Day 5", "format": "REELS", "pillar": "UGC & Proof", "hook": h2, "cta": "Tap link in bio to see the live demo"},
            {"day": "Day 7", "format": "CAROUSEL_ALBUM", "pillar": "Objection Busting", "hook": f"Don't buy {brand} until you check these 4 numbers first", "cta": "DM 'COMPARE' with questions"},
            {"day": "Day 9", "format": "REELS", "pillar": "Founder & BTS", "hook": f"Behind the scenes inside {brand}: why we rebuilt onboarding around speed", "cta": "Follow + comment your biggest blocker"},
            {"day": "Day 11", "format": best_fmt, "pillar": "Product & Offer", "hook": f"What happens in your first 7 days with {brand}", "cta": "Click link in bio to start"},
            {"day": "Day 13", "format": "CAROUSEL_ALBUM", "pillar": "UGC & Proof", "hook": "Before vs After: 14-day benchmark breakdown", "cta": "Share with a teammate"},
        ]

    def _build_amplification_plan(self, analyses: List[Dict[str, Any]], internal_ctx: Dict[str, Any]) -> List[Dict[str, Any]]:
        winners = [p for p in sorted(analyses, key=lambda x: x["weighted_score"], reverse=True) if p["compliance_ok"]][:3]
        return [
            {
                "post_id": p["id"],
                "media_type": p["media_type"],
                "hook_preview": p["hook_preview"],
                "engagement_rate_pct": p["engagement_rate_pct"],
                "recommended_action": f"Boost in Meta Ads ($25-$50/day test) targeting {internal_ctx['icps'][0]['name'] if internal_ctx.get('icps') else 'lookalike buyers'}",
            }
            for p in winners
        ]

    def _compute_overall_score(
        self,
        profile_audit: Dict[str, Any],
        metrics_summary: Dict[str, Any],
        internal_alignment: Dict[str, Any],
    ) -> int:
        raw = (
            profile_audit["bio_score"] * 0.22
            + metrics_summary["engagement_score"] * 0.34
            + metrics_summary["hook_cta_score"] * 0.24
            + internal_alignment["alignment_score"] * 0.20
        )
        return max(10, min(100, int(round(raw))))

    def _render_markdown_report(
        self,
        *,
        profile: Dict[str, Any],
        data_source: str,
        ingest_note: str,
        goal: str,
        internal_notes: str,
        scorecard: Dict[str, Any],
        profile_audit: Dict[str, Any],
        metrics_summary: Dict[str, Any],
        post_analyses: List[Dict[str, Any]],
        internal_alignment: Dict[str, Any],
        recommendations: Dict[str, Any],
        internal_ctx: Dict[str, Any],
    ) -> str:
        lines = [
            f"# Instagram Page Intelligence Report: @{profile['username']}",
            "",
            f"- **Brand Workspace:** {internal_ctx['brand_name']}",
            f"- **Primary Goal:** {goal.replace('_', ' ').title()}",
            f"- **Data Source:** `{data_source}`",
            f"- **Followers:** {profile['followers_count']:,} | **Posts Analyzed:** {metrics_summary['post_count']} | **Cadence:** {metrics_summary['posts_per_week']}/week",
            f"- **Overall Score:** **{scorecard['overall_score']}/100 (Grade {scorecard['grade']})**",
            "",
            f"> {ingest_note}",
            "",
            "## 1. Executive Summary",
            recommendations.get("executive_summary", ""),
            "",
            "### Scorecard Breakdown",
            f"- **Profile & Bio Conversion:** {scorecard['profile_conversion_score']}/100",
            f"- **Content Engagement:** {scorecard['content_engagement_score']}/100 (Avg ER: {metrics_summary['avg_engagement_rate_pct']:.2f}%)",
            f"- **Hook & CTA Strength:** {scorecard['hook_cta_score']}/100 (CTA coverage: {metrics_summary['cta_coverage_pct']:.1f}%)",
            f"- **Internal Data Alignment:** {scorecard['internal_data_alignment_score']}/100",
            "",
            "## 2. Profile & Bio Audit",
            f"- **Current Bio:** {profile.get('biography') or '(Empty)'}",
            f"- **Current Link:** {profile.get('website') or '(None)'}",
        ]
        if profile_audit.get("gaps"):
            lines.append("- **Identified Bio Gaps:**")
            for g in profile_audit["gaps"]:
                lines.append(f"  - {g}")
        lines += [
            "",
            "### Recommended Bio Rewrite",
            "```text",
            recommendations.get("suggested_bio", ""),
            "```",
            "",
            "## 3. Format & Content Pillar Performance",
            f"- **Top Format:** {metrics_summary['best_format']} | **Weakest Format:** {metrics_summary['worst_format']}",
            f"- **Best Performing Days:** {', '.join(metrics_summary['best_posting_days']) or 'Insufficient date range'}",
            "",
            "| Format | Posts | Avg ER % | Avg Weighted Score |",
            "|---|---:|---:|---:|",
        ]
        for fmt, stats in metrics_summary.get("format_breakdown", {}).items():
            lines.append(f"| {fmt} | {stats['count']} | {stats['avg_er_pct']:.2f}% | {stats['avg_weighted_score']} |")

        lines += [
            "",
            "| Content Pillar | Posts | Avg ER % |",
            "|---|---:|---:|",
        ]
        for pil, stats in metrics_summary.get("pillar_breakdown", {}).items():
            lines.append(f"| {pil} | {stats['count']} | {stats['avg_er_pct']:.2f}% |")

        lines += [
            "",
            "## 4. Internal Contagious Data Alignment",
            f"- **Paid & Channel Synergy:** {internal_alignment['paid_social_synergy']}",
            f"- **Funnel & CAPI Link Audit:** {internal_alignment['landing_page_gap']}",
            f"- **ICP Messaging Alignment:** {internal_alignment.get('icp_alignment_pct', 0)}% of audited posts match target ICP/offers",
        ]
        if internal_notes:
            lines.append(f"- **User Context Included:** {internal_notes}")
        if internal_alignment.get("unused_creative_hooks"):
            lines.append("- **Winning Creative Studio Hooks Untested on Instagram:**")
            for hk in internal_alignment["unused_creative_hooks"]:
                lines.append(f"  - \"{hk}\"")

        lines += [
            "",
            "## 5. Priority Recommendations",
        ]
        for act in recommendations.get("priority_actions", []):
            lines.append(
                f"- **[{act.get('priority', 'P1')}] {act.get('area', '')}:** {act.get('recommendation', '')} *(Impact: {act.get('expected_impact', '')})*"
            )

        lines += [
            "",
            "## 6. Next 7-Post Content Plan",
            "| Slot | Format | Pillar | Hook | CTA |",
            "|---|---|---|---|---|",
        ]
        for row in recommendations.get("next_7_posts", []):
            lines.append(
                f"| {row.get('day', '')} | {row.get('format', '')} | {row.get('pillar', '')} | {str(row.get('hook', '')).replace('|', '/')} | {row.get('cta', '')} |"
            )

        lines += [
            "",
            f"## 7. Full Post-by-Post Audit ({len(post_analyses)} Posts)",
            "| # | Format | Pillar | Likes | Comments | Saves | ER % | Hook Score | Tier | Recommendation |",
            "|---:|---|---|---:|---:|---:|---:|---:|---|---|",
        ]
        for p in post_analyses:
            lines.append(
                f"| {p['index']} | {p['media_type']} | {p['pillar']} | {p['like_count']} | {p['comments_count']} | {p['saved']} | "
                f"{p['engagement_rate_pct']:.2f}% | {p['hook_score']} | {p['tier']} | {p['recommendation'].replace('|', '/')} |"
            )
        return "\n".join(lines)
