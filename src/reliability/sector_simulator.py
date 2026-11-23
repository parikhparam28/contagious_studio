"""
src/reliability/sector_simulator.py - Multi-Sector Synthetic Data & Stress-Test Simulator
Generates calibrated datasets for CPG, E-Commerce, B2B SaaS, Automotive, and FinTech
to stress-test causal isolation against sector-specific failure modes.
"""

import os
from typing import Dict
import numpy as np
import pandas as pd


def generate_cpg_fmcg_data(n_weeks: int = 104, seed: int = 42) -> pd.DataFrame:
    """
    CPG/FMCG dataset:
    - High frequency weekly sales
    - Retail distribution (ACV %) changes
    - Stockout rate spikes during supply bottlenecks
    - High trade promo discounting with post-promo pantry loading borrowing
    - Stealth competitor discount shock
    """
    np.random.seed(seed)
    dates = pd.date_range("2024-01-01", periods=n_weeks, freq="W-MON")

    t = np.arange(n_weeks)
    trend = 50000 + 150 * t
    seasonality = 8000 * np.sin(2 * np.pi * t / 52.14)

    # Marketing Levers
    tv_ads = np.maximum(0, 15000 + 4000 * np.sin(2 * np.pi * t / 26) + np.random.normal(0, 2000, n_weeks))
    trade_promo = np.random.choice([0.0, 0.1, 0.2, 0.35], size=n_weeks, p=[0.5, 0.25, 0.15, 0.1])
    price = 4.99 * (1.0 - trade_promo)
    digital_ads = np.random.gamma(shape=5.0, scale=1200.0, size=n_weeks)

    # Retail Operations
    acv_pct = np.clip(0.72 + 0.16 * (t / max(1, n_weeks)) + np.random.normal(0, 0.02, n_weeks), 0.60, 0.95)
    stockout_rate = np.random.beta(a=1, b=30, size=n_weeks)
    
    # Stockout disruption window
    so_start = int(0.38 * n_weeks)
    so_end = min(so_start + 3, n_weeks)
    if so_end > so_start:
        stockout_rate[so_start:so_end] = np.linspace(0.35, 0.25, so_end - so_start)

    # Stealth competitor shock
    competitor_shock = np.zeros(n_weeks)
    shk_start = int(0.52 * n_weeks)
    shk_end = min(shk_start + 4, n_weeks)
    if shk_end > shk_start:
        competitor_shock[shk_start:shk_end] = -9500.0

    # Adstock carryover
    tv_adstock = np.zeros(n_weeks)
    for i in range(n_weeks):
        tv_adstock[i] = tv_ads[i] + (0.45 * tv_adstock[i - 1] if i > 0 else 0)

    # Pantry loading dip
    pantry_dip = np.zeros(n_weeks)
    for i in range(1, n_weeks):
        if trade_promo[i - 1] >= 0.20:
            pantry_dip[i] += 4000.0 * trade_promo[i - 1]
        if i > 1 and trade_promo[i - 2] >= 0.25:
            pantry_dip[i] += 2500.0 * trade_promo[i - 2]

    # True Latent Demand
    latent_demand = (
        trend
        + seasonality
        + 0.55 * tv_adstock
        + 1.8 * digital_ads
        + trade_promo * 45000.0
        - (price - 4.99) * 12000.0
        - pantry_dip
        + competitor_shock
    )

    observed_sales = latent_demand * acv_pct * (1.0 - stockout_rate)
    observed_sales = np.maximum(5000.0, observed_sales + np.random.normal(0, 1500, n_weeks))

    return pd.DataFrame({
        "date": dates,
        "revenue_sales": np.round(observed_sales, 2),
        "lever_tv_ads": np.round(tv_ads, 2),
        "lever_digital_ads": np.round(digital_ads, 2),
        "lever_trade_promo": np.round(trade_promo, 3),
        "lever_price": np.round(price, 2),
        "acv_pct": np.round(acv_pct, 4),
        "stockout_rate": np.round(stockout_rate, 4),
    })


