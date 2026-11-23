"""
tests/test_advanced_causal.py - Unit & Integration Tests for Advanced Causal Solutions
Tests:
1. Dynamic Factor Engine (FAVAR for Unrecorded Omitted Variables)
2. Adaptive Regime Engine (BOCPD & Kalman Filter for Black Swans)
3. Funnel Disentangler (Multi-Stage Funnel for Simultaneous Day-1 Launches)
"""

import numpy as np
import pandas as pd
from src.advanced.latent_factor import DynamicFactorEngine
from src.advanced.regime_detection import AdaptiveRegimeEngine
from src.advanced.funnel_decomposition import FunnelDisentanglerEngine
from src.agents.router.supervisor import CausalSupervisorAgent


def test_latent_factor_omitted_variable():
    """
    Test that an unrecorded competitor shock affecting multiple series
    is successfully captured by the leading latent factor F_t.
    """
    n = 60
    np.random.seed(42)
    # Common unrecorded competitor discount blitz at weeks 25-27
    unrecorded_shock = np.zeros(n)
    unrecorded_shock[25:28] = -4.5  # Heavy negative hit on sales

    # 3 sales channels affected by the unrecorded shock
    ch1 = 1000 + 15 * np.random.normal(0, 1, n) + unrecorded_shock * 80
    ch2 = 800 + 12 * np.random.normal(0, 1, n) + unrecorded_shock * 60
    ch3 = 600 + 10 * np.random.normal(0, 1, n) + unrecorded_shock * 45

    df = pd.DataFrame({
        "date": pd.date_range("2024-01-01", periods=n, freq="W-MON"),
        "sales_online": ch1,
        "sales_retail": ch2,
        "sales_wholesale": ch3,
        "lever_ads": np.random.uniform(100, 200, n)
    })

    df_out, diag = DynamicFactorEngine.extract_latent_shocks(
        df=df,
        series_cols=["sales_online", "sales_retail", "sales_wholesale"],
        known_levers=["lever_ads"],
        n_factors=1
    )

    assert "latent_unobserved_shock_factor" in df_out.columns
    assert diag["variance_explained"] > 0.60, f"Expected >60% variance explained, got {diag['variance_explained']}"
    assert diag["unrecorded_shock_periods_count"] >= 2, "Must detect the unrecorded shock window"
    # The shock periods should be identified around index 25-27
    assert any(idx in [25, 26, 27] for idx in np.where(df_out["is_latent_shock_period"] == 1)[0])
    print(f"test_latent_factor_omitted_variable passed! (Variance explained: {diag['variance_explained']*100:.1f}%)")


def test_black_swan_regime_detection():
    """
    Test that a structural break (Black Swan shock) is detected and dynamic Kalman parameters adapt.
    """
    n = 80
    np.random.seed(42)
    # Pre-shock (weeks 0-39): baseline 10,000, ad efficiency = 3.0
    # Post-shock Black Swan (weeks 40-79): baseline collapses to 4,000, ad efficiency = 1.2
    ads = np.random.uniform(500, 1000, n)
    y = np.zeros(n)
    y[:40] = 10000 + 3.0 * ads[:40] + np.random.normal(0, 100, 40)
    y[40:] = 4000 + 1.2 * ads[40:] + np.random.normal(0, 100, 40)

    df = pd.DataFrame({
        "date": pd.date_range("2024-01-01", periods=n, freq="W-MON"),
        "sales": y,
        "lever_ads": ads
    })

    df_out, diag = AdaptiveRegimeEngine.process_regime_shift(
        df=df,
        target_col="sales",
        driver_cols=["lever_ads"]
    )

    assert diag["change_points_detected"] >= 1, "Must detect structural change point"
    cp = diag["change_point_indices"][0]
    # Change point should be detected very close to week 40
    assert 36 <= cp <= 44, f"Change point detected at {cp}, expected around 40"
    assert "structural_regime_id" in df_out.columns
    assert "dynamic_beta_lever_ads" in df_out.columns
    # Pre-shock dynamic beta should be significantly higher than post-shock dynamic beta
    beta_pre = df_out.loc[:35, "dynamic_beta_lever_ads"].mean()
    beta_post = df_out.loc[45:, "dynamic_beta_lever_ads"].mean()
    assert beta_pre > beta_post, f"Dynamic beta should adapt downwards (pre: {beta_pre}, post: {beta_post})"
    print(f"test_black_swan_regime_detection passed! (Change point at week {cp}, Beta pre: {beta_pre:.2f} -> post: {beta_post:.2f})")


