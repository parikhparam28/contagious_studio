#!/usr/bin/env bash
# environments/setup_environments.sh - Provisions isolated virtualenvs for env-bayes, env-geo, env-ml
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
ENVS_DIR="$PROJECT_ROOT/.envs"

mkdir -p "$ENVS_DIR"

echo "=========================================================="
echo "PROVISIONING CONTAGIOUS ISOLATED VIRTUAL ENVIRONMENTS"
echo "=========================================================="

create_env() {
    local env_name="$1"
    local req_file="$SCRIPT_DIR/$env_name/requirements.txt"
    local target_dir="$ENVS_DIR/$env_name"

    echo ""
    echo ">>> Setting up [$env_name] at $target_dir ..."

    if [ ! -d "$target_dir" ]; then
        python3 -m venv "$target_dir"
        echo "✓ Created virtual environment for $env_name"
    else
        echo "✓ Virtual environment already exists at $target_dir"
    fi

    # Attempt pip install if network is available
    if ping -c 1 -W 1 pypi.org >/dev/null 2>&1; then
        echo "  Network detected. Installing packages from $req_file ..."
        "$target_dir/bin/pip" install --upgrade pip
        "$target_dir/bin/pip" install -r "$req_file"
    else
        echo "  [Notice] Offline/Sandboxed mode: Skipped pip network install."
        echo "  Pre-installed or fallback mock adapters will handle analytical execution."
    fi
}

create_env "env-bayes"
create_env "env-geo"
create_env "env-ml"

echo ""
echo "=========================================================="
echo "ENVIRONMENT VERIFICATION:"
echo "=========================================================="
python3 "$SCRIPT_DIR/check_environments.py"
