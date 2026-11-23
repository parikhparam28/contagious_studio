# Contagious: Causal Multi-Agent Sales & External Event Intelligence

A production-grade, multi-agent causal inference and Marketing Mix Modeling (MMM) system. It combines structural time-series decomposition, Double Machine Learning (DML), Bayesian attribution, and discrete shock counterfactual estimation.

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
│    - Collinearity Detection (|r| > 0.75)               │
│    - Event Sparsity & Missingness Rates                │
└────────────────────────┬───────────────────────────────┘
                         │ (DataProfile Contract)
                         ▼
┌────────────────────────────────────────────────────────┐
│ 2. Causal Supervisor / Router Agent                    │
│    (src/agents/router/supervisor.py)                   │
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
│ 3. Triangulation & Synthesis Engine                    │
│    - Cross-checks Bayesian posteriors vs. ML baselines │
│    - Flags Divergences (>20%) & prior dominance        │
│    - Compiles Executive Causal Synthesis Report        │
└────────────────────────────────────────────────────────┘
```

---

## 2. Agent Roster & Specialist Responsibilities

| Agent Identifier | Underlying Library | Isolated Env | Primary Analytical Role |
| :--- | :--- | :--- | :--- |
| `carryover_discovery_agent` | **Papilon** | `env-bayes` | Hypothesis testing on adstock decay shapes (Geometric vs. Weibull delayed peak) via Bayes factors. |
| `causal_shock_agent` | **CausalPy** | `env-bayes` | Interrupted Time Series / Synthetic Control counterfactuals for discrete shocks (competitor stockouts, sudden policies). |
| `elasticity_agent` | **DoWhy / EconML** | `env-bayes` | Double Machine Learning (DML) to estimate unbiased price and promo elasticity under high collinearity. |
| `bayesian_mmm_agent` | **PyMC-Marketing** | `env-bayes` | Core Bayesian time-series decomposition for national / single-region datasets with Fourier seasonality and Hill saturation. |
| `geo_meridian_agent` | **Google Meridian** | `env-geo` | Hierarchical Bayesian MMM for multi-region datasets (`geo_count >= 5`) with territorial pooling and organic search controls. |
| `neural_dag_agent` | **DeepCausalMMM** | `env-ml` | GRU neural network with causal DAG structure discovery to identify non-linear cross-channel synergies. |
| `ml_benchmark_agent` | **Meta Robyn** | `env-ml` | Fast Nevergrad evolutionary search on Ridge regression to sanity-check Bayesian posterior means. |

---

## 3. Directory Layout

```
Contagious/
├── main.py                      # Interactive CLI entrypoint
├── pyproject.toml               # Project packaging configuration
├── README.md                    # System architecture & documentation
├── configs/                     # Prior configurations and model settings
├── data/
│   ├── raw/                     # Immutable raw source extracts
│   ├── processed/               # Canonical processed datasets
│   └── sample_generator.py      # Synthetic sales & event generator with ground truth
├── artifacts/                   # JSON handoff artifacts and model checkpoints
├── src/
│   ├── core/
│   │   ├── schemas.py           # Pydantic models for DataProfile, PlanStep, ExecutionPlan, AgentArtifact
│   │   └── profiler.py          # Deterministic data profiler
│   ├── agents/
│   │   ├── base.py              # BaseCausalAgent abstract class & AgentRegistry
│   │   ├── router/
│   │   │   ├── rules.py         # Deterministic routing matrix
│   │   │   ├── prompts.py       # LLM planning system prompts
│   │   │   └── supervisor.py    # CausalSupervisorAgent implementation
│   │   └── specialists/         # Specialist agent implementations (7 libraries)
│   └── adapters/
│       ├── runner.py            # Cross-environment subprocess bridge
│       └── mocks/               # Self-contained runnable mock adapters for instant verification
└── tests/
    ├── test_profiler.py         # Unit tests for data profiling
    ├── test_router.py           # Unit tests for routing and agent combinations
    └── test_pipeline.py         # Integration test for end-to-end multi-agent execution
```

---

## 4. Quickstart Guide

### Step 1: Generate Synthetic Data
```bash
python3 data/sample_generator.py
```
This generates:
- `data/processed/national_sales_events.csv` (104 weekly observations, single geo)
- `data/processed/multigeo_sales_events.csv` (624 weekly observations across 6 regions)

### Step 2: Run Unit & Integration Tests
```bash
python3 tests/test_profiler.py
python3 tests/test_router.py
python3 tests/test_pipeline.py
```

### Step 3: Run Interactive CLI Queries
```bash
# Query a discrete external shock on national sales
python3 main.py --data data/processed/national_sales_events.csv \
  --prompt "What was the exact causal lift from the competitor outage in June 2025, and how did our ad spend perform?"

# Plan-only preview for multi-geo sales
python3 main.py --data data/processed/multigeo_sales_events.csv \
  --prompt "Decompose regional sales trends across all states and compare with Meta Robyn" \
  --plan-only

# List all registered specialist agents
python3 main.py --list-agents
```

---

## 5. How to Add a New Specialist Agent

Adding a new agent takes 3 simple steps:

1. **Create the agent class** in `src/agents/specialists/your_new_agent.py`:
   ```python
   from src.agents.base import BaseCausalAgent, AgentRegistry
   from src.core.schemas import AgentArtifact, DataProfile

   @AgentRegistry.register
   class MyNewCausalAgent(BaseCausalAgent):
       name = "my_new_agent"
       library = "your_library_name"
       environment = "env-bayes"  # or env-geo, env-ml
       description = "Solves specific causal problem X."

       def can_handle(self, profile: DataProfile, prompt: str) -> bool:
           return "keyword_x" in prompt.lower()

       def execute(self, data_path, role, upstream_artifact=None, parameters=None) -> AgentArtifact:
           # Execute algorithm or subprocess runner
           ...
   ```

2. **Register it in `src/agents/specialists/__init__.py`**:
   ```python
   from src.agents.specialists.your_new_agent import MyNewCausalAgent
   __all__ = [..., "MyNewCausalAgent"]
   ```

3. **Add routing trigger rule** in `src/agents/router/rules.py` if you want the supervisor to automatically schedule it based on data profile flags or user prompts.
