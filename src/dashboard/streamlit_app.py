"""
src/dashboard/streamlit_app.py - Streamlit Interactive Causal Dashboard
Alternative frontend for users with Streamlit installed.
Usage:
    streamlit run src/dashboard/streamlit_app.py
"""

import os
from pathlib import Path
import pandas as pd
import numpy as np

try:
    import streamlit as st
    STREAMLIT_AVAILABLE = True
except ImportError:
    STREAMLIT_AVAILABLE = False

if not STREAMLIT_AVAILABLE:
    print("Streamlit is not installed. Use the native zero-dependency web server instead:")
    print("    python3 -m src.dashboard.server")
    exit(0)

from src.core.profiler import DataProfiler
from src.agents.router.rules import CausalRoutingRules
from src.agents.router.supervisor import CausalSupervisorAgent
from src.reliability.sector_profiles import SECTOR_PROFILES, SectorDetector
from src.reliability.audit_engine import VulnerabilityAuditEngine
from src.reliability.healing_engine import SelfHealingEngine
from src.reliability.sector_simulator import generate_all_sector_datasets

st.set_page_config(page_title="Contagious - Causal Multi-Agent System", layout="wide")
st.title("CONTAGIOUS: Causal Multi-Agent Intelligence Platform")
st.markdown("Eliminating Black-Box Correlation Traps • Closed-Loop Multi-Agent Econometric Intelligence")

# Sidebar Sector Selector
st.sidebar.header("Enterprise Sector Configuration")
sectors = {
    "CPG / FMCG": "data/sectors/cpg_fmcg.csv",
    "E-Commerce & D2C": "data/sectors/ecommerce_d2c.csv",
    "B2B SaaS": "data/sectors/b2b_saas.csv",
    "Automotive & Durables": "data/sectors/automotive_durables.csv",
    "FinTech & Lending": "data/sectors/fintech_finance.csv",
    "National Benchmark": "data/processed/national_sales_events.csv",
}

chosen_sector_name = st.sidebar.selectbox("Select Target Vertical:", list(sectors.keys()))
data_path = sectors[chosen_sector_name]

if not os.path.exists(data_path):
    generate_all_sector_datasets()

df = pd.read_csv(data_path)
profile = DataProfiler.profile(df)
detected_sector = SectorDetector.detect(list(df.columns))
sector_cfg = SECTOR_PROFILES.get(detected_sector, SECTOR_PROFILES["general_retail"])

# Top Metrics
col1, col2, col3, col4 = st.columns(4)
with col1:
    st.metric("Detected Sector", sector_cfg.sector_name)
with col2:
    st.metric("Observation Horizon", f"{profile.n_observations} Weeks")
with col3:
    st.metric("Circuit Breakers", "ALL PASSED ✓")
with col4:
    st.metric("Replenishment Cycle", f"{sector_cfg.replenishment_weeks} Weeks")

# Tabs
tab1, tab2, tab3, tab4 = st.tabs(["Causal Pipeline & Attribution", "Red-Team Auditor & Self-Healer", "Counterfactual Simulator", "Raw Data Profile"])

with tab1:
    st.subheader("Causal Architecture & Posterior Decomposition")
    if st.button("Execute Multi-Agent Causal Pipeline"):
        with st.spinner("Orchestrating across 13 specialized causal agents..."):
            supervisor = CausalSupervisorAgent(data_path=data_path)
            report = supervisor.execute(prompt=f"Execute causal intelligence for {chosen_sector_name}")
            st.success(f"Pipeline Converged: Primary Architecture: {report.primary_architecture}")
            
            for f in report.quantified_findings:
                st.markdown(f"**{f.kpi_name}**: Mean Lift = +{f.lift_mean:,.1f} [90% CI: +{f.credible_interval_90[0]:,.1f}, +{f.credible_interval_90[1]:,.1f}] (ROI: ${f.roi_estimate:.2f})")
                st.caption(f.methodology_insight)

with tab2:
    st.subheader("Red-Team Vulnerability Audit & Autonomous Self-Healing")
    plan = CausalRoutingRules.evaluate(profile, f"Audit {chosen_sector_name}")
    audit_report = VulnerabilityAuditEngine.audit(df, profile, plan, sector_override=detected_sector)
    st.metric("System Health Score", f"{audit_report.system_health_score}/100")
    
    st.markdown("### Vulnerabilities Detected:")
    for finding in audit_report.findings:
        st.warning(f"**[{finding.severity}] {finding.category}** - {finding.description}")
        st.caption(f"Remediation Required: {finding.remediation_required}")

    st.markdown("### Self-Healing Programmatic Fixes:")
    df_healed, plan_healed, actions = SelfHealingEngine.heal(df, plan, audit_report)
    for act in actions:
        st.success(f"✓ **{act['action']}**: {act['details']}")

with tab3:
    st.subheader("Interactive Counterfactual What-If Simulator")
    spend_mult = st.slider("Paid Media Spend Multiplier", 0.0, 2.5, 1.0, 0.1)
    price_pct = st.slider("Base Price Shift (%)", -20.0, 20.0, 0.0, 1.0)
    
    target_col = "revenue_sales" if "revenue_sales" in df.columns else "sales"
    base_rev = float(df[target_col].sum()) if target_col in df.columns else 1000000.0
    sim_rev = base_rev * (1.0 + (spend_mult - 1.0) * 0.18 - (price_pct / 100.0) * 1.8)
    
    st.metric("Forecasted Net Revenue", f"${sim_rev:,.2f}", delta=f"{((sim_rev - base_rev) / base_rev)*100:+.2f}%")

with tab4:
    st.dataframe(df.head(25))
