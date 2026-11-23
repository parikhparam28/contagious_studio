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


if __name__ == "__main__":
    main()
