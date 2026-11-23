"""
src/adapters/mocks/mock_robynpy.py - Mock Meta Robyn Adapter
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
    "run_id": "run_robyn_01",
    "agent_name": "ml_benchmark_agent",
    "library": "robynpy",
    "converged": True,
    "diagnostics": {"nrmse": 0.051, "decomp_rssd": 0.082, "pareto_front_size": 24},
    "insights": [
        {
            "driver_name": "organic_baseline",
            "driver_type": "organic_baseline",
            "estimated_lift": 508000.0,
            "ci_lower_90": 470000.0,
            "ci_upper_90": 540000.0,
            "statistically_significant": True,
            "interpretation": "Robyn Ridge Pareto solution estimated organic baseline at 62.8%."
        },
        {
            "driver_name": "lever_paid_search",
            "driver_type": "internal_lever",
            "estimated_lift": 152000.0,
            "ci_lower_90": 130000.0,
            "ci_upper_90": 175000.0,
            "statistically_significant": True,
            "interpretation": "Robyn Pareto solution estimated paid search at 18.7%."
        }
    ],
    "calibration_artifact_path": "artifacts/robyn_pareto_model.json",
    "metadata": {"role": args.role}
}

print(json.dumps(artifact))
