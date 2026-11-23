# Contagious: Causal Multi-Agent Sales & External Event Intelligence

A production-grade, multi-agent causal inference and Marketing Mix Modeling (MMM) system. It combines structural time-series decomposition, Double Machine Learning (DML), Bayesian attribution, and discrete shock counterfactual estimation to eliminate black-box correlation traps.

---

## 1. System Architecture

```
[User Analytical Prompt + Sales Data (CSV/Parquet)]
                         │
                         ▼
┌────────────────────────────────────────────────────────┐
│ 1. Deterministic Data Profiler (src/core/profiler.py)   │
│    - Observations, Frequency, Duration                 │
│    - Geographic Granularity (Single vs. Multi-Geo)     │
│    - Collinearity Matrix (|r| > 0.75)                  │
│    - Operational Shifts (ACV, Buy Box, Telemetry)      │
└────────────────────────┬───────────────────────────────┘
                         │ (DataProfile Contract)
                         ▼
┌────────────────────────────────────────────────────────┐
│ 2. Causal Supervisor & Sentinel Router                 │
│    (src/agents/router/supervisor.py)                   │
│    - Stage 0: Structural Sentinel Pre-Processing       │
│    - Evaluates Causal Routing Matrix (rules.py)        │
│    - Constructs ExecutionPlan (Ordered Steps & Handoffs│
└────────────────────────┬───────────────────────────────┘
                         │
        ┌────────────────┼────────────────┐
        ▼                ▼                ▼
┌──────────────┐  ┌──────────────┐  ┌──────────────┐
│  env-bayes   │  │   env-geo    │  │    env-ml    │
│  - Papilon   │  │   - Google   │  │  - Meta      │
│  - CausalPy  │  │     Meridian │  │    Robyn     │
│  - DoWhy /   │  │              │  │  - DeepCausal│
│    EconML    │  │              │  │    MMM       │
│  - PyMC-     │  │              │  │              │
│    Marketing │  │              │  │              │
└───────┬──────┘  └──────┬───────┘  └──────┬───────┘
        │                │                 │
        └────────────────┼─────────────────┘
                         ▼
┌────────────────────────────────────────────────────────┐
│ 3. Closed-Loop Reliability & Self-Healing Engine       │
│    - Red-Team System Auditor: Factor contamination,    │
│      starvation loops, Kalman over-tracking, Goodhart  │
│    - Autonomous Self-Healer: OLS projection unbiasing  │
│      (r = 0.85 -> 0.0000), sector parameter injection  │
└────────────────────────┬───────────────────────────────┘
                         │
                         ▼
┌────────────────────────────────────────────────────────┐
│ 4. Interactive Web UI & Executive Synthesis            │
│    - Live DAG Viewer & Attribution Waterfall Chart     │
│    - What-If Counterfactual Simulator with Saturation  │
│    - Real-time Health Scores & Remediation Terminal    │
└────────────────────────────────────────────────────────┘
```

---

## 2. Agent Roster & Specialist Responsibilities

| Agent Identifier | Underlying Library | Target Env | Primary Analytical Role |
| :--- | :--- | :--- | :--- |
| `structural_sentinel_agent` | **PyMC / Scipy** | `env-bayes` | Stage 0: Bounded Tobit demand unbiasing (capped at $+3\sigma$), retail ACV normalization, Buy Box media discounting, and pantry borrowing kernels. |
| `carryover_discovery_agent` | **Papilon** | `env-bayes` | Hypothesis testing on adstock decay shapes (Geometric vs. Weibull delayed peak) via Bayes factors. |
| `causal_shock_agent` | **CausalPy** | `env-bayes` | Interrupted Time Series / Synthetic Control counterfactuals for discrete shocks (competitor stockouts, sudden policies). |
| `elasticity_agent` | **DoWhy / EconML** | `env-bayes` | Double Machine Learning (DML) to estimate unbiased price and promo elasticity under high collinearity. |
| `bayesian_mmm_agent` | **PyMC-Marketing** | `env-bayes` | Core Bayesian time-series decomposition for national / single-region datasets with Fourier seasonality and Hill saturation. |
| `geo_meridian_agent` | **Google Meridian** | `env-geo` | Hierarchical Bayesian MMM for multi-region datasets (`geo_count >= 5`) with territorial pooling and organic search controls. |
| `neural_dag_agent` | **DeepCausalMMM** | `env-ml` | GRU neural network with causal DAG structure discovery to identify non-linear cross-channel synergies. |
| `ml_benchmark_agent` | **Meta Robyn** | `env-ml` | Fast Nevergrad evolutionary search on Ridge regression to sanity-check Bayesian posterior means. |
| `latent_factor_agent` | **FAVAR (SVD)** | `env-ml` | Extracts dynamic latent factors from cross-series residuals to isolate stealth unrecorded competitor discounts. |
| `regime_shift_agent` | **Kalman Filter** | `env-bayes` | Bayesian CUSUM change-point detection & adaptive state-space Kalman filter for Black Swan regime breaks. |
| `funnel_disentangler_agent` | **Funnel DML** | `env-ml` | Multi-stage conditional chain rule isolating simultaneous Day-1 launches (packaging -> CTR, website -> cart, price -> checkout). |
| `system_auditor_agent` | **Audit Engine** | `env-bayes` | Probes for factor contamination, channel starvation, Kalman over-tracking, and Goodhart's law gaming. |
| `self_healer_agent` | **Healing Engine**| `env-bayes` | Programmatically purges factor contamination via OLS projection ($r \to 0.0000$), injects sector physics, and reserves exploration. |

