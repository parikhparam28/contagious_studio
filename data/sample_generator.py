"""
data/sample_generator.py - Realistic Synthetic Sales & Event Data Generator
Creates test datasets with known structural ground truth, adstock decay, saturation, and discrete external shocks.
"""

from pathlib import Path
import numpy as np
import pandas as pd


def generate_sales_data(
    start_date: str = "2024-01-01",
    n_weeks: int = 104,
    multi_geo: bool = False,
    random_seed: int = 42,
) -> pd.DataFrame:
    """Generates synthetic sales time series with injected causal structure."""
    np.random.seed(random_seed)
    dates = pd.date_range(start=start_date, periods=n_weeks, freq="W-MON")

    geos = ["US-CA", "US-NY", "US-TX", "US-FL", "US-IL", "US-WA"] if multi_geo else ["national"]
    records = []

    for geo in geos:
        # Base trend: slow linear growth
        t = np.arange(n_weeks)
        base_trend = 10000 + 15 * t + (500 if geo == "US-CA" else 0)

        # Annual Fourier Seasonality
        seasonality = 1200 * np.sin(2 * np.pi * t / 52.14) + 800 * np.cos(4 * np.pi * t / 52.14)

        # 1. Levers
        paid_search_raw = np.random.gamma(shape=3.0, scale=1000.0, size=n_weeks)
        promo_depth = np.random.choice([0.0, 0.05, 0.10, 0.15, 0.20], size=n_weeks, p=[0.6, 0.15, 0.12, 0.08, 0.05])
        price = 19.99 - 10.0 * promo_depth + np.random.normal(0, 0.2, size=n_weeks)

        # Adstock decay on paid search (lambda = 0.6)
        paid_search_adstocked = np.zeros(n_weeks)
        for i in range(n_weeks):
            paid_search_adstocked[i] = paid_search_raw[i] + (0.6 * paid_search_adstocked[i - 1] if i > 0 else 0)
        
        # Diminishing returns (Hill saturation: K=4000, alpha=1.2)
        paid_search_effect = 2500 * (paid_search_adstocked ** 1.2) / (4000 ** 1.2 + paid_search_adstocked ** 1.2)

        # Price elasticity effect (elasticity = -1.5)
        price_effect = -800 * ((price - 19.99) / 19.99)

        # 2. External Events
        # Recurring festival / holiday flags (weeks 47-51, week 26)
        festival_flag = np.array([1 if (w % 52 in [25, 26, 47, 48, 49, 50, 51]) else 0 for w in t])
        festival_effect = festival_flag * np.random.normal(2500, 200, size=n_weeks)

        # Weather anomaly
        temp_anomaly = np.random.normal(0, 3.5, size=n_weeks)
        weather_effect = temp_anomaly * 45.0

        # Discrete Competitor Outage Shock (Weeks 72 to 74, ~June 2025)
        competitor_outage = np.zeros(n_weeks)
        competitor_outage[72:75] = 1.0  # 3-week outage
        shock_effect = competitor_outage * 3800.0  # +3,800 units per week lift

        # Macroeconomic indicator
        cpi_delta = np.random.normal(0.002, 0.001, size=n_weeks)

        # Unobserved noise
        noise = np.random.normal(0, 400, size=n_weeks)

        # Total Sales
        sales = (
            base_trend
            + seasonality
            + paid_search_effect
            + price_effect
            + festival_effect
            + weather_effect
            + shock_effect
            + noise
        )
        sales = np.maximum(sales, 1000.0)

        for i in range(n_weeks):
            records.append({
                "date": dates[i].strftime("%Y-%m-%d"),
                "geo": geo,
                "sales": round(float(sales[i]), 1),
                "lever_paid_search": round(float(paid_search_raw[i]), 2),
                "lever_promo_depth": round(float(promo_depth[i]), 3),
                "lever_price": round(float(price[i]), 2),
                "event_festival_flag": int(festival_flag[i]),
                "event_temp_anomaly": round(float(temp_anomaly[i]), 2),
                "event_competitor_outage": int(competitor_outage[i]),
                "event_cpi_delta": round(float(cpi_delta[i]), 4),
            })

    return pd.DataFrame(records)


