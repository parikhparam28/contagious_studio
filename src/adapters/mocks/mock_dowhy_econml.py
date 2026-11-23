"""
src/adapters/mocks/mock_dowhy_econml.py - Mock DoWhy/EconML Adapter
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

out_dir = Path("artifacts")
out_dir.mkdir(exist_ok=True)
prior_path = str(out_dir / "econml_elasticity_prior.json")

with open(prior_path, "w") as f:
    json.dump({
        "target": "lever_price",
        "point_estimate": -1.85,
        "std_error": 0.19,
        "ci_90": [-2.15, -1.52]
    }, f, indent=2)

artifact = {
    "run_id": "run_econml_01",
    "agent_name": "elasticity_agent",
    "library": "dowhy_econml",
    "converged": True,
    "diagnostics": {"orthogonalization_r2": 0.42, "instrumental_f_stat": 38.6},
    "insights": [
        {
            "driver_name": "lever_price",
            "driver_type": "internal_lever",
            "estimated_lift": -1.85,
            "ci_lower_90": -2.15,
            "ci_upper_90": -1.52,
            "statistically_significant": True,
            "interpretation": "Double ML unconfounded price elasticity is -1.85."
        }
    ],
    "calibration_artifact_path": prior_path,
    "metadata": {"role": args.role}
}

print(json.dumps(artifact))
