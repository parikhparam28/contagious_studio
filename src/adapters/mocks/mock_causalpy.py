"""
src/adapters/mocks/mock_causalpy.py - Mock CausalPy Adapter
"""

import argparse
import json
from pathlib import Path
import pandas as pd

parser = argparse.ArgumentParser()
parser.add_argument("--data", required=True)
parser.add_argument("--role", default="")
parser.add_argument("--upstream-artifact", default="")
parser.add_argument("--parameters", default="{}")
args = parser.parse_args()

df = pd.read_csv(args.data) if str(args.data).endswith(".csv") else pd.read_parquet(args.data)
out_dir = Path("artifacts")
out_dir.mkdir(exist_ok=True)

lift_artifact_path = str(out_dir / "causalpy_lift_measurement.json")
with open(lift_artifact_path, "w") as f:
    json.dump({
        "channel": "event_competitor_outage",
        "delta_y": 18450.0,
        "sigma": 2100.0,
        "date_window": ["2025-06-02", "2025-06-23"]
    }, f, indent=2)

artifact = {
    "run_id": "run_causalpy_01",
    "agent_name": "causal_shock_agent",
    "library": "causalpy",
    "converged": True,
    "diagnostics": {"r_hat_max": 1.01, "ess": 1250, "counterfactual_mape": 0.038},
    "insights": [
        {
            "driver_name": "event_competitor_outage",
            "driver_type": "external_event",
            "date_window": ["2025-06-02", "2025-06-23"],
            "estimated_lift": 18450.0,
            "ci_lower_90": 14200.0,
            "ci_upper_90": 22800.0,
            "statistically_significant": True,
            "interpretation": "Interrupted Time Series quantified a net positive lift of +18,450 sales during competitor stockout."
        }
    ],
    "calibration_artifact_path": lift_artifact_path,
    "metadata": {"role": args.role}
}

print(json.dumps(artifact))
