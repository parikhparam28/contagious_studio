"""
src/platform/agents/brand_intel.py - Brand & ICP Intelligence Agent
Crawls a product URL, extracts visual palette/metadata/copy, and synthesizes a structured Brand Kit.
"""

from __future__ import annotations
import html
import re
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse
import httpx

from src.platform.db import PlatformDatabase
from src.platform.providers import GeminiProvider


class BrandIntelAgent:
    """Extracts Brand DNA, product offers, ICP personas, and competitor angles from a URL or prompt."""

    name = "brand_intel_agent"

    def __init__(self, db: PlatformDatabase):
        self.db = db

    def analyze_url(
        self,
        workspace_id: str,
        domain_url: str,
        monthly_budget_usd: float = 3000.0,
        primary_goal: str = "purchases",
        autopilot_mode: str = "bounded_autopilot",
        business_description: str = "",
    ) -> Dict[str, Any]:
        t0 = time.time()
        clean_url = domain_url.strip()
        if clean_url and not clean_url.startswith(("http://", "https://")):
            clean_url = "https://" + clean_url

        scraped = self._scrape_site(clean_url)
        brand_kit = self._synthesize_brand_kit(clean_url, scraped, business_description)

        budget_cents = max(10000, int(round(monthly_budget_usd * 100)))
        target_cpa_cents = 2800 if primary_goal == "purchases" else (1800 if primary_goal == "leads" else 900)
        target_roas = 3.4 if primary_goal == "purchases" else 2.8

        ws_bundle = self.db.upsert_workspace_and_brand(
            workspace_id=workspace_id,
            name=brand_kit["brand_name"],
            domain_url=clean_url,
            monthly_budget_cents=budget_cents,
            autopilot_mode=autopilot_mode,
            primary_goal=primary_goal,
            target_cpa_cents=target_cpa_cents,
            target_roas=target_roas,
            brand_kit=brand_kit,
        )

        duration_ms = int((time.time() - t0) * 1000)
        self.db.log_agent_run(
            workspace_id=workspace_id,
            agent_name=self.name,
            workflow_name="brand_onboarding",
            status="completed",
            summary=f"Extracted Brand DNA for {brand_kit['brand_name']} ({len(brand_kit['icps'])} ICPs, {len(brand_kit['products'])} offers).",
            input_data={"domain_url": clean_url, "monthly_budget_usd": monthly_budget_usd},
            output_data={"brand_name": brand_kit["brand_name"], "scraped_live": scraped["live_fetched"]},
            duration_ms=duration_ms,
        )
        return ws_bundle

    def _scrape_site(self, url: str) -> Dict[str, Any]:
        parsed = urlparse(url)
        host = (parsed.netloc or parsed.path or "brand.com").replace("www.", "")
        fallback_name = host.split(".")[0].replace("-", " ").replace("_", " ").title() or "Nova Brand"
        info: Dict[str, Any] = {
            "live_fetched": False,
            "host": host,
            "fallback_name": fallback_name,
            "title": fallback_name,
            "description": "",
            "headings": [],
            "colors": ["#0F172A", "#F59E0B", "#FFFFFF"],
        }
        try:
            with httpx.Client(timeout=5.0, follow_redirects=True, headers={"User-Agent": "ContagiousCMOBot/1.0"}) as client:
                r = client.get(url)
                if r.status_code < 400 and r.text:
                    raw = r.text[:150000]
                    info["live_fetched"] = True
                    m_title = re.search(r"<title[^>]*>(.*?)</title>", raw, re.IGNORECASE | re.DOTALL)
                    if m_title:
                        info["title"] = html.unescape(re.sub(r"\s+", " ", m_title.group(1)).strip())[:90]
                    m_desc = re.search(
                        r'<meta[^>]+name=["\']description["\'][^>]+content=["\'](.*?)["\']',
                        raw,
                        re.IGNORECASE | re.DOTALL,
                    )
                    if m_desc:
                        info["description"] = html.unescape(m_desc.group(1).strip())[:240]
                    headings = re.findall(r"<h[12][^>]*>(.*?)</h[12]>", raw, re.IGNORECASE | re.DOTALL)
                    clean_h = [html.unescape(re.sub(r"<[^>]+>|\s+", " ", h)).strip() for h in headings]
                    info["headings"] = [h for h in clean_h if 4 <= len(h) <= 100][:5]
                    hexes = re.findall(r"#[0-9a-fA-F]{6}\b", raw)
                    uniq_hexes: List[str] = []
                    for hx in hexes:
                        up = hx.upper()
                        if up not in ("#FFFFFF", "#000000") and up not in uniq_hexes:
                            uniq_hexes.append(up)
                        if len(uniq_hexes) >= 2:
                            break
                    if uniq_hexes:
                        info["colors"] = uniq_hexes + ["#FFFFFF"]
        except Exception:
            pass
        return info

    def _synthesize_brand_kit(self, url: str, scraped: Dict[str, Any], extra_desc: str) -> Dict[str, Any]:
        prompt = (
            f"Analyze this business and produce JSON with keys: brand_name, tagline, tone_of_voice, "
            f"products (list of {{name, price_usd, description, key_benefits}}), "
            f"icps (list of {{name, demographics, pain_points, buying_triggers}}), "
            f"competitors (list of strings), banned_claims (list of strings).\n"
            f"URL: {url}\nTitle: {scraped['title']}\nMeta: {scraped['description']}\n"
            f"Headings: {scraped['headings']}\nExtra description: {extra_desc}"
        )
        llm_data, _mode = GeminiProvider.generate_json(
            prompt=prompt,
            system_instruction="You are a senior brand strategist building an executable marketing Brand Kit.",
        )
        if isinstance(llm_data, dict) and llm_data.get("brand_name") and llm_data.get("icps"):
            llm_data.setdefault("colors", scraped["colors"])
            llm_data.setdefault("fonts", ["Space Grotesk", "Inter"])
            return llm_data

        brand_name = (scraped["title"].split("|")[0].split("-")[0].strip() or scraped["fallback_name"])[:40]
        desc = extra_desc or scraped["description"] or f"High-converting flagship offering from {brand_name}."
        headline_cue = scraped["headings"][0] if scraped["headings"] else f"Upgrade your results with {brand_name}"
        return {
            "brand_name": brand_name,
            "tagline": headline_cue[:110],
            "tone_of_voice": "Direct, trustworthy, benefit-led, UGC-native",
            "colors": scraped["colors"],
            "fonts": ["Space Grotesk", "Inter"],
            "products": [
                {
                    "name": f"{brand_name} Core Offer",
                    "price_usd": 49.0,
                    "description": desc,
                    "key_benefits": [
                        "Fast time-to-value in under 7 days",
                        "Transparent pricing with zero lock-in",
                        "Backed by 30-day satisfaction guarantee",
                    ],
                }
            ],
            "icps": [
                {
                    "name": "High-Intent Early Adopters",
                    "demographics": "25-45 digital-native buyers actively comparing alternatives",
                    "pain_points": ["Overpriced legacy tools", "Slow onboarding and hidden fees"],
                    "buying_triggers": ["Clear ROI proof", "Authentic customer video demos"],
                },
                {
                    "name": "Growth-Focused Operators",
                    "demographics": "Founders and team leads seeking measurable efficiency",
                    "pain_points": ["Fragmented workflows", "Unclear attribution across channels"],
                    "buying_triggers": ["All-in-one automation", "Fast setup"],
                },
            ],
            "competitors": ["Legacy Incumbent A", "Agency Retainers"],
            "banned_claims": ["100% guaranteed results", "instant overnight miracle"],
        }