def generate_enterprise_data(
    start_date: str = "2024-01-01",
    n_weeks: int = 104,
    random_seed: int = 42,
) -> pd.DataFrame:
    """
    Generates an enterprise-grade dataset featuring operational frictions:
    - Real inventory stockout (OOS censoring)
    - Physical distribution expansion (ACV / store count)
    - Marketplace Buy Box ownership loss
    - Technical telemetry friction (checkout latency anomaly + payment auth drop)
    - Competitor pricing and Osborne pre-launch demand freezes
    """
    np.random.seed(random_seed)
    df = generate_sales_data(start_date=start_date, n_weeks=n_weeks, multi_geo=False, random_seed=random_seed)
    
    # 1. In-Stock Rate (OOS Censoring): Warehouse supply chain outage at weeks 40-42
    in_stock_rate = np.ones(n_weeks)
    in_stock_rate[40:43] = np.array([0.45, 0.35, 0.50])  # Only 35-50% in stock
    
    # Observed sales is constrained by available stock!
    raw_unconstrained_demand = df["sales"].copy()
    observed_sales = raw_unconstrained_demand * in_stock_rate

    # 2. Retail Footprint (ACV % & Store Count): Expand distribution from 50% to 80% at week 52
    acv_pct = np.zeros(n_weeks)
    store_count = np.zeros(n_weeks)
    for i in range(n_weeks):
        if i < 52:
            acv_pct[i] = 52.0 + np.random.normal(0, 0.5)
            store_count[i] = 1000 + int(np.random.normal(0, 10))
        else:
            acv_pct[i] = 82.0 + np.random.normal(0, 0.5)
            store_count[i] = 1600 + int(np.random.normal(0, 15))
    
    # Distribution expansion naturally scales unit volume
    distribution_multiplier = acv_pct / 52.0
    observed_sales = observed_sales * distribution_multiplier

    # 3. Buy Box Share (Amazon / Marketplace): 3P reseller hijacks listing at weeks 60-62
    buybox_share = np.full(n_weeks, 0.98)
    buybox_share[60:63] = np.array([0.45, 0.40, 0.55])
    # Buy Box loss also reduces 1P sales because clicks go to 3P seller
    observed_sales[60:63] = observed_sales[60:63] * buybox_share[60:63]

    # 4. Technical Telemetry: Checkout latency spike (week 28) and Payment auth failure (week 80)
    checkout_latency_ms = np.random.normal(650, 40, size=n_weeks)
    checkout_latency_ms[28] = 3400.0  # 3.4 second latency glitch!
    observed_sales[28] *= 0.78       # 22% conversion drop

    payment_auth_rate = np.random.normal(0.96, 0.01, size=n_weeks)
    payment_auth_rate[80] = 0.72     # 28% payment failure glitch!
    observed_sales[80] *= 0.75       # 25% checkout failure

    # 5. Competitor Pricing:
    competitor_price = 21.99 + np.random.normal(0, 0.4, size=n_weeks)
    # Competitor cuts price aggressively at week 70
    competitor_price[70:73] = 16.99

    # 6. New Product Launch & Osborne Effect: Version 2 launches at week 90
    new_product_launch = np.zeros(n_weeks, dtype=int)
    new_product_launch[90] = 1
    # Osborne slump: customers freeze purchases in weeks 87-89 waiting for V2
    observed_sales[87:90] *= np.array([0.85, 0.78, 0.70])

    # Assign to dataframe
    df["sales"] = np.round(observed_sales, 1)
    df["in_stock_rate"] = np.round(in_stock_rate, 3)
    df["acv_pct"] = np.round(acv_pct, 1)
    df["store_count"] = store_count.astype(int)
    df["buybox_share"] = np.round(buybox_share, 3)
    df["checkout_latency_ms"] = np.round(checkout_latency_ms, 1)
    df["payment_auth_rate"] = np.round(payment_auth_rate, 3)
    df["competitor_price"] = np.round(competitor_price, 2)
    df["new_product_launch"] = new_product_launch

    return df


def main():
    out_dir = Path(__file__).resolve().parent / "processed"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. National single-geo dataset
    df_national = generate_sales_data(multi_geo=False)
    p_national = out_dir / "national_sales_events.csv"
    df_national.to_csv(p_national, index=False)
    print(f"Generated national dataset: {p_national} ({len(df_national)} rows)")

    # 2. Multi-geo dataset (6 regions)
    df_multi = generate_sales_data(multi_geo=True)
    p_multi = out_dir / "multigeo_sales_events.csv"
    df_multi.to_csv(p_multi, index=False)
    print(f"Generated multi-geo dataset: {p_multi} ({len(df_multi)} rows)")

    # 3. Enterprise dataset with real operational dynamics
    df_enterprise = generate_enterprise_data()
    p_enterprise = out_dir / "enterprise_sales_events.csv"
    df_enterprise.to_csv(p_enterprise, index=False)
    print(f"Generated enterprise dataset: {p_enterprise} ({len(df_enterprise)} rows)")
    df_multi.to_csv(p_multi, index=False)
    print(f"Generated multi-geo dataset: {p_multi} ({len(df_multi)} rows)")


if __name__ == "__main__":
    main()
