"""
src/adapters/mocks/mock_pymc_marketing.py - Mock PyMC-Marketing Adapter
"""

import argparse
import json
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--data", required=True)
parser.add_argument("--role", default="")
parser.add_argument("--upstream-artifact", default="")
parser.add_argument("--parameters", default="{}")
args = parser.parse_args()

artifact = {
    "run_id": "run_pymc_mmm_01",
    "agent_name": "bayesian_mmm_agent",
    "library": "pymc_marketing",
    "converged": True,
    "diagnostics": {"r_hat_max": 1.02, "min_ess": 940, "mape": 0.046},
    "insights": [
        {
            "driver_name": "organic_baseline",
            "driver_type": "organic_baseline",
            "estimated_lift": 520000.0,
            "ci_lower_90": 495000.0,
            "ci_upper_90": 545000.0,
            "statistically_significant": True,
            "interpretation": "Organic baseline drives 64.2% of cumulative volume."
        },
        {
            "driver_name": "lever_paid_search",
            "driver_type": "internal_lever",
            "estimated_lift": 145000.0,
            "ci_lower_90": 128000.0,
            "ci_upper_90": 163000.0,
            "statistically_significant": True,
            "interpretation": "Paid search contributed 17.9% of sales."
        },
        {
            "driver_name": "event_festival_flag",
            "driver_type": "external_event",
            "estimated_lift": 78000.0,
            "ci_lower_90": 62000.0,
            "ci_upper_90": 95000.0,
            "statistically_significant": True,
            "interpretation": "Festivals generated 9.6% incremental sales over baseline."
        }
    ],
    "calibration_artifact_path": "artifacts/pymc_posterior_decomposition.parquet",
    "metadata": {"role": args.role, "consumed_upstream": bool(args.upstream_artifact)}
}

print(json.dumps(artifact))
