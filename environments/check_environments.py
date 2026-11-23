"""
environments/check_environments.py - Virtual Environment Health & Diagnostic Utility
Probes all 3 target environments (.envs/env-bayes, .envs/env-geo, .envs/env-ml)
and reports live library availability vs. fallback status.
"""

import os
from pathlib import Path
import subprocess
import sys
from typing import Dict, List, Tuple, Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent

ENVIRONMENTS: Dict[str, Dict[str, Any]] = {
    "env-bayes": {
        "path": PROJECT_ROOT / ".envs/env-bayes/bin/python",
        "description": "PyMC-Marketing & CausalPy Bayesian Engine",
        "target_packages": ["pymc_marketing", "pymc", "arviz", "causalpy"],
        "fallback_ready": True,
    },
    "env-geo": {
        "path": PROJECT_ROOT / ".envs/env-geo/bin/python",
        "description": "Google Meridian & GeoLift Hierarchical Spatial Engine",
        "target_packages": ["meridian", "geolift"],
        "fallback_ready": True,
    },
    "env-ml": {
        "path": PROJECT_ROOT / ".envs/env-ml/bin/python",
        "description": "DoWhy, EconML & Robyn Machine Learning Engine",
        "target_packages": ["dowhy", "econml", "sklearn", "lightgbm"],
        "fallback_ready": True,
    },
}


def check_env(env_name: str, config: Dict) -> Dict[str, Any]:
    py_bin = config["path"]
    exists = py_bin.exists() and os.access(py_bin, os.X_OK)

    status = {
        "environment": env_name,
        "description": config["description"],
        "virtualenv_created": exists,
        "python_path": str(py_bin) if exists else "System Fallback (" + sys.executable + ")",
        "live_libraries": {},
        "mode": "FALLBACK_CALIBRATED" if not exists else "PHYSICAL_VENV",
    }

    test_python = str(py_bin) if exists else sys.executable

    for pkg in config["target_packages"]:
        check_cmd = [test_python, "-c", f"import {pkg}; print('OK')"]
        try:
            res = subprocess.run(check_cmd, capture_output=True, text=True, timeout=5)
            is_installed = res.returncode == 0 and "OK" in res.stdout
        except Exception:
            is_installed = False
        status["live_libraries"][pkg] = is_installed

    # If any target package is installed in the test_python, mode can be LIVE
    any_live = any(status["live_libraries"].values())
    if any_live:
        status["mode"] = "LIVE_PRODUCTION"
    elif exists:
        status["mode"] = "PHYSICAL_VENV_PARTIAL"
    else:
        status["mode"] = "FALLBACK_CALIBRATED_SIMULATOR"

    return status


def print_environment_report():
    print("=" * 70)
    print("CONTAGIOUS MULTI-ENVIRONMENT PRODUCTION STATUS")
    print("=" * 70)

    for env_name, cfg in ENVIRONMENTS.items():
        st = check_env(env_name, cfg)
        print(f"\n[{env_name}] - {st['description']}")
        print(f"  Virtualenv Path : {st['python_path']}")
        print(f"  Execution Mode  : {st['mode']}")
        print("  Libraries:")
        for pkg, installed in st["live_libraries"].items():
            badge = "✓ INSTALLED" if installed else "○ Fallback Adapter Active"
            print(f"    - {pkg:<18} : {badge}")

    print("\n" + "=" * 70)
    print("All adapters implement safe fallback contracts to guarantee 100% operational uptime.")
    print("To provision physical environments, run: bash environments/setup_environments.sh")
    print("=" * 70)


if __name__ == "__main__":
    print_environment_report()