def generate_ecommerce_d2c_data(n_weeks: int = 104, seed: int = 101) -> pd.DataFrame:
    """
    E-Commerce/D2C dataset:
    - Paid media auction (Meta, Google, TikTok, Influencer)
    - Marketplace Buy Box losses (reseller undercuts)
    - Website telemetry friction (Black Friday checkout latency spikes)
    - Cart additions vs final orders funnel
    """
    np.random.seed(seed)
    dates = pd.date_range("2024-01-01", periods=n_weeks, freq="W-MON")
    t = np.arange(n_weeks)

    trend = 35000 + 100 * t
    q4_spike = 25000 * np.exp(-0.5 * ((t % 52 - 47) / 2.0) ** 2)

    # Marketing Levers
    meta_ads = np.maximum(0, 12000 + np.random.normal(0, 3000, n_weeks) + q4_spike * 0.4)
    google_search = np.maximum(0, 10000 + np.random.normal(0, 2000, n_weeks) + q4_spike * 0.3)
    tiktok_ads = np.maximum(0, 5000 + 3000 * np.sin(2 * np.pi * t / 12) + np.random.normal(0, 1500, n_weeks))
    influencer_spend = np.random.choice([0, 0, 5000, 15000], size=n_weeks, p=[0.7, 0.15, 0.1, 0.05])

    # Buy Box share
    buy_box_share = np.clip(np.random.beta(a=35, b=2, size=n_weeks), 0.70, 0.99)
    bb_start = int(0.55 * n_weeks)
    bb_end = min(bb_start + 5, n_weeks)
    if bb_end > bb_start:
        buy_box_share[bb_start:bb_end] = np.linspace(0.55, 0.70, bb_end - bb_start)

    # Checkout latency ms
    checkout_latency_ms = np.clip(300 + np.random.gamma(shape=3.0, scale=40.0, size=n_weeks), 200, 3500)
    spike_idx = min(47, n_weeks - 1)
    checkout_latency_ms[spike_idx] = 2850.0

    # Funnel generation
    traffic_clicks = 20000 + 0.8 * meta_ads + 1.2 * google_search + 0.9 * tiktok_ads
    cart_rate = 0.08 * (1.0 - np.clip((checkout_latency_ms - 500) / 4000.0, 0.0, 0.6))
    carts = traffic_clicks * cart_rate
    checkout_conversion = 0.42 * buy_box_share

    orders = carts * checkout_conversion
    aov = 75.0 + np.random.normal(0, 2.0, n_weeks)
    revenue = orders * aov

    return pd.DataFrame({
        "date": dates,
        "revenue_sales": np.round(revenue, 2),
        "lever_meta_ads": np.round(meta_ads, 2),
        "lever_google_search": np.round(google_search, 2),
        "lever_tiktok_ads": np.round(tiktok_ads, 2),
        "lever_influencer_spend": np.round(influencer_spend, 2),
        "buybox_share": np.round(buy_box_share, 4),
        "checkout_latency_ms": np.round(checkout_latency_ms, 1),
        "carts": np.round(carts, 0),
    })


