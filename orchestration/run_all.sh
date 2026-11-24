#!/usr/bin/env bash
# orchestration/run_all.sh - Orchestrates setup and execution across isolated environments

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_ROOT"

echo "=========================================================="
echo "CONTAGIOUS: ORCHESTRATING CAUSAL MULTI-AGENT WORKFLOW"
echo "=========================================================="

# 1. Ensure sample data exists
if [ ! -f "data/processed/national_sales_events.csv" ]; then
    echo "[1/3] Generating synthetic datasets with ground truth..."
    python3 data/sample_generator.py
else
    echo "[1/3] Datasets verified."
fi

# 2. Run Test Suite
echo "[2/4] Executing Comprehensive Mathematical & Reliability Test Suite..."
export PYTHONPATH=.
python3 tests/test_profiler.py
python3 tests/test_router.py
python3 tests/test_pipeline.py
python3 tests/test_structural_sentinel.py
python3 tests/test_circuit_breakers.py
python3 tests/test_advanced_causal.py
python3 tests/test_reliability_agents.py
python3 tests/test_sector_benchmarks.py
python3 tests/test_dashboard_server.py
python3 tests/test_instrumental_variables.py
python3 tests/test_causal_forest.py
python3 tests/test_refuters.py
python3 tests/test_staggered_did.py
python3 tests/test_budget_optimizer.py
python3 tests/test_cannibalization.py

# 3. Environment & Multi-Sector Verification
echo "[3/4] Checking Environments & Executing Sector Benchmarks..."
python3 main.py --check-envs
python3 main.py --benchmarks

# 4. Run Main Pipeline
echo "[4/4] Running Interactive Causal Intelligence CLI..."
python3 main.py \
    --data data/processed/national_sales_events.csv \
    --prompt "What was the exact causal lift from the competitor outage in June 2025, and how did our ad spend perform?"

echo "=========================================================="
echo "ORCHESTRATION COMPLETE"
echo "=========================================================="
