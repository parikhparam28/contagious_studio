"""
src/platform/models.py - Typed Domain Contracts for Autonomous AI CMO Platform
"""

from __future__ import annotations
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


PLAN_TIERS: Dict[str, Dict[str, Any]] = {
    "starter": {
        "name": "Starter",
        "monthly_price_usd": 99,
        "monthly_credits": 8000,
        "ad_spend_fee_pct": 15.0,
        "overage_per_credit_usd": 0.02,
    },
    "pro": {
        "name": "Pro",
        "monthly_price_usd": 199,
        "monthly_credits": 20000,
        "ad_spend_fee_pct": 10.0,
        "overage_per_credit_usd": 0.02,
    },
    "ultimate": {
        "name": "Ultimate",
        "monthly_price_usd": 299,
        "monthly_credits": 40000,
        "ad_spend_fee_pct": 5.0,
        "overage_per_credit_usd": 0.02,
    },
}


class ProductOffer(BaseModel):
    name: str
    price_usd: float = 49.0
    description: str
    key_benefits: List[str] = Field(default_factory=list)


class ICPPersona(BaseModel):
    name: str
    demographics: str
    pain_points: List[str] = Field(default_factory=list)
    buying_triggers: List[str] = Field(default_factory=list)


class BrandKit(BaseModel):
    workspace_id: str
    brand_name: str
    domain_url: str
    tagline: str
    tone_of_voice: str
    colors: List[str] = Field(default_factory=lambda: ["#0F172A", "#F59E0B", "#FFFFFF"])
    fonts: List[str] = Field(default_factory=lambda: ["Inter", "Space Grotesk"])
    products: List[ProductOffer] = Field(default_factory=list)
    icps: List[ICPPersona] = Field(default_factory=list)
    competitors: List[str] = Field(default_factory=list)
    banned_claims: List[str] = Field(default_factory=lambda: ["100% guaranteed cure", "risk-free financial return"])


class StoryboardScene(BaseModel):
    scene_number: int
    start_sec: float
    end_sec: float
    shot_type: str
    visual_direction: str
    spoken_line: str
    caption_overlay: str


class CreativeAsset(BaseModel):
    id: str
    workspace_id: str
    title: str
    format: str  # ugc_video | static_ad | carousel | ctv_spot | motion_ad
    aspect_ratio: str = "9:16"
    actor_name: str = "Maya (UGC Creator)"
    voice_style: str = "Warm & Energetic"
    hook_text: str
    body_script: str
    cta_text: str
    storyboard: List[StoryboardScene] = Field(default_factory=list)
    media_url: str
    thumbnail_url: Optional[str] = None
    qa_score: int = 95
    qa_notes: List[str] = Field(default_factory=list)
    provider_mode: str = "sandbox"
    credits_cost: int = 40
    status: str = "ready"
    created_at: str = ""


class ChannelStrategyItem(BaseModel):
    channel: str
    allocation_pct: float
    daily_budget_usd: float
    monthly_budget_usd: float
    rationale: str
    projected_cpa_usd: float
    projected_roas: float


class GuardrailVerdict(BaseModel):
    allowed: bool
    requires_human_approval: bool = False
    reasons: List[str] = Field(default_factory=list)
    policy_checks: Dict[str, bool] = Field(default_factory=dict)
