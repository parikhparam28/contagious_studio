"""
src/adapters/mocks/mock_google_meridian.py - Mock Google Meridian Adapter
"""

import argparse
import json

parser = argparse.ArgumentParser()
parser.add_argument("--data", required=True)
parser.add_argument("--role", default="")
parser.add_argument("--upstream-artifact", default="")
parser.add_argument("--parameters", default="{}")
args = parser.parse_args()

artifact = {
    "run_id": "run_meridian_01",
    "agent_name": "geo_meridian_agent",
    "library": "google_meridian",
    "converged": True,
    "diagnostics": {"r_hat_max": 1.03, "min_ess": 820, "geo_holdout_mape": 0.052},
    "insights": [
        {
            "driver_name": "organic_baseline_regional_pool",
            "driver_type": "organic_baseline",
            "estimated_lift": 1240000.0,
            "ci_lower_90": 1180000.0,
            "ci_upper_90": 1300000.0,
            "statistically_significant": True,
            "interpretation": "Meridian hierarchical pooling estimated 61.5% regional baseline across all territories."
        }
    ],
    "calibration_artifact_path": "artifacts/meridian_geo_decomposition.parquet",
    "metadata": {"role": args.role, "consumed_upstream": bool(args.upstream_artifact)}
}

print(json.dumps(artifact))
