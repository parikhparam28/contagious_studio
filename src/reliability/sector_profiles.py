"""
src/reliability/sector_profiles.py - Multi-Sector Knowledge Profiles
Encodes sector-specific structural physics, replenishment cycles, critical failure modes,
and prior boundaries for enterprise multi-tenant deployments.
"""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

SectorType = Literal[
    "cpg_fmcg",
    "ecommerce_d2c",
    "b2b_saas",
    "automotive_durables",
    "fintech_finance",
    "general_retail",
    "national_cpg",
]


class SectorConfig(BaseModel):
    """Structural configuration parameters for a specific industry sector."""
    sector_name: str
    description: str
    replenishment_weeks: int = Field(2, description="Expected consumer replenishment cycle length")
    typical_adstock_l_max: int = Field(8, description="Maximum meaningful adstock carryover weeks")
    primary_vulnerabilities: List[str] = Field(default_factory=list)
    requires_acv: bool = Field(False, description="Whether physical retail distribution (ACV) is mandatory")
    requires_buybox: bool = Field(False, description="Whether marketplace Buy Box tracking is needed")
    requires_telemetry: bool = Field(False, description="Whether web/checkout telemetry is critical")
    funnel_stages: List[str] = Field(default_factory=list)
    recommended_exploration_rate: float = Field(0.15, description="Epsilon-greedy budget exploration reserve")


SECTOR_PROFILES: Dict[SectorType, SectorConfig] = {
    "cpg_fmcg": SectorConfig(
        sector_name="CPG / FMCG (Packaged Goods & Grocery)",
        description="High-frequency, low ticket purchases driven by physical retail shelf space and couponing.",
        replenishment_weeks=2,
        typical_adstock_l_max=4,
        primary_vulnerabilities=[
            "Pantry loading after trade promotions",
            "Retailer ACV store expansion misattributed to ad spend",
            "Out-of-stock warehouse bottlenecks",
        ],
        requires_acv=True,
        requires_buybox=False,
        requires_telemetry=False,
        funnel_stages=["Shelf_Presence", "Store_Grab", "Checkout_Purchase"],
        recommended_exploration_rate=0.10,
    ),
    "ecommerce_d2c": SectorConfig(
        sector_name="E-Commerce & Direct-to-Consumer",
        description="Digital catalog sales with rapid conversion feedback, platform ad auctions, and payment friction.",
        replenishment_weeks=4,
        typical_adstock_l_max=8,
        primary_vulnerabilities=[
            "Marketplace Buy Box hijacking by 3P resellers",
            "Checkout latency and payment gateway drops",
            "Ad auction bid inflation (CPM spikes)",
            "Post-holiday return rates",
        ],
        requires_acv=False,
        requires_buybox=True,
        requires_telemetry=True,
        funnel_stages=["Impressions", "Clicks", "Carts", "Orders"],
        recommended_exploration_rate=0.15,
    ),
    "b2b_saas": SectorConfig(
        sector_name="B2B Enterprise & SaaS",
        description="Long consultative sales cycles, high AOV, pipeline velocity, and multi-touch lead nurturing.",
        replenishment_weeks=24,
        typical_adstock_l_max=16,
        primary_vulnerabilities=[
            "Severe conversion latency (right-truncation across 60-90 day cycles)",
            "Multi-stakeholder attribution confounding",
            "Zero retail distribution footprint",
            "Renewal/churn dynamics distorting new-acquisition ROI",
        ],
        requires_acv=False,
        requires_buybox=False,
        requires_telemetry=True,
        funnel_stages=["Impressions", "MQL", "SQL", "Opportunity", "Closed_Won"],
        recommended_exploration_rate=0.20,
    ),
    "automotive_durables": SectorConfig(
        sector_name="Automotive & Durable Goods",
        description="High-ticket, infrequent purchases highly sensitive to financing rates and model-year releases.",
        replenishment_weeks=104,
        typical_adstock_l_max=24,
        primary_vulnerabilities=[
            "Extreme Osborne purchase freeze before new model years",
            "Interest rate and credit underwriting elasticity",
            "Dealer network inventory stocking lags",
        ],
        requires_acv=False,
        requires_buybox=False,
        requires_telemetry=False,
        funnel_stages=["Awareness", "Test_Drive_Lead", "Dealer_Visit", "Financed_Purchase"],
        recommended_exploration_rate=0.10,
    ),
    "fintech_finance": SectorConfig(
        sector_name="Financial Services & FinTech",
        description="Credit cards, loans, and investment apps sensitive to underwriting approval rates and regulatory shifts.",
        replenishment_weeks=12,
        typical_adstock_l_max=10,
        primary_vulnerabilities=[
            "Underwriting approval rate shifts (credit score cutoffs)",
            "Macro interest rate policy shocks",
            "Regulatory compliance constraints",
        ],
        requires_acv=False,
        requires_buybox=False,
        requires_telemetry=True,
        funnel_stages=["Ad_Views", "App_Install", "KYC_Submission", "Approved_Account"],
        recommended_exploration_rate=0.15,
    ),
    "general_retail": SectorConfig(
        sector_name="General Omnichannel Retail",
        description="Blended online and brick-and-mortar retail operations.",
        replenishment_weeks=3,
        typical_adstock_l_max=6,
        primary_vulnerabilities=[
            "Omnichannel spatial leakage (online media driving in-store visits)",
            "Payday cashflow liquidity cycles",
        ],
        requires_acv=True,
        requires_buybox=True,
        requires_telemetry=True,
        funnel_stages=["Impressions", "Store_or_Site_Visits", "Carts", "Purchases"],
        recommended_exploration_rate=0.12,
    ),
}

# Alias national_cpg to cpg_fmcg
SECTOR_PROFILES["national_cpg"] = SECTOR_PROFILES["cpg_fmcg"]


class SectorDetector:
    """Auto-detects the company's sector from tabular column signatures."""

    @classmethod
    def detect(cls, df_columns: List[str]) -> SectorType:
        cols_lower = [c.lower() for c in df_columns]

        # B2B indicators
        if any(k in cols_lower for k in ["mql", "sql", "pipeline", "arr", "mrr", "contract", "lead"]):
            return "b2b_saas"

        # FinTech indicators
        if any(k in cols_lower for k in ["kyc", "approval_rate", "credit_score", "loan", "underwriting"]):
            return "fintech_finance"

        # Automotive / Durable indicators
        if any(k in cols_lower for k in ["dealer", "test_drive", "model_year", "vin", "financing_apr"]):
            return "automotive_durables"

        # CPG indicators
        if any(k in cols_lower for k in ["acv", "acv_pct", "store_count", "facings", "shelf"]):
            return "cpg_fmcg"

        # E-Commerce indicators
        if any(k in cols_lower for k in ["buybox", "buy_box", "add_to_cart", "carts", "checkout_latency"]):
            return "ecommerce_d2c"

        return "general_retail"
