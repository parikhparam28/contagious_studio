"""
src/adapters/mocks/mock_deepcausalmmm.py - Mock DeepCausalMMM Adapter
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
dag_path = str(out_dir / "deepcausal_interaction_dag.json")

with open(dag_path, "w") as f:
    json.dump({
        "edges": [
            {"from": "lever_paid_search", "to": "sales", "weight": 0.42},
            {"from": "event_festival_flag", "to": "lever_paid_search", "weight": 0.28},
            {"from": "lever_promo_depth", "to": "sales", "weight": 0.35}
        ]
    }, f, indent=2)

artifact = {
    "run_id": "run_deepcausal_01",
    "agent_name": "neural_dag_agent",
    "library": "deepcausalmmm",
    "converged": True,
    "diagnostics": {"neural_loss": 0.024, "dag_acyclicity_score": 0.001},
    "insights": [
        {
            "driver_name": "interaction_paid_search_x_festival",
            "driver_type": "external_event",
            "estimated_lift": 32000.0,
            "ci_lower_90": 24000.0,
            "ci_upper_90": 41000.0,
            "statistically_significant": True,
            "interpretation": "Neural DAG discovered +28% paid search multiplier during festivals."
        }
    ],
    "calibration_artifact_path": dag_path,
    "metadata": {"role": args.role}
}

print(json.dumps(artifact))
