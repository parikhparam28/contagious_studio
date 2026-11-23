"""
src/adapters/mocks/mock_papilon.py - Mock Papilon Adapter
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
cfg_path = str(out_dir / "papilon_adstock_config.json")

with open(cfg_path, "w") as f:
    json.dump({
        "selected_shape": "weibull_delayed_peak",
        "bayes_factor": 14.2,
        "l_max": 8,
        "scale": 2.4,
        "shape": 1.8
    }, f, indent=2)

artifact = {
    "run_id": "run_papilon_01",
    "agent_name": "carryover_discovery_agent",
    "library": "papilon",
    "converged": True,
    "diagnostics": {"bayes_factor": 14.2, "winning_shape": "weibull_delayed_peak", "optimal_l_max": 8},
    "insights": [
        {
            "driver_name": "lever_paid_search",
            "driver_type": "internal_lever",
            "estimated_lift": 0.68,
            "ci_lower_90": 0.55,
            "ci_upper_90": 0.79,
            "statistically_significant": True,
            "interpretation": "Papilon confirmed delayed peak carryover structure with peak at lag t+2."
        }
    ],
    "calibration_artifact_path": cfg_path,
    "metadata": {"role": args.role}
}

print(json.dumps(artifact))