---

## 3. Multi-Sector Knowledge Profiles

Contagious auto-detects and adapts to five enterprise industry verticals:

1. **CPG / FMCG** (`data/sectors/cpg_fmcg.csv`):
   - High-frequency grocery, retail distribution expansion (ACV %), warehouse stockouts, and pantry loading replenishment loops.
2. **E-Commerce & D2C** (`data/sectors/ecommerce_d2c.csv`):
   - Marketplace Buy Box losses to 3P resellers, checkout latency spikes (Black Friday crashes), and cart abandonment funnels.
3. **B2B SaaS** (`data/sectors/b2b_saas.csv`):
   - Long lagged sales cycles (12-16 week contract recognition), multi-touch lead pipelines (MQL -> SQL -> ARR), and pre-launch Osborne slumps.
4. **Automotive & Durables** (`data/sectors/automotive_durables.csv`):
   - Multi-quarter consideration, extreme sensitivity to auto loan APR interest rates, and annual model-year changeover freezes.
5. **FinTech & Lending** (`data/sectors/fintech_finance.csv`):
   - Macro interest rates (Fed policy hikes), underwriting credit policy score shifts, and KYC approval funnels.

---

## 4. Quickstart Guide

### Step 1: Run the Interactive Web UI Dashboard
Launch the zero-dependency, real-time web dashboard (interactive DAG, waterfall attribution, health gauge, and counterfactual simulator):
```bash
python3 main.py --dashboard
# Or specify a custom port:
python3 main.py --dashboard --port 8080
```
Open **`http://localhost:8080`** in any web browser.

### Step 2: Run Multi-Sector Stress-Test Benchmarks
Stress-test all 5 industry verticals through the auditor and self-healing engine:
```bash
python3 main.py --benchmarks
```

### Step 3: Check Isolated Virtual Environments
Verify the status of physical isolated virtual environments and live libraries:
```bash
python3 main.py --check-envs
# To provision virtual environments:
bash environments/setup_environments.sh
```

### Step 4: Execute Interactive CLI Queries
```bash
# Query national sales with competitor shock
python3 main.py --data data/processed/national_sales_events.csv \
  --prompt "What was the exact causal lift from the competitor outage in June 2025, and how did our ad spend perform?"

# Run with proactive Red-Team audit and self-healing
python3 main.py --data data/sectors/cpg_fmcg.csv --audit-heal

# Preview execution plan for any sector
python3 main.py --data data/sectors/b2b_saas.csv --plan-only
```

### Step 5: Run Full Test Suite & Orchestration
```bash
bash orchestration/run_all.sh
```

---

## 5. Mathematical Circuit Breakers

Contagious strictly enforces hard econometric safety gates before fitting:
- **Sample Horizon Gate**: Rejects datasets with $N < 52$ rows to guarantee identifiable annual Fourier seasonality cycles.
- **Collinearity Lockout Gate**: Blocks naive linear regression when $|r(X_i, X_j)| \ge 0.75$, mandating upstream orthogonalization or Double Machine Learning.
- **Bounded Demand Reconstruction**: Reconstructs censored stockout demand capped at $\text{RollingBaseline} + 3\sigma$, eliminating small-base division spikes.
- **MCMC Numerical Gate**: Rejects MCMC posterior chains with Gelman-Rubin $\hat{R} > 1.05$ or Effective Sample Size (ESS) $< 300$.
