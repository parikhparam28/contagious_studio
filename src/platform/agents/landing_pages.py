"""
src/platform/agents/landing_pages.py - AI Landing Page & Conversion Rate Optimization Agent
Generates high-converting HTML5 landing pages with Brand Kit styling, UTM + Pixel/CAPI tracking,
and serves them live at /p/<slug>.
"""

from __future__ import annotations
import html as html_lib
import re
import time
import uuid
from typing import Any, Dict, Optional

from src.platform.db import PlatformDatabase
from src.platform.providers import GeminiProvider


class LandingPageAgent:
    """Synthesizes and publishes message-matched landing pages with conversion instrumentation."""

    name = "landing_page_agent"

    def __init__(self, db: PlatformDatabase):
        self.db = db

    def generate_and_publish(
        self,
        workspace_id: str,
        icp_name: Optional[str] = None,
        offer_hook: Optional[str] = None,
        campaign_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        t0 = time.time()
        ws_bundle = self.db.get_workspace(workspace_id)
        ws = ws_bundle["workspace"]
        brand = ws_bundle.get("brand_kit") or {
            "brand_name": ws["name"],
            "tagline": "Built for fast measurable growth.",
            "colors": ["#0F172A", "#F59E0B", "#FFFFFF"],
            "products": [{"name": ws["name"], "price_usd": 49.0, "description": "Flagship solution", "key_benefits": ["Fast setup", "Proven ROI", "30-day guarantee"]}],
            "icps": [{"name": "Growth Buyers", "pain_points": ["Wasted ad spend"], "buying_triggers": ["Risk-free trial"]}],
        }

        icps = brand.get("icps") or [{"name": "Primary Buyers", "pain_points": ["Slow results"], "buying_triggers": ["Instant proof"]}]
        target_icp = icp_name or icps[0]["name"]
        product = (brand.get("products") or [{}])[0]
        product_name = product.get("name") or brand["brand_name"]
        price_usd = product.get("price_usd", 49.0)
        benefits = product.get("key_benefits") or ["Clinically inspired formula", "Ships within 24 hours", "60-day money-back guarantee"]

        copy = self._generate_copy(brand, product_name, target_icp, offer_hook)
        page_id = f"pg_{uuid.uuid4().hex[:10]}"
        slug_base = re.sub(r"[^a-z0-9]+", "-", f"{brand['brand_name']}-{target_icp}".lower()).strip("-")[:32]
        slug = f"{slug_base}-{page_id[-4:]}"
        pixel_id = f"px_{workspace_id}_{page_id[-6:]}"

        html_doc = self._render_html(
            page_id=page_id,
            workspace_id=workspace_id,
            campaign_id=campaign_id or "",
            pixel_id=pixel_id,
            brand_name=brand["brand_name"],
            colors=brand.get("colors", ["#0F172A", "#F59E0B", "#FFFFFF"]),
            headline=copy["headline"],
            subheadline=copy["subheadline"],
            cta_text=copy["cta_text"],
            benefits=benefits,
            price_usd=price_usd,
            icp_name=target_icp,
        )

        page = self.db.save_landing_page(
            {
                "id": page_id,
                "workspace_id": workspace_id,
                "slug": slug,
                "title": f"{brand['brand_name']} — {target_icp}",
                "icp_name": target_icp,
                "headline": copy["headline"],
                "subheadline": copy["subheadline"],
                "cta_text": copy["cta_text"],
                "html_content": html_doc,
                "pixel_id": pixel_id,
                "status": "published",
            }
        )

        duration_ms = int((time.time() - t0) * 1000)
        self.db.log_agent_run(
            workspace_id=workspace_id,
            agent_name=self.name,
            workflow_name="landing_page_publish",
            status="completed",
            summary=f"Published live landing page /p/{slug} for ICP '{target_icp}' with Pixel {pixel_id}.",
            input_data={"icp_name": target_icp, "offer_hook": offer_hook},
            output_data={"page_id": page_id, "slug": slug, "url": f"/p/{slug}"},
            duration_ms=duration_ms,
        )
        page_meta = {k: v for k, v in page.items() if k != "html_content"}
        page_meta["live_url"] = f"/p/{slug}"
        return page_meta

    def _generate_copy(self, brand: Dict[str, Any], product_name: str, icp_name: str, offer_hook: Optional[str]) -> Dict[str, str]:
        prompt = (
            f"Generate conversion landing page copy JSON with keys: headline, subheadline, cta_text.\n"
            f"Brand: {brand['brand_name']}, Product: {product_name}, ICP: {icp_name}, Hook: {offer_hook or brand.get('tagline', '')}"
        )
        res, _ = GeminiProvider.generate_json(prompt=prompt, system_instruction="You are a CRO copywriter.")
        if isinstance(res, dict) and res.get("headline"):
            return {
                "headline": str(res["headline"])[:120],
                "subheadline": str(res.get("subheadline", brand.get("tagline", "")))[:220],
                "cta_text": str(res.get("cta_text", "Claim Your Offer Now"))[:45],
            }
        headline = offer_hook.strip() if offer_hook and offer_hook.strip() else f"{product_name}: Built Specifically for {icp_name}"
        return {
            "headline": headline[:110],
            "subheadline": brand.get("tagline") or f"Experience measurable results with {brand['brand_name']}, backed by our 60-day guarantee.",
            "cta_text": f"Get {product_name} Now",
        }

    def _render_html(
        self,
        page_id: str,
        workspace_id: str,
        campaign_id: str,
        pixel_id: str,
        brand_name: str,
        colors: list,
        headline: str,
        subheadline: str,
        cta_text: str,
        benefits: list,
        price_usd: float,
        icp_name: str,
    ) -> str:
        bg = colors[0] if len(colors) > 0 else "#0F172A"
        accent = colors[1] if len(colors) > 1 else "#F59E0B"
        esc = html_lib.escape
        benefit_items = "".join(f"<li><span class='chk'>&#10003;</span> {esc(str(b))}</li>" for b in benefits[:4])
        value_cents = int(round(float(price_usd) * 100))
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{esc(brand_name)} | {esc(headline)}</title>
  <style>
    :root {{ --bg: {esc(bg)}; --accent: {esc(accent)}; }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: Inter, -apple-system, BlinkMacSystemFont, sans-serif; }}
    body {{ background: #090d16; color: #f8fafc; line-height: 1.6; }}
    .nav {{ max-width: 1040px; margin: 0 auto; padding: 20px 24px; display: flex; justify-content: space-between; align-items: center; }}
    .brand {{ font-weight: 800; font-size: 1.2rem; color: var(--accent); letter-spacing: 0.04em; }}
    .pill {{ background: rgba(255,255,255,0.08); padding: 6px 14px; border-radius: 999px; font-size: 0.8rem; color: #cbd5e1; }}
    .hero {{ max-width: 1040px; margin: 28px auto; padding: 48px 24px; display: grid; grid-template-columns: 1.2fr 0.8fr; gap: 36px; align-items: center; }}
    @media (max-width: 820px) {{ .hero {{ grid-template-columns: 1fr; }} }}
    h1 {{ font-size: clamp(2rem, 4vw, 3.1rem); line-height: 1.15; margin-bottom: 18px; }}
    .sub {{ font-size: 1.12rem; color: #cbd5e1; margin-bottom: 24px; }}
    ul.benefits {{ list-style: none; margin-bottom: 28px; display: grid; gap: 10px; }}
    ul.benefits li {{ display: flex; align-items: center; gap: 10px; color: #e2e8f0; }}
    .chk {{ color: var(--accent); font-weight: 900; }}
    .card {{ background: #111827; border: 1px solid rgba(255,255,255,0.12); border-radius: 20px; padding: 28px; box-shadow: 0 20px 50px rgba(0,0,0,0.45); }}
    .price {{ font-size: 2.2rem; font-weight: 800; color: #fff; margin: 8px 0 18px; }}
    input {{ width: 100%; padding: 12px 14px; margin-bottom: 12px; border-radius: 10px; border: 1px solid #334155; background: #0f172a; color: #fff; }}
    button {{ width: 100%; padding: 14px 18px; border-radius: 12px; border: none; background: var(--accent); color: #0f172a; font-weight: 800; font-size: 1rem; cursor: pointer; }}
    button:hover {{ filter: brightness(1.06); }}
    .status {{ margin-top: 12px; font-size: 0.88rem; color: #34d399; min-height: 22px; }}
    .meta {{ max-width: 1040px; margin: 0 auto 48px; padding: 0 24px; font-size: 0.8rem; color: #64748b; }}
  </style>
</head>
<body>
  <nav class="nav">
    <div class="brand">{esc(brand_name)}</div>
    <div class="pill">Tailored for {esc(icp_name)}</div>
  </nav>
  <main class="hero">
    <section>
      <h1>{esc(headline)}</h1>
      <p class="sub">{esc(subheadline)}</p>
      <ul class="benefits">{benefit_items}</ul>
    </section>
    <aside class="card">
      <div style="font-size:0.85rem;color:#94a3b8;text-transform:uppercase;letter-spacing:0.08em;">Limited Launch Offer</div>
      <div class="price">${price_usd:.0f}</div>
      <form id="lead-form">
        <input type="email" id="email" placeholder="Enter your email to claim offer" required />
        <button type="submit">{esc(cta_text)}</button>
      </form>
      <div id="conv-status" class="status"></div>
    </aside>
  </main>
  <footer class="meta">Instrumented with Contagious CAPI Pixel ({esc(pixel_id)}) • Server-Side Conversion Tracking Active</footer>
  <script>
    (function() {{
      const params = new URLSearchParams(window.location.search);
      const utm = {{
        utm_source: params.get('utm_source') || 'direct',
        utm_campaign: params.get('utm_campaign') || '{esc(campaign_id)}',
        pixel_id: '{esc(pixel_id)}'
      }};
      fetch('/api/v1/track', {{
        method: 'POST',
        headers: {{'Content-Type': 'application/json'}},
        body: JSON.stringify({{
          workspace_id: '{esc(workspace_id)}',
          landing_page_id: '{esc(page_id)}',
          campaign_id: '{esc(campaign_id)}' || null,
          event_name: 'page_view',
          value_cents: 0,
          utm: utm
        }})
      }}).catch(() => {{}});

      document.getElementById('lead-form').addEventListener('submit', function(e) {{
        e.preventDefault();
        fetch('/api/v1/track', {{
          method: 'POST',
          headers: {{'Content-Type': 'application/json'}},
          body: JSON.stringify({{
            workspace_id: '{esc(workspace_id)}',
            landing_page_id: '{esc(page_id)}',
            campaign_id: '{esc(campaign_id)}' || null,
            event_name: 'purchase',
            value_cents: {value_cents},
            utm: utm
          }})
        }}).then(r => r.json()).then(() => {{
          document.getElementById('conv-status').textContent = 'Offer claimed! Conversion event fired to CAPI & Analytics.';
        }});
      }});
    }})();
  </script>
</body>
</html>"""