def test_simultaneous_funnel_disentanglement():
    """
    Test that simultaneous Day-1 launches of:
    1. Packaging rebrand (+25% CTR)
    2. Website redesign (+30% Cart Rate)
    3. Price increase (+50% Price, elasticity -1.6)
    are cleanly disentangled to their respective funnel stages.
    """
    n = 60
    np.random.seed(42)
    # Day-1 simultaneous launch occurs at week 30
    simultaneous_flag = np.zeros(n, dtype=int)
    simultaneous_flag[30:] = 1

    impressions = np.random.normal(100000, 2000, n)
    # Packaging rebrand increases CTR by +25%
    base_ctr = 0.04
    ctr = base_ctr * (1.0 + 0.25 * simultaneous_flag) + np.random.normal(0, 0.001, n)
    clicks = impressions * ctr

    # Website redesign increases Cart Rate by +30%
    base_cart_rate = 0.20
    cart_rate = base_cart_rate * (1.0 + 0.30 * simultaneous_flag) + np.random.normal(0, 0.005, n)
    carts = clicks * cart_rate

    # Price increases from $20 to $30 (+50%)
    price = 20.0 + 10.0 * simultaneous_flag
    # Price elasticity on checkout conversion = -1.6
    base_checkout_rate = 0.15
    checkout_rate = base_checkout_rate * ((price / 20.0) ** -1.6) + np.random.normal(0, 0.002, n)
    orders = carts * checkout_rate
    revenue = orders * price

    df = pd.DataFrame({
        "date": pd.date_range("2024-01-01", periods=n, freq="W-MON"),
        "funnel_impressions": impressions,
        "funnel_clicks": clicks,
        "funnel_carts": carts,
        "funnel_orders": orders,
        "funnel_revenue": revenue,
        "lever_packaging_rebrand": simultaneous_flag,
        "lever_website_redesign": simultaneous_flag,
        "lever_price": price,
    })

    df_out, diag = FunnelDisentanglerEngine.disentangle_simultaneous_launches(df)

    pkg = diag["packaging_rebrand"]
    web = diag["website_redesign"]
    prc = diag["price_intervention"]

    # Verify that each simultaneous intervention was isolated to its true ground-truth stage
    assert 20.0 <= pkg["estimated_lift_pct"] <= 30.0, f"Expected ~25% packaging lift, got {pkg['estimated_lift_pct']}%"
    assert 25.0 <= web["estimated_lift_pct"] <= 35.0, f"Expected ~30% redesign lift, got {web['estimated_lift_pct']}%"
    assert -2.0 <= prc["estimated_elasticity"] <= -1.2, f"Expected ~ -1.6 elasticity, got {prc['estimated_elasticity']}"
    print(f"test_simultaneous_funnel_disentanglement passed! (Packaging: +{pkg['estimated_lift_pct']}%, Redesign: +{web['estimated_lift_pct']}%, Price Elasticity: {prc['estimated_elasticity']})")


def test_supervisor_advanced_routing():
    """
    Test that the supervisor dynamically routes and executes advanced agents
    when prompted with simultaneous launches, black swans, or unrecorded competitor shocks.
    """
    supervisor = CausalSupervisorAgent()
    data_path = "data/processed/national_sales_events.csv"
    prompt = (
        "Disentangle simultaneous packaging rebrand, website redesign, and price changes. "
        "Also detect any Black Swan regime breaks and unrecorded competitor blitzes."
    )

    result = supervisor.run_pipeline(data_path=data_path, prompt=prompt)
    plan = result["plan"]
    artifacts = result["artifacts"]

    agent_names = [s.agent_name for s in plan.steps]
    assert "funnel_disentangler_agent" in agent_names, "Must schedule funnel_disentangler_agent"
    assert "latent_factor_agent" in agent_names, "Must schedule latent_factor_agent"
    assert "regime_shift_agent" in agent_names, "Must schedule regime_shift_agent"

    summary = result["summary"]
    assert "Packaging Rebrand" in summary
    assert "Dynamic Factor Engine" in summary
    print("test_supervisor_advanced_routing passed!")


if __name__ == "__main__":
    test_latent_factor_omitted_variable()
    test_black_swan_regime_detection()
    test_simultaneous_funnel_disentanglement()
    test_supervisor_advanced_routing()
    print("All advanced causal tests passed successfully.")
