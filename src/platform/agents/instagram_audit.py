"""
src/platform/agents/instagram_audit.py - Socialinsider-Grade Instagram Intelligence & CMO Action Agent
Combines full Instagram page/post/Story/competitor analytics, best-time heatmap, hashtag SEO,
sentiment & AI content pillars, and internal Contagious telemetry into interactive reports & exports.
"""

from __future__ import annotations
import csv
from datetime import datetime, timedelta, timezone
import io
import re
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

from src.platform.db import PlatformDatabase
from src.platform.integrations.instagram import (
    InstagramGraphClient,
    normalize_instagram_handle,
    parse_custom_pillars,
    parse_posts_input,
)
from src.platform.providers import GeminiProvider

PILLAR_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "UGC & Proof": ("review", "customer", "case study", "testimonial", "result", "before", "after", "tried", "switched", "real"),
    "Educational / How-To": ("how to", "step", "guide", "tip", "mistake", "why", "secret", "framework", "learn", "checklist", "ways", "things"),
    "Product & Offer": ("launch", "drop", "shop", "off", "%", "price", "bundle", "offer", "link in bio", "available", "order", "new"),
    "Founder & BTS": ("founder", "behind the scenes", "day in", "built", "story", "team", "studio", "honest", "journey"),
}

CTA_PATTERNS = (
    ("DM Keyword", re.compile(r"\b(dm|message)\b.{0,24}\b(us|me|word|comment|start)\b", re.IGNORECASE)),
    ("Link in Bio", re.compile(r"\b(link in bio|bio link|tap the link|check bio)\b", re.IGNORECASE)),
    ("Save / Share Prompt", re.compile(r"\b(save this|bookmark|share this|send this to)\b", re.IGNORECASE)),
    ("Comment Prompt", re.compile(r"\b(comment|drop a|let me know|which one|what do you think)\b", re.IGNORECASE)),
)

INDUSTRY_FORMAT_BENCHMARKS = {
    "REELS": {"industry_er_pct": 0.50, "note": "Top reach driver for <50K accounts; 30-60s duration peaks reach."},
    "CAROUSEL_ALBUM": {"industry_er_pct": 0.55, "note": "Highest overall engagement & save resilience across formats."},
    "IMAGE": {"industry_er_pct": 0.40, "note": "Lowest organic reach; best reserved for high-contrast offers or quotes."},
    "STORIES": {"industry_er_pct": 1.80, "note": "Primary warm-lead & DM reply channel; target >75% completion rate."},
}

DAYS_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
TIME_SLOTS = [
    ("00:00-04:00", 0, 4),
    ("04:00-08:00", 4, 8),
    ("08:00-12:00", 8, 12),
    ("12:00-16:00", 12, 16),
    ("16:00-20:00", 16, 20),
    ("20:00-24:00", 20, 24),
]