def generate_b2b_saas_data(n_weeks: int = 104, seed: int = 202) -> pd.DataFrame:
    """
    B2B Enterprise SaaS dataset:
    - Long sales cycle: 12-16 weeks between marketing touch and ARR recognition
    - Multi-touch pipeline: Content -> Paid LinkedIn -> SDR Outbound -> MQL -> SQL -> Closed ARR
    - Osborne effect: Pre-announcement of v3.0 freezes enterprise procurement until release
    """
    np.random.seed(seed)
    dates = pd.date_range("2024-01-01", periods=n_weeks, freq="W-MON")
    t = np.arange(n_weeks)

    # Marketing Levers
    linkedin_ads = np.maximum(0, 8000 + 2000 * np.sin(2 * np.pi * t / 26) + np.random.normal(0, 1500, n_weeks))
    sdr_outbound = np.maximum(0, 15000 + np.random.normal(0, 2500, n_weeks))
    content_syndication = np.maximum(0, 6000 + np.random.normal(0, 1000, n_weeks))
    field_events = np.random.choice([0, 12000, 35000], size=n_weeks, p=[0.75, 0.20, 0.05])

    # Lead generation
    mql = 150 + 0.008 * linkedin_ads + 0.005 * sdr_outbound + 0.012 * content_syndication + np.random.normal(0, 15, n_weeks)
    sql = 0.35 * mql + 0.002 * field_events + np.random.normal(0, 5, n_weeks)

    arr_baseline = 120000 + 400 * t
    quarterly_budget_flush = 40000 * (t % 13 == 12)

    # Lagged impact
    pipeline_impact = np.zeros(n_weeks)
    for i in range(min(12, n_weeks), n_weeks):
        lagged_sqls = np.mean(sql[max(0, i - 16):max(0, i - 10)])
        pipeline_impact[i] = lagged_sqls * 2200.0

    # Osborne effect
    osborne_freeze = np.ones(n_weeks)
    osb_start = int(0.65 * n_weeks)
    osb_mid = min(osb_start + 6, n_weeks)
    osb_end = min(osb_mid + 4, n_weeks)
    if osb_mid > osb_start:
        osborne_freeze[osb_start:osb_mid] = np.linspace(0.45, 0.65, osb_mid - osb_start)
    if osb_end > osb_mid:
        osborne_freeze[osb_mid:osb_end] = np.linspace(1.40, 1.15, osb_end - osb_mid)

    revenue_arr = (arr_baseline + pipeline_impact + quarterly_budget_flush) * osborne_freeze
    revenue_arr += np.random.normal(0, 6000, n_weeks)

    return pd.DataFrame({
        "date": dates,
        "revenue_sales": np.round(revenue_arr, 2),
        "lever_linkedin_ads": np.round(linkedin_ads, 2),
        "lever_sdr_outbound": np.round(sdr_outbound, 2),
        "lever_content_syndication": np.round(content_syndication, 2),
        "lever_field_events": np.round(field_events, 2),
        "mql": np.round(mql, 1),
        "sql": np.round(sql, 1),
    })


def generate_automotive_durables_data(n_weeks: int = 104, seed: int = 303) -> pd.DataFrame:
    """
    Automotive & Durable Goods dataset:
    - Multi-quarter consumer consideration cycle
    - Extreme sensitivity to auto loan APR (macro interest rates)
    - Model year changeover freeze
    - Dealer co-op ad matching and foot traffic visits
    """
    np.random.seed(seed)
    dates = pd.date_range("2024-01-01", periods=n_weeks, freq="W-MON")
    t = np.arange(n_weeks)

    financing_apr = 4.5 + 3.7 * (t / max(1, n_weeks)) + np.random.normal(0, 0.15, n_weeks)

    national_tv = np.maximum(0, 45000 + 15000 * np.sin(2 * np.pi * t / 52) + np.random.normal(0, 5000, n_weeks))
    dealer_coop_ads = np.maximum(0, 25000 + np.random.normal(0, 4000, n_weeks))
    digital_tier3 = np.maximum(0, 18000 + np.random.normal(0, 3000, n_weeks))

    carryover_tv = np.zeros(n_weeks)
    for i in range(n_weeks):
        carryover_tv[i] = national_tv[i] + (0.75 * carryover_tv[i - 1] if i > 0 else 0)

    model_year_freeze = np.ones(n_weeks)
    offsets = [32, 84] if n_weeks > 84 else [int(0.6 * n_weeks)]
    for y_off in offsets:
        if y_off + 4 <= n_weeks:
            model_year_freeze[y_off:y_off + 4] = [0.65, 0.55, 0.50, 0.70]
        if y_off + 8 <= n_weeks:
            model_year_freeze[y_off + 4:y_off + 8] = [1.35, 1.30, 1.20, 1.10]

    baseline_units = 1800 - (financing_apr - 5.0) * 85.0
    units_sold = (
        baseline_units
        + 0.008 * carryover_tv
        + 0.012 * dealer_coop_ads
        + 0.015 * digital_tier3
    ) * model_year_freeze + np.random.normal(0, 35, n_weeks)

    revenue_sales = np.maximum(200.0, units_sold) * 38500.0

    return pd.DataFrame({
        "date": dates,
        "revenue_sales": np.round(revenue_sales, 2),
        "lever_national_tv": np.round(national_tv, 2),
        "lever_dealer_coop_ads": np.round(dealer_coop_ads, 2),
        "lever_digital_tier3": np.round(digital_tier3, 2),
        "financing_apr": np.round(financing_apr, 2),
        "dealer_visits": np.round(np.maximum(100.0, units_sold * 4.2 + np.random.normal(0, 80, n_weeks)), 0),
    })


def generate_fintech_lending_data(n_weeks: int = 104, seed: int = 404) -> pd.DataFrame:
    """
    FinTech & Lending dataset:
    - High-velocity digital acquisition (SEM, Affiliates, Brand)
    - Underwriting credit policy risk shifts (approval rate tightening)
    - Macro interest rate policy hikes
    - KYC funnel attrition
    """
    np.random.seed(seed)
    dates = pd.date_range("2024-01-01", periods=n_weeks, freq="W-MON")
    t = np.arange(n_weeks)

    sem_paid_search = np.maximum(0, 30000 + np.random.normal(0, 4000, n_weeks))
    affiliate_spend = np.maximum(0, 20000 + np.random.normal(0, 3000, n_weeks))
    brand_sponsorship = np.random.choice([0, 15000, 50000], size=n_weeks, p=[0.7, 0.2, 0.1])

    cut_idx = int(0.45 * n_weeks)
    approval_rate = np.clip(0.48 - 0.12 * (t >= cut_idx) + np.random.normal(0, 0.02, n_weeks), 0.20, 0.60)
    fed_rate = 2.5 + 2.5 * (t / max(1, n_weeks)) + np.random.normal(0, 0.05, n_weeks)

    applications = 1200 + 0.04 * sem_paid_search + 0.03 * affiliate_spend + 0.01 * brand_sponsorship
    funded_loans = applications * approval_rate
    loan_volume_usd = funded_loans * 12500.0 + np.random.normal(0, 25000, n_weeks)

    return pd.DataFrame({
        "date": dates,
        "revenue_sales": np.round(loan_volume_usd, 2),
        "lever_sem_search": np.round(sem_paid_search, 2),
        "lever_affiliate_spend": np.round(affiliate_spend, 2),
        "lever_brand_sponsorship": np.round(brand_sponsorship, 2),
        "approval_rate": np.round(approval_rate, 4),
        "kyc_applications": np.round(applications, 0),
        "fed_funds_rate": np.round(fed_rate, 2),
    })


def generate_all_sector_datasets(output_dir: str = "data/sectors") -> Dict[str, str]:
    """Generates and writes all 5 sector datasets to disk."""
    os.makedirs(output_dir, exist_ok=True)
    paths = {}

    generators = {
        "cpg_fmcg": generate_cpg_fmcg_data,
        "ecommerce_d2c": generate_ecommerce_d2c_data,
        "b2b_saas": generate_b2b_saas_data,
        "automotive_durables": generate_automotive_durables_data,
        "fintech_finance": generate_fintech_lending_data,
    }

    for sector, gen_func in generators.items():
        df = gen_func()
        filepath = os.path.join(output_dir, f"{sector}.csv")
        df.to_csv(filepath, index=False)
        paths[sector] = filepath

    return paths