class InstagramAuditAgent:
    """Socialinsider-grade Instagram Intelligence & Benchmarking Agent integrated with Contagious CMO."""

    name = "instagram_audit_agent"

    def __init__(self, db: PlatformDatabase):
        self.db = db

    def analyze_page(
        self,
        workspace_id: str,
        handle: str = "",
        goal: str = "complete_analysis",
        bio_override: Optional[str] = None,
        followers_override: Optional[int] = None,
        posts_raw: str = "",
        posts: Optional[List[Dict[str, Any]]] = None,
        stories_raw: str = "",
        competitors: Optional[List[str]] = None,
        competitors_raw: str = "",
        custom_pillars_raw: str = "",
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

        comp_handles = self._parse_competitor_list(competitors, competitors_raw, clean_handle)
        pillar_rules = self._merged_pillar_rules(custom_pillars_raw)

        ingested = self._ingest_instagram_data(
            workspace_id=workspace_id,
            clean_handle=clean_handle,
            comp_handles=comp_handles,
            posts_raw=posts_raw,
            posts_list=posts,
            stories_raw=stories_raw,
            internal_ctx=internal_ctx,
            max_posts=max_posts,
        )
        profile = ingested["profile"]
        normalized_posts = ingested["posts"]
        stories_list = ingested["stories"]
        demographics = ingested["demographics"]
        comp_snapshots = ingested["competitors"]
        data_source = ingested["data_source"]
        ingest_note = ingested["ingest_note"]

        if bio_override and bio_override.strip():
            profile["biography"] = bio_override.strip()
        if followers_override and int(followers_override) > 0:
            profile["followers_count"] = int(followers_override)

        followers = max(1, int(profile.get("followers_count") or 0) or self._estimate_followers_from_posts(normalized_posts))
        profile["followers_count"] = followers

        all_items = list(normalized_posts) + list(stories_list)
        post_analyses = [
            self._analyze_single_post(p, idx, followers, internal_ctx, pillar_rules)
            for idx, p in enumerate(all_items)
        ]

        metrics_summary = self._summarize_metrics(profile, post_analyses, stories_list, demographics, internal_ctx)
        competitor_benchmark = self._analyze_competitors(
            own_profile=profile,
            own_metrics=metrics_summary,
            comp_handles=comp_handles,
            comp_snapshots=comp_snapshots,
            internal_ctx=internal_ctx,
            pillar_rules=pillar_rules,
        )
        metrics_summary["competitor_benchmark"] = competitor_benchmark
        metrics_summary["industry_benchmarks"] = self._compare_industry_benchmarks(metrics_summary)

        profile_audit = self._audit_profile(profile, internal_ctx, goal)
        internal_alignment = self._evaluate_internal_alignment(profile, post_analyses, metrics_summary, internal_ctx)
        recommendations = self._synthesize_recommendations(
            profile=profile,
            profile_audit=profile_audit,
            metrics_summary=metrics_summary,
            post_analyses=post_analyses,
            internal_alignment=internal_alignment,
            competitor_benchmark=competitor_benchmark,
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
                f"+ {len(competitor_benchmark.get('competitors', []))} competitors "
                f"({data_source}, score {overall_score}/100, avg ER {metrics_summary['avg_engagement_rate_pct']:.2f}%)."
            ),
            input_data={"handle": profile["username"], "goal": goal, "competitors": comp_handles},
            output_data={
                "audit_id": audit_record["id"],
                "overall_score": overall_score,
                "post_count": len(post_analyses),
                "data_source": data_source,
            },
            duration_ms=duration_ms,
        )
        return {**audit_record, "ingest_note": ingest_note}

    def answer_question(self, workspace_id: str, question: str, audit_id: Optional[str] = None) -> Dict[str, Any]:
        """Conversational AI Instagram Analyst querying persisted audits + internal workspace data."""
        audits = self.db.list_instagram_audits(workspace_id)
        if not audits:
            return {"answer": "No Instagram audit found yet. Run an analysis first so I can answer questions about your posts, hashtags, and competitors.", "audit_id": None}

        audit = next((a for a in audits if audit_id and a["id"] == audit_id), audits[0])
        ms = audit.get("metrics_summary") or {}
        rec = audit.get("recommendations") or {}
        cb = ms.get("competitor_benchmark") or {}
        q = (question or "").strip()
        ql = q.lower()

        if GeminiProvider.is_configured():
            ctx = {
                "handle": audit["handle"],
                "score": audit["overall_score"],
                "metrics": {k: ms.get(k) for k in ("avg_engagement_rate_pct", "avg_save_rate_pct", "avg_share_rate_pct", "best_format", "worst_format", "posts_per_week", "best_posting_windows", "format_breakdown", "pillar_breakdown")},
                "top_hashtags": (ms.get("hashtag_leaderboard") or [])[:8],
                "competitors": cb.get("competitors", []),
                "top_posts": (ms.get("top_posts") or [])[:3],
                "internal_alignment": audit.get("internal_alignment"),
            }
            llm_ans, mode = GeminiProvider.generate_text(
                prompt=f"Instagram Audit Context:\n{ctx}\n\nMarketer Question: {q}",
                system_instruction="You are Contagious IG Intelligence Analyst (Socialinsider-grade). Answer with exact numbers from context.",
            )
            if llm_ans:
                return {"answer": llm_ans, "audit_id": audit["id"], "mode": mode}

        if any(k in ql for k in ("time", "when", "day", "hour", "schedule", "heatmap")):
            windows = ms.get("best_posting_windows") or []
            top_win = ", ".join(f"{w['day']} ({w['slot']} UTC, {w['avg_er_pct']}% ER)" for w in windows) or "Tuesday/Thursday 12:00-16:00"
            ans = f"For **@{audit['handle']}**, peak engagement windows are **{top_win}** at **{ms.get('posts_per_week', 0)} posts/week**."
        elif any(k in ql for k in ("hashtag", "seo", "keyword", "tag")):
            tags = (ms.get("hashtag_leaderboard") or [])[:5]
            tag_str = ", ".join(f"{t['tag']} ({t['avg_er_pct']}% avg ER, {t['uses']} uses)" for t in tags) or "No hashtags detected in captions"
            ans = f"Top Instagram SEO tags on **@{audit['handle']}**: {tag_str}."
        elif any(k in ql for k in ("competitor", "benchmark", "industry", "compare")):
            comps = cb.get("competitors") or []
            comp_str = "; ".join(f"@{c['handle']}: {c['avg_er_pct']}% ER ({c['best_format']})" for c in comps) or "No competitors analyzed"
            ans = f"Your avg ER is **{ms.get('avg_engagement_rate_pct', 0)}%** vs competitors: {comp_str}. {cb.get('opportunity_gap', '')}"
        elif any(k in ql for k in ("story", "stories", "reel", "carousel", "format")):
            ans = (
                f"Best format is **{ms.get('best_format')}** vs weakest **{ms.get('worst_format')}**. "
                f"Save rate averages **{ms.get('avg_save_rate_pct', 0)}%** and share rate **{ms.get('avg_share_rate_pct', 0)}%**."
            )
        else:
            ans = (
                f"**@{audit['handle']}** scored **{audit['overall_score']}/100** across **{audit['post_count']}** posts "
                f"(avg ER **{ms.get('avg_engagement_rate_pct', 0)}%**, save rate **{ms.get('avg_save_rate_pct', 0)}%**, "
                f"best format **{ms.get('best_format')}**). Top priority: {(rec.get('priority_actions') or [{}])[0].get('recommendation', '')}"
            )
        return {"answer": ans, "audit_id": audit["id"], "mode": "deterministic"}

    @staticmethod
    def export_posts_csv(audit: Dict[str, Any]) -> str:
        """Export every audited Instagram post + metrics + AI recommendations as CSV."""
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "index", "id", "timestamp", "media_type", "pillar", "sentiment", "cta_type",
            "like_count", "comments_count", "saved", "shares", "views", "reach",
            "er_by_followers_pct", "er_by_reach_pct", "save_rate_pct", "share_rate_pct",
            "hook_score", "tier", "is_boosted", "hook_preview", "recommendation", "permalink",
        ])
        for p in audit.get("post_analyses") or []:
            writer.writerow([
                p.get("index"), p.get("id"), p.get("timestamp"), p.get("media_type"),
                p.get("pillar"), p.get("sentiment"), p.get("cta_type"),
                p.get("like_count"), p.get("comments_count"), p.get("saved"), p.get("shares"),
                p.get("views"), p.get("reach"),
                p.get("engagement_rate_pct"), p.get("er_by_reach_pct"), p.get("save_rate_pct"), p.get("share_rate_pct"),
                p.get("hook_score"), p.get("tier"), p.get("is_boosted"),
                p.get("hook_preview"), p.get("recommendation"), p.get("permalink"),
            ])
        return buf.getvalue()

    @staticmethod
    def _parse_competitor_list(competitors: Optional[List[str]], competitors_raw: str, own_handle: str) -> List[str]:
        raw_items: List[str] = list(competitors or [])
        if competitors_raw:
            raw_items.extend(re.split(r"[\s,;]+", competitors_raw))
        cleaned: List[str] = []
        for item in raw_items:
            h = normalize_instagram_handle(item)
            if h and h != own_handle and h not in cleaned:
                cleaned.append(h)
        return cleaned[:5]

    @staticmethod
    def _merged_pillar_rules(custom_pillars_raw: str) -> Dict[str, Tuple[str, ...]]:
        merged = dict(parse_custom_pillars(custom_pillars_raw))
        for k, v in PILLAR_KEYWORDS.items():
            merged.setdefault(k, v)
        return merged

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
            "competitors": [],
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
            "competitors": kit.get("competitors") or [],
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
        comp_handles: List[str],
        posts_raw: str,
        posts_list: Optional[List[Dict[str, Any]]],
        stories_raw: str,
        internal_ctx: Dict[str, Any],
        max_posts: int,
    ) -> Dict[str, Any]:
        parsed_stories = parse_posts_input(posts_raw=stories_raw)
        for st in parsed_stories:
            st["media_type"] = "STORIES"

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
            return {
                "profile": profile,
                "posts": parsed_user_posts[:max_posts],
                "stories": parsed_stories,
                "demographics": self._fallback_demographics(internal_ctx),
                "competitors": [],
                "data_source": "user_post_export",
                "ingest_note": f"Analyzed {len(parsed_user_posts[:max_posts])} feed posts + {len(parsed_stories)} Stories from user CSV/JSON export.",
            }

        ig_client = InstagramGraphClient.from_workspace(self.db, workspace_id)
        if ig_client:
            try:
                snap = ig_client.fetch_full_account_snapshot(
                    target_handle=clean_handle,
                    competitor_handles=comp_handles,
                    max_posts=max_posts,
                )
                if snap["posts"]:
                    stories = snap["stories"] or parsed_stories
                    demo = snap["demographics"] or self._fallback_demographics(internal_ctx)
                    return {
                        "profile": snap["profile"],
                        "posts": snap["posts"],
                        "stories": stories,
                        "demographics": demo,
                        "competitors": snap["competitors"],
                        "data_source": snap["data_source"],
                        "ingest_note": (
                            f"Fetched {len(snap['posts'])} live posts, {len(stories)} Stories, "
                            f"and {len(snap['competitors'])} competitors via Meta Graph API ({snap['data_source']})."
                        ),
                    }
            except Exception as exc:
                profile, bench_posts, bench_stories = self._build_workspace_benchmark_posts(clean_handle, internal_ctx)
                return {
                    "profile": profile,
                    "posts": bench_posts,
                    "stories": parsed_stories or bench_stories,
                    "demographics": self._fallback_demographics(internal_ctx),
                    "competitors": [],
                    "data_source": "internal_workspace_benchmark",
                    "ingest_note": f"Instagram Graph API call returned '{exc}'; generated workspace-calibrated benchmark baseline.",
                }

        profile, bench_posts, bench_stories = self._build_workspace_benchmark_posts(clean_handle, internal_ctx)
        return {
            "profile": profile,
            "posts": bench_posts,
            "stories": parsed_stories or bench_stories,
            "demographics": self._fallback_demographics(internal_ctx),
            "competitors": [],
            "data_source": "internal_workspace_benchmark",
            "ingest_note": (
                "No live Instagram Graph API token or CSV/JSON export was supplied, so this report analyzes "
                "a workspace-calibrated baseline built from Brand DNA, Creative Studio assets, and paid ad telemetry."
            ),
        }

    def _fallback_demographics(self, internal_ctx: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "source": "icp_estimated",
            "age": {"18-24": 18, "25-34": 44, "35-44": 26, "45-54": 9, "55+": 3},
            "gender": {"Female": 54, "Male": 43, "Unspecified": 3},
            "country": {"US": 62, "CA": 11, "UK": 10, "IN": 9, "AU": 8},
            "icp_note": (internal_ctx.get("icps") or [{}])[0].get("demographics", "25-44 digital-native buyers"),
        }

    def _build_workspace_benchmark_posts(
        self,
        handle: str,
        internal_ctx: Dict[str, Any],
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
        brand = internal_ctx["brand_name"]
        tagline = internal_ctx["tagline"] or f"Upgrade your workflow with {brand}"
        creatives = internal_ctx.get("creatives") or []
        now = datetime.now(timezone.utc)
        tag_slug = re.sub(r"[^a-z0-9]", "", brand.lower()) or "brand"

        seed_posts: List[Dict[str, Any]] = []
        for i, c in enumerate(creatives[:4]):
            days_ago = (i + 1) * 3
            mtype = "REELS" if "video" in c.get("format", "") or "spot" in c.get("format", "") else "IMAGE"
            seed_posts.append(
                {
                    "id": f"bench_{c.get('id', i)}",
                    "caption": f"{c.get('hook_text', tagline)}\n\n{c.get('body_script', '')}\n\n{c.get('cta_text', 'Link in bio.')} #{tag_slug} #growthmarketing",
                    "media_type": mtype,
                    "like_count": 148 + (c.get("qa_score", 80) * 2) if mtype == "REELS" else 68,
                    "comments_count": 24 if mtype == "REELS" else 7,
                    "saved": 42 if mtype == "REELS" else 11,
                    "shares": 21 if mtype == "REELS" else 3,
                    "views": 3900 if mtype == "REELS" else 1100,
                    "reach": 3350 if mtype == "REELS" else 980,
                    "duration_sec": 38 if mtype == "REELS" else 0,
                    "is_boosted": i == 0,
                    "timestamp": (now - timedelta(days=days_ago, hours=3)).isoformat(),
                    "permalink": f"https://instagram.com/{handle}",
                }
            )

        defaults = [
            (
                f"3 mistakes teams make before switching to {brand}\n\nMost teams waste hours on fragmented tools. Save this checklist so you avoid all three.\n\nComment 'CHECKLIST' and we'll DM the full guide. #marketing #growth #{tag_slug}",
                "CAROUSEL_ALBUM", 295, 36, 92, 29, 4900, 4600, 0, False, 2,
            ),
            (
                f"Behind the scenes building {brand}: why we obsessed over faster onboarding and real results.\n\nWhat feature should we ship next? #founder #behindthescenes",
                "REELS", 218, 31, 44, 19, 4100, 3800, 44, False, 6,
            ),
            (
                f"New offer live now — {tagline}. Shop today. #offer",
                "IMAGE", 28, 1, 2, 0, 520, 520, 0, False, 11,
            ),
            (
                f"Real customer result: how one partner cut acquisition waste by 31% in 14 days with {brand}.\n\nTap the link in bio to see the full breakdown. #casestudy #b2b #ugc",
                "CAROUSEL_ALBUM", 252, 25, 68, 18, 4200, 3900, 0, True, 15,
            ),
            (
                f"Happy Monday from the {brand} studio!",
                "IMAGE", 19, 0, 0, 0, 390, 390, 0, False, 20,
            ),
        ]
        for j, (cap, mtype, lk, cm, sv, sh, vw, rch, dur, boosted, days_ago) in enumerate(defaults):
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
                    "views": vw,
                    "reach": rch,
                    "duration_sec": dur,
                    "is_boosted": boosted,
                    "timestamp": (now - timedelta(days=days_ago, hours=4)).isoformat(),
                    "permalink": f"https://instagram.com/{handle}",
                }
            )

        stories = [
            {
                "id": "bench_story_1",
                "caption": f"Poll: What's your #1 acquisition bottleneck right now? Tap to vote + DM START for our {brand} walkthrough.",
                "media_type": "STORIES",
                "like_count": 0, "comments_count": 0, "saved": 0, "shares": 4,
                "reach": 840, "exits": 126, "taps_forward": 290, "taps_back": 64, "replies": 19,
                "timestamp": (now - timedelta(days=1)).isoformat(),
                "permalink": f"https://instagram.com/stories/{handle}",
            },
            {
                "id": "bench_story_2",
                "caption": f"Client result teardown on our {brand} dashboard — link sticker inside.",
                "media_type": "STORIES",
                "like_count": 0, "comments_count": 0, "saved": 0, "shares": 6,
                "reach": 760, "exits": 144, "taps_forward": 240, "taps_back": 52, "replies": 14,
                "timestamp": (now - timedelta(days=2)).isoformat(),
                "permalink": f"https://instagram.com/stories/{handle}",
            },
        ]

        profile = {
            "username": handle,
            "name": brand,
            "biography": f"{brand} | {tagline}",
            "followers_count": 2400,
            "follows_count": 180,
            "media_count": len(seed_posts),
            "website": internal_ctx["domain_url"],
        }
        return profile, seed_posts, stories

    @staticmethod
    def _estimate_followers_from_posts(posts: List[Dict[str, Any]]) -> int:
        if not posts:
            return 1000
        avg_eng = sum(p.get("like_count", 0) + p.get("comments_count", 0) for p in posts) / max(1, len(posts))
        return max(500, int(round(avg_eng * 28)))

    def _classify_pillar(self, caption: str, pillar_rules: Dict[str, Tuple[str, ...]]) -> str:
        low = (caption or "").lower()
        for pillar, keywords in pillar_rules.items():
            if any(k in low for k in keywords):
                return pillar
        return "Community / General"

    @staticmethod
    def _detect_sentiment(caption: str) -> str:
        low = (caption or "").lower()
        if any(w in low for w in ("win", "result", "love", "lift", "fast", "growth", "happy", "best", "proven")):
            return "Positive / Proof"
        if any(w in low for w in ("mistake", "waste", "stop", "don't", "problem", "bottleneck")):
            return "Pain / Urgency"
        if "?" in caption or any(w in low for w in ("how", "why", "behind", "guide", "step")):
            return "Curious / Educational"
        return "Neutral / Announcement"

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
        if any(w in first_line.lower() for w in ("happy monday", "happy friday", "check this out", "new post")):
            score -= 18
        return max(10, min(100, score))

    def _analyze_single_post(
        self,
        post: Dict[str, Any],
        idx: int,
        followers: int,
        internal_ctx: Dict[str, Any],
        pillar_rules: Dict[str, Tuple[str, ...]],
    ) -> Dict[str, Any]:
        caption = post.get("caption") or ""
        likes = int(post.get("like_count", 0))
        comments = int(post.get("comments_count", 0))
        saves = int(post.get("saved", 0))
        shares = int(post.get("shares", 0))
        views = int(post.get("views", 0))
        reach = int(post.get("reach", 0))
        exits = int(post.get("exits", 0))
        replies = int(post.get("replies", 0))
        duration_sec = int(post.get("duration_sec", 0))
        is_boosted = bool(post.get("is_boosted", False))

        total_interactions = likes + comments + saves + shares + replies
        er_followers_pct = round((total_interactions / max(1, followers)) * 100.0, 2)
        denom = reach if reach > 0 else followers
        er_reach_pct = round((total_interactions / max(1, denom)) * 100.0, 2)
        save_rate_pct = round((saves / max(1, denom)) * 100.0, 2)
        share_rate_pct = round((shares / max(1, denom)) * 100.0, 2)
        completion_rate_pct = round((1.0 - (exits / reach)) * 100.0, 1) if (post["media_type"] == "STORIES" and reach > 0) else None
        weighted_score = likes + (comments * 2) + (saves * 3) + (shares * 3) + (replies * 3)

        hook_line = caption.splitlines()[0][:110] if caption.strip() else "(No caption)"
        hook_score = self._score_hook(caption)
        pillar = self._classify_pillar(caption, pillar_rules)
        sentiment = self._detect_sentiment(caption)
        cta_type = self._detect_cta(caption)
        hashtags = [h.lower() for h in re.findall(r"#[A-Za-z0-9_]+", caption)]

        banned_hits = [b for b in internal_ctx.get("banned_claims", []) if b and b.lower() in caption.lower()]
        icp_terms = [(icp.get("name") or "").split()[0].lower() for icp in internal_ctx.get("icps", []) if icp.get("name")]
        icp_aligned = bool(
            internal_ctx["brand_name"].lower() in caption.lower()
            or any(t in caption.lower() for t in icp_terms)
            or pillar in ("UGC & Proof", "Educational / How-To", "Product & Offer")
        )

        notes: List[str] = []
        if post["media_type"] == "STORIES":
            if completion_rate_pct is not None and completion_rate_pct < 75:
                notes.append(f"Story completion is {completion_rate_pct}% (<75% target); tighten first 2 frames.")
            if replies == 0:
                notes.append("Add a Poll/DM sticker to turn passive views into direct inbox leads.")
        else:
            if hook_score < 60:
                notes.append("Weak hook before '...more' fold; open with a number, mistake, or concrete outcome.")
            if cta_type == "None":
                notes.append("Missing CTA—add a DM keyword or save prompt to drive leads.")
            if len(hashtags) == 0:
                notes.append("Add 3-6 niche SEO hashtags for Instagram Search discovery.")
            elif len(hashtags) > 15:
                notes.append(f"Too many hashtags ({len(hashtags)}); focus on 4-7 high-intent keywords.")
            if banned_hits:
                notes.append(f"Compliance warning: contains banned claim(s) {banned_hits}.")
            if post["media_type"] == "IMAGE" and weighted_score < 120:
                notes.append("Static image underperformed—turn into a 5-slide Carousel or 35s Reel.")
            if post["media_type"] == "REELS" and duration_sec and duration_sec > 75:
                notes.append("Reel >75s; tighten to Socialinsider's 30-60s peak reach window.")

        tier = "Top Winner" if (er_reach_pct >= 5.0 or weighted_score >= 300 or replies >= 12) else ("Solid" if (er_reach_pct >= 2.0 or weighted_score >= 120) else "Underperformer")
        if tier == "Top Winner" and not banned_hits and post["media_type"] != "STORIES":
            notes.insert(0, "High-intent winner—whitelist/boost in Meta Ads + pin to top of grid.")

        return {
            "index": idx + 1,
            "id": post["id"],
            "timestamp": post.get("timestamp", ""),
            "media_type": post["media_type"],
            "hook_preview": hook_line,
            "caption_length": len(caption),
            "pillar": pillar,
            "sentiment": sentiment,
            "cta_type": cta_type,
            "hashtags": hashtags,
            "hashtag_count": len(hashtags),
            "hook_score": hook_score,
            "like_count": likes,
            "comments_count": comments,
            "saved": saves,
            "shares": shares,
            "views": views,
            "reach": reach,
            "replies": replies,
            "exits": exits,
            "taps_back": int(post.get("taps_back", 0)),
            "taps_forward": int(post.get("taps_forward", 0)),
            "duration_sec": duration_sec,
            "completion_rate_pct": completion_rate_pct,
            "is_boosted": is_boosted,
            "total_interactions": total_interactions,
            "engagement_rate_pct": er_followers_pct,
            "er_by_reach_pct": er_reach_pct,
            "save_rate_pct": save_rate_pct,
            "share_rate_pct": share_rate_pct,
            "weighted_score": weighted_score,
            "icp_aligned": icp_aligned,
            "compliance_ok": not bool(banned_hits),
            "tier": tier,
            "recommendation": " ".join(notes[:2]) if notes else "Strong structure; replicate hook + format.",
            "permalink": post.get("permalink", ""),
        }

    def _build_best_time_heatmap(self, analyses: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        buckets: Dict[Tuple[str, str], List[float]] = {}
        for p in analyses:
            ts = p.get("timestamp") or ""
            if not ts:
                continue
            try:
                dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                day_name = dt.strftime("%A")
                hr = dt.hour
                slot_label = next((lbl for lbl, s, e in TIME_SLOTS if s <= hr < e), TIME_SLOTS[3][0])
                buckets.setdefault((day_name, slot_label), []).append(p["engagement_rate_pct"])
            except Exception:
                continue

        cells: List[Dict[str, Any]] = []
        ranked: List[Dict[str, Any]] = []
        for day in DAYS_ORDER:
            for slot_label, _, _ in TIME_SLOTS:
                vals = buckets.get((day, slot_label), [])
                avg_v = round(sum(vals) / len(vals), 2) if vals else 0.0
                cell = {"day": day, "slot": slot_label, "posts": len(vals), "avg_er_pct": avg_v}
                cells.append(cell)
                if vals:
                    ranked.append(cell)
        ranked.sort(key=lambda x: x["avg_er_pct"], reverse=True)
        return cells, ranked[:3]

    def _build_hashtag_leaderboard(self, analyses: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        tag_stats: Dict[str, List[Dict[str, Any]]] = {}
        for p in analyses:
            for tag in set(p.get("hashtags") or []):
                tag_stats.setdefault(tag, []).append(p)
        board = []
        for tag, items in tag_stats.items():
            avg_er = round(sum(x["engagement_rate_pct"] for x in items) / len(items), 2)
            avg_saves = round(sum(x["saved"] for x in items) / len(items), 1)
            avg_reach = round(sum(x["reach"] for x in items) / len(items), 1)
            verdict = "Top Driver" if avg_er >= 5.0 else ("Solid" if avg_er >= 2.0 else "Low Impact")
            board.append({"tag": tag, "uses": len(items), "avg_er_pct": avg_er, "avg_saves": avg_saves, "avg_reach": avg_reach, "verdict": verdict})
        board.sort(key=lambda x: (x["avg_er_pct"], x["avg_saves"]), reverse=True)
        return board[:20]

    def _summarize_metrics(
        self,
        profile: Dict[str, Any],
        analyses: List[Dict[str, Any]],
        stories_list: List[Dict[str, Any]],
        demographics: Dict[str, Any],
        internal_ctx: Dict[str, Any],
    ) -> Dict[str, Any]:
        feed_posts = [p for p in analyses if p["media_type"] != "STORIES"] or analyses
        n = max(1, len(feed_posts))
        avg_er = round(sum(p["engagement_rate_pct"] for p in feed_posts) / n, 2)
        avg_err = round(sum(p["er_by_reach_pct"] for p in feed_posts) / n, 2)
        avg_save_rate = round(sum(p["save_rate_pct"] for p in feed_posts) / n, 2)
        avg_share_rate = round(sum(p["share_rate_pct"] for p in feed_posts) / n, 2)
        avg_likes = round(sum(p["like_count"] for p in feed_posts) / n, 1)
        avg_comments = round(sum(p["comments_count"] for p in feed_posts) / n, 1)
        avg_saves = round(sum(p["saved"] for p in feed_posts) / n, 1)
        avg_reach = round(sum(p["reach"] for p in feed_posts) / n, 1)
        avg_hook = round(sum(p["hook_score"] for p in feed_posts) / n)
        cta_pct = round((sum(1 for p in feed_posts if p["cta_type"] != "None") / n) * 100.0, 1)

        fmt_groups: Dict[str, List[Dict[str, Any]]] = {}
        pillar_groups: Dict[str, List[Dict[str, Any]]] = {}
        sent_counts: Dict[str, int] = {}
        parsed_dates: List[datetime] = []

        for p in analyses:
            fmt_groups.setdefault(p["media_type"], []).append(p)
            pillar_groups.setdefault(p["pillar"], []).append(p)
            sent_counts[p["sentiment"]] = sent_counts.get(p["sentiment"], 0) + 1
            if p.get("timestamp"):
                try:
                    parsed_dates.append(datetime.fromisoformat(p["timestamp"].replace("Z", "+00:00")))
                except Exception:
                    pass

        format_breakdown = {
            fmt: {
                "count": len(items),
                "avg_er_pct": round(sum(x["engagement_rate_pct"] for x in items) / len(items), 2),
                "avg_save_rate_pct": round(sum(x["save_rate_pct"] for x in items) / len(items), 2),
                "avg_reach": round(sum(x["reach"] for x in items) / len(items), 1),
                "avg_weighted_score": round(sum(x["weighted_score"] for x in items) / len(items), 1),
            }
            for fmt, items in fmt_groups.items()
        }
        pillar_breakdown = {
            pil: {
                "count": len(items),
                "share_pct": round((len(items) / len(analyses)) * 100.0, 1),
                "avg_er_pct": round(sum(x["engagement_rate_pct"] for x in items) / len(items), 2),
                "avg_saves": round(sum(x["saved"] for x in items) / len(items), 1),
            }
            for pil, items in pillar_groups.items()
        }

        feed_fmts = {k: v for k, v in format_breakdown.items() if k != "STORIES"} or format_breakdown
        best_fmt = max(feed_fmts.items(), key=lambda kv: kv[1]["avg_weighted_score"])[0]
        worst_fmt = min(feed_fmts.items(), key=lambda kv: kv[1]["avg_weighted_score"])[0]

        posts_per_week = float(len(feed_posts))
        if len(parsed_dates) >= 2:
            span_days = max(1.0, (max(parsed_dates) - min(parsed_dates)).total_seconds() / 86400.0)
            posts_per_week = round((len(parsed_dates) / span_days) * 7.0, 1)

        story_posts = fmt_groups.get("STORIES") or []
        stories_summary = {
            "count": len(story_posts),
            "avg_reach": round(sum(s["reach"] for s in story_posts) / max(1, len(story_posts)), 1) if story_posts else 0.0,
            "avg_completion_pct": round(
                sum((s["completion_rate_pct"] or 0.0) for s in story_posts) / max(1, len(story_posts)), 1
            ) if story_posts else 0.0,
            "total_replies": sum(s.get("replies", 0) for s in story_posts),
            "total_taps_back": sum(s.get("taps_back", 0) for s in story_posts),
            "retention_advantage": "Persisted indefinitely in Contagious (beyond Instagram's 14-day native limit).",
        }

        organic_items = [p for p in feed_posts if not p["is_boosted"]]
        boosted_items = [p for p in feed_posts if p["is_boosted"]]
        organic_vs_boosted = {
            "organic_count": len(organic_items),
            "boosted_count": len(boosted_items),
            "organic_avg_er_pct": round(sum(x["engagement_rate_pct"] for x in organic_items) / max(1, len(organic_items)), 2) if organic_items else 0.0,
            "boosted_avg_er_pct": round(sum(x["engagement_rate_pct"] for x in boosted_items) / max(1, len(boosted_items)), 2) if boosted_items else 0.0,
        }

        heatmap_cells, best_windows = self._build_best_time_heatmap(analyses)
        hashtag_board = self._build_hashtag_leaderboard(analyses)

        timeline = [
            {
                "label": (p["timestamp"][:10] if p.get("timestamp") else f"#{p['index']}"),
                "er_pct": p["engagement_rate_pct"],
                "reach": p["reach"],
                "media_type": p["media_type"],
            }
            for p in reversed(feed_posts[:12])
        ]

        eng_score = min(100, max(25, int(round(30 + avg_er * 8 + avg_save_rate * 4))))
        hook_cta_score = min(100, max(20, int(round(avg_hook * 0.65 + cta_pct * 0.35))))

        return {
            "post_count": len(analyses),
            "feed_post_count": len(feed_posts),
            "avg_engagement_rate_pct": avg_er,
            "avg_er_by_reach_pct": avg_err,
            "avg_save_rate_pct": avg_save_rate,
            "avg_share_rate_pct": avg_share_rate,
            "avg_likes": avg_likes,
            "avg_comments": avg_comments,
            "avg_saves": avg_saves,
            "avg_reach": avg_reach,
            "avg_hook_score": avg_hook,
            "cta_coverage_pct": cta_pct,
            "format_breakdown": format_breakdown,
            "pillar_breakdown": pillar_breakdown,
            "sentiment_breakdown": sent_counts,
            "stories_summary": stories_summary,
            "organic_vs_boosted": organic_vs_boosted,
            "demographics": demographics,
            "best_format": best_fmt,
            "worst_format": worst_fmt,
            "posts_per_week": posts_per_week,
            "best_posting_days": list(dict.fromkeys(w["day"] for w in best_windows)),
            "best_posting_windows": best_windows,
            "heatmap": heatmap_cells,
            "hashtag_leaderboard": hashtag_board,
            "timeline": timeline,
            "top_posts": sorted(analyses, key=lambda x: x["weighted_score"], reverse=True)[:3],
            "weak_posts": sorted(analyses, key=lambda x: x["weighted_score"])[:3],
            "engagement_score": eng_score,
            "hook_cta_score": hook_cta_score,
        }

    def _analyze_competitors(
        self,
        *,
        own_profile: Dict[str, Any],
        own_metrics: Dict[str, Any],
        comp_handles: List[str],
        comp_snapshots: List[Dict[str, Any]],
        internal_ctx: Dict[str, Any],
        pillar_rules: Dict[str, Tuple[str, ...]],
    ) -> Dict[str, Any]:
        targets = list(comp_handles)
        if not targets and internal_ctx.get("competitors"):
            for c in internal_ctx["competitors"][:2]:
                slug = normalize_instagram_handle(re.sub(r"\s+", "_", str(c)))
                if slug and slug not in targets:
                    targets.append(slug)
        if not targets:
            targets = ["category_leader_a", "challenger_brand_b"]

        snap_map = {normalize_instagram_handle(s["profile"]["username"]): s for s in comp_snapshots}
        comp_rows: List[Dict[str, Any]] = []
        for idx, ch in enumerate(targets[:5]):
            if ch in snap_map:
                s = snap_map[ch]
                cp = s["profile"]
                cposts = s["posts"]
                c_source = s["data_source"]
            else:
                cp, cposts, _ = self._build_workspace_benchmark_posts(ch, internal_ctx)
                # Slightly differentiate peer baselines cleanly
                mult = 1.15 if idx == 0 else 0.88
                cp["followers_count"] = int(round(max(1200, own_profile.get("followers_count", 2400) * (1.8 if idx == 0 else 0.9))))
                for post in cposts:
                    post["like_count"] = int(round(post["like_count"] * mult))
                    post["saved"] = int(round(post["saved"] * mult))
                c_source = "industry_peer_baseline"

            c_fol = max(1, int(cp.get("followers_count") or 2000))
            analyzed_c = [self._analyze_single_post(p, i, c_fol, internal_ctx, pillar_rules) for i, p in enumerate(cposts)]
            if not analyzed_c:
                continue
            avg_er = round(sum(x["engagement_rate_pct"] for x in analyzed_c) / len(analyzed_c), 2)
            avg_save = round(sum(x["save_rate_pct"] for x in analyzed_c) / len(analyzed_c), 2)
            fmts: Dict[str, List[float]] = {}
            pils: Dict[str, List[float]] = {}
            for x in analyzed_c:
                fmts.setdefault(x["media_type"], []).append(x["engagement_rate_pct"])
                pils.setdefault(x["pillar"], []).append(x["engagement_rate_pct"])
            best_f = max(fmts.items(), key=lambda kv: sum(kv[1]) / len(kv[1]))[0]
            top_p = max(pils.items(), key=lambda kv: sum(kv[1]) / len(kv[1]))[0]
            comp_rows.append({
                "handle": cp["username"],
                "followers_count": c_fol,
                "post_count": len(analyzed_c),
                "avg_er_pct": avg_er,
                "avg_save_rate_pct": avg_save,
                "best_format": best_f,
                "top_pillar": top_p,
                "data_source": c_source,
            })

        own_er = own_metrics["avg_engagement_rate_pct"]
        peer_avg_er = round(sum(r["avg_er_pct"] for r in comp_rows) / max(1, len(comp_rows)), 2) if comp_rows else own_er
        er_delta = round(own_er - peer_avg_er, 2)
        gap_msg = (
            f"You outperform peer average ({peer_avg_er}%) by +{er_delta}% ER."
            if er_delta >= 0
            else f"Competitors average {peer_avg_er}% ER ({abs(er_delta)}% ahead of your current {own_er}%)."
        )
        return {
            "competitors": comp_rows,
            "peer_avg_er_pct": peer_avg_er,
            "er_delta_vs_peers": er_delta,
            "opportunity_gap": gap_msg,
        }

    def _compare_industry_benchmarks(self, metrics_summary: Dict[str, Any]) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        fmt_b = metrics_summary.get("format_breakdown") or {}
        for fmt, bench in INDUSTRY_FORMAT_BENCHMARKS.items():
            actual = (fmt_b.get(fmt) or {}).get("avg_er_pct")
            ind = bench["industry_er_pct"]
            rows.append({
                "format": fmt,
                "your_avg_er_pct": actual if actual is not None else 0.0,
                "industry_er_pct": ind,
                "delta_pct": round((actual - ind), 2) if actual is not None else None,
                "guidance": bench["note"],
            })
        return rows

    def _audit_profile(self, profile: Dict[str, Any], internal_ctx: Dict[str, Any], goal: str) -> Dict[str, Any]:
        bio = (profile.get("biography") or "").strip()
        website = (profile.get("website") or "").strip()
        pages = internal_ctx.get("landing_pages") or []
        gaps: List[str] = []
        score = 50
        if len(bio) >= 35:
            score += 15
        else:
            gaps.append("Bio is too short to state clear value in under 3 seconds.")
        if website:
            score += 15
            if pages and not any((pg.get("slug") or "") in website for pg in pages):
                gaps.append("Profile link uses root domain instead of a tracked Contagious CAPI landing page.")
                score -= 5
        else:
            gaps.append("Missing external website / Link-in-Bio funnel URL.")
        if any(w in bio.lower() for w in ("dm", "shop", "try", "book", "get", "start", "free", "click")):
            score += 12
        else:
            goal_label = "conversion & growth" if goal in ("complete_analysis", "all") else goal.replace("_", " ")
            gaps.append(f"Bio lacks a direct conversion CTA trigger (e.g. DM 'START' or tap link for {goal_label}).")
        if internal_ctx.get("brand_name", "").lower() in (profile.get("name") or "").lower() or bio:
            score += 8
        return {"bio_score": max(15, min(100, score)), "has_website_link": bool(website), "bio_length": len(bio), "gaps": gaps}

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
                "icp_alignment_pct": 0.0,
            }

        all_captions = " ".join((p.get("hook_preview") or "") for p in analyses).lower()
        unused_hooks = [h for h in (internal_ctx.get("top_hooks") or []) if h and h[:20].lower() not in all_captions]
        pages = internal_ctx.get("landing_pages") or []
        website = (profile.get("website") or "").lower()
        if pages and not any((pg.get("slug") or "") in website for pg in pages):
            landing_gap = f"Published CAPI page '{pages[0].get('live_url')}' exists internally but isn't linked in IG bio."
        elif not pages:
            landing_gap = "No Contagious CAPI landing page is published yet to capture Instagram bio traffic."
        else:
            landing_gap = "Instagram bio link matches your tracked Contagious landing page."

        best_ch = internal_ctx.get("best_channel")
        if best_ch:
            synergy = f"Best paid channel is {best_ch['channel']} ({best_ch['roas']:.2f}x ROAS); highest-ER IG format is {metrics_summary['best_format']}."
        else:
            synergy = f"No live paid spend yet; boost top {metrics_summary['best_format']} winners as Meta Ads tests."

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
        *,
        profile: Dict[str, Any],
        profile_audit: Dict[str, Any],
        metrics_summary: Dict[str, Any],
        post_analyses: List[Dict[str, Any]],
        internal_alignment: Dict[str, Any],
        competitor_benchmark: Dict[str, Any],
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
        fallback_bio = f"{brand} | {tagline}\nBuilt for {icp_name}\nDM 'START' or tap below -> {target_link}"

        if GeminiProvider.is_configured():
            compact_posts = [
                {"type": p["media_type"], "pillar": p["pillar"], "hook": p["hook_preview"][:80], "er_pct": p["engagement_rate_pct"], "saves": p["saved"], "cta": p["cta_type"]}
                for p in post_analyses[:15]
            ]
            prompt = (
                f"Audit Instagram @{profile['username']} with Complete 360° Analysis (Growth, Engagement, Leads, Meta Ads Whitelisting; followers={profile['followers_count']}).\n"
                f"Competitor delta: {competitor_benchmark['opportunity_gap']}.\n"
                f"Internal Synergy: {internal_alignment['paid_social_synergy']} | {internal_alignment['landing_page_gap']}\n"
                f"Notes: {internal_notes}\nPosts: {compact_posts}\n"
                "Return strict JSON: {executive_summary, suggested_bio, priority_actions: [{priority, area, recommendation, expected_impact}], next_7_posts: [{day, format, pillar, hook, cta}]}."
            )
            llm_res, _ = GeminiProvider.generate_json(prompt=prompt, system_instruction="You are a Socialinsider-grade Instagram Strategist & AI CMO.")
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
        best_win = metrics_summary.get("best_posting_windows") or []
        win_txt = f"{best_win[0]['day']} ({best_win[0]['slot']} UTC)" if best_win else "Tue/Thu 12:00-16:00"
        exec_summary = (
            f"@{profile['username']} was benchmarked across {metrics_summary['post_count']} posts & Stories "
            f"(avg ER {metrics_summary['avg_engagement_rate_pct']:.2f}%, save rate {metrics_summary['avg_save_rate_pct']:.2f}%, "
            f"{metrics_summary['posts_per_week']} posts/wk). {competitor_benchmark['opportunity_gap']} "
            f"{best_fmt} leads performance, while {100 - cta_cov:.0f}% of feed posts miss an explicit CTA."
        )
        actions = [
            {"priority": "P0", "area": "Bio & Link-in-Bio Conversion", "recommendation": f"Point bio URL to tracked CAPI page ({target_link}) and include DM keyword CTA.", "expected_impact": "+25-40% tracked bio conversions"},
            {"priority": "P0", "area": "Format & Timing Optimization", "recommendation": f"Shift 70% of cadence to 30-60s {best_fmt} & save-heavy Carousels during peak slot {win_txt}; cut {worst_fmt} filler.", "expected_impact": "+1.8x reach & save rate"},
            {"priority": "P1", "area": "Creative Studio Hook Sync", "recommendation": f"Test internal winning hook organically: '{unused[0]}'" if unused else "Front-load pain-point & proof numbers inside first 125 chars.", "expected_impact": "+30% caption expansion & hold rate"},
            {"priority": "P1", "area": "Stories Lead Funnel", "recommendation": "Pair every Carousel/Reel with a 2-frame Story featuring a Poll + DM trigger to capture warm replies.", "expected_impact": "2-3x DM conversations"},
            {"priority": "P2", "area": "Paid Whitelisting (Meta Ads)", "recommendation": internal_alignment["paid_social_synergy"], "expected_impact": "Lower blended CPA on winning organic hooks"},
        ]
        return {
            "executive_summary": exec_summary,
            "suggested_bio": fallback_bio,
            "priority_actions": actions,
            "next_7_posts": self._default_next_7_posts(brand, icp_name, best_fmt, top_hooks),
            "amplification_plan": self._build_amplification_plan(post_analyses, internal_ctx),
        }

    def _default_next_7_posts(self, brand: str, icp_name: str, best_fmt: str, top_hooks: List[str]) -> List[Dict[str, str]]:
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
        winners = [p for p in sorted(analyses, key=lambda x: x["weighted_score"], reverse=True) if p["compliance_ok"] and p["media_type"] != "STORIES"][:3]
        return [
            {
                "post_id": p["id"],
                "media_type": p["media_type"],
                "hook_preview": p["hook_preview"],
                "engagement_rate_pct": p["engagement_rate_pct"],
                "recommended_action": f"Boost in Meta Ads ($25-$50/day) targeting {internal_ctx['icps'][0]['name'] if internal_ctx.get('icps') else 'lookalike buyers'}",
            }
            for p in winners
        ]

    def _compute_overall_score(self, profile_audit: Dict[str, Any], metrics_summary: Dict[str, Any], internal_alignment: Dict[str, Any]) -> int:
        raw = profile_audit["bio_score"] * 0.22 + metrics_summary["engagement_score"] * 0.34 + metrics_summary["hook_cta_score"] * 0.24 + internal_alignment["alignment_score"] * 0.20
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
        cb = metrics_summary.get("competitor_benchmark") or {}
        lines = [
            f"# Instagram Page Intelligence Report: @{profile['username']}",
            "",
            f"- **Brand Workspace:** {internal_ctx['brand_name']} | **Analysis Scope:** Complete 360° Intelligence | **Source:** `{data_source}`",
            f"- **Followers:** {profile['followers_count']:,} | **Items Analyzed:** {metrics_summary['post_count']} | **Cadence:** {metrics_summary['posts_per_week']}/wk",
            f"- **Overall Score:** **{scorecard['overall_score']}/100 (Grade {scorecard['grade']})**",
            f"- **Granular Rates:** Avg ER (Followers): **{metrics_summary['avg_engagement_rate_pct']}%** | ER by Reach: **{metrics_summary['avg_er_by_reach_pct']}%** | Save Rate: **{metrics_summary['avg_save_rate_pct']}%** | Share Rate: **{metrics_summary['avg_share_rate_pct']}%**",
            "",
            f"> {ingest_note}",
            "",
            "## 1. Executive Summary & Bio Rewrite",
            recommendations.get("executive_summary", ""),
            "",
            "```text",
            recommendations.get("suggested_bio", ""),
            "```",
            "",
            "## 2. Competitor Benchmarking Matrix",
            f"{cb.get('opportunity_gap', '')}",
            "",
            "| Account | Followers | Posts Analyzed | Avg ER % | Save Rate % | Best Format | Top Pillar | Source |",
            "|---|---:|---:|---:|---:|---|---|---|",
            f"| **@{profile['username']} (You)** | {profile['followers_count']:,} | {metrics_summary['post_count']} | **{metrics_summary['avg_engagement_rate_pct']}%** | {metrics_summary['avg_save_rate_pct']}% | {metrics_summary['best_format']} | - | {data_source} |",
        ]
        for comp in cb.get("competitors", []):
            lines.append(
                f"| @{comp['handle']} | {comp['followers_count']:,} | {comp['post_count']} | {comp['avg_er_pct']}% | {comp['avg_save_rate_pct']}% | {comp['best_format']} | {comp['top_pillar']} | {comp['data_source']} |"
            )

        lines += [
            "",
            "## 3. Format, Stories & Hashtag SEO Intelligence",
            f"- **Stories Retention:** {metrics_summary['stories_summary']['count']} Stories | Avg Completion: {metrics_summary['stories_summary']['avg_completion_pct']}% | Replies: {metrics_summary['stories_summary']['total_replies']}",
            "- **Best Posting Windows:** " + (", ".join(f"{w['day']} {w['slot']} ({w['avg_er_pct']}% ER)" for w in metrics_summary.get("best_posting_windows", [])) or "N/A"),
            "",
            "| Format | Count | Avg ER % | Save Rate % | Industry ER % |",
            "|---|---:|---:|---:|---:|",
        ]
        ind_map = {r["format"]: r["industry_er_pct"] for r in metrics_summary.get("industry_benchmarks", [])}
        for fmt, st in metrics_summary.get("format_breakdown", {}).items():
            lines.append(f"| {fmt} | {st['count']} | {st['avg_er_pct']}% | {st['avg_save_rate_pct']}% | {ind_map.get(fmt, '-')}% |")

        lines += [
            "",
            "## 4. Internal Contagious Alignment & Priority Actions",
            f"- **Paid Synergy:** {internal_alignment['paid_social_synergy']}",
            f"- **Landing Page Funnel:** {internal_alignment['landing_page_gap']}",
        ]
        if internal_notes:
            lines.append(f"- **User Context:** {internal_notes}")
        for act in recommendations.get("priority_actions", []):
            lines.append(f"- **[{act.get('priority')}] {act.get('area')}:** {act.get('recommendation')} *(Impact: {act.get('expected_impact')})*")

        lines += [
            "",
            f"## 5. Full Post-by-Post Audit ({len(post_analyses)} items)",
            "| # | Type | Pillar | Sentiment | Likes | Comments | Saves | Shares | ER % | Hook Score | Tier | Action |",
            "|---:|---|---|---|---:|---:|---:|---:|---:|---:|---|---|",
        ]
        for p in post_analyses:
            lines.append(
                f"| {p['index']} | {p['media_type']} | {p['pillar']} | {p['sentiment']} | {p['like_count']} | {p['comments_count']} | {p['saved']} | {p['shares']} | {p['engagement_rate_pct']}% | {p['hook_score']} | {p['tier']} | {p['recommendation'].replace('|', '/')} |"
            )
        return "\n".join(lines)
