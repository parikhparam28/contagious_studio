"""
tests/test_staggered_did.py - Unit Tests for Staggered Difference-in-Differences (Callaway & Sant'Anna)
"""

import unittest
import numpy as np
import pandas as pd

from src.advanced.staggered_did import StaggeredDiDEstimator, StaggeredDiDResult
from src.agents.specialists.staggered_did import StaggeredDiDAgent


class TestStaggeredDiD(unittest.TestCase):
    def setUp(self):
        np.random.seed(42)
        # 10 units observed across 6 time periods (t = 0 to 5)
        # Cohort 1: Units 0-3 treated at t = 2 (true lift = +30)
        # Cohort 2: Units 4-6 treated at t = 4 (true lift = +50)
        # Never treated: Units 7-9 (controls)
        units = []
        times = []
        treatments = []
        outcomes = []

        for u in range(10):
            base_u = 100.0 + u * 10.0
            for t in range(6):
                units.append(f"Unit_{u}")
                times.append(f"2025-W{t:02d}")
                
                # Treatment assignment
                is_treated = 0
                lift = 0.0
                if u < 4 and t >= 2:
                    is_treated = 1
                    lift = 30.0
                elif 4 <= u < 7 and t >= 4:
                    is_treated = 1
                    lift = 50.0

                treatments.append(is_treated)
                noise = np.random.normal(0, 1.0)
                # Trend across time is +5 per period for all units (parallel trends)
                y = base_u + 5.0 * t + lift + noise
                outcomes.append(y)

        self.df = pd.DataFrame({
            "unit": units,
            "period": times,
            "treatment": treatments,
            "sales": outcomes,
        })

    def test_staggered_did_estimation(self):
        res: StaggeredDiDResult = StaggeredDiDEstimator.fit(
            df=self.df,
            target_col="sales",
            unit_col="unit",
            time_col="period",
            treatment_col="treatment",
        )
        self.assertTrue(res.is_statistically_significant)
        self.assertGreater(res.overall_att, 25.0)  # Average of 30 and 50 is ~38
        self.assertLess(res.overall_att, 50.0)
        
        # Parallel trends assumption should pass on clean synthetic data
        self.assertTrue(res.parallel_trends_passed)
        self.assertGreaterEqual(res.parallel_trends_p_value, 0.05)
        self.assertGreater(len(res.group_time_effects), 0)

    def test_agent_execution(self):
        agent = StaggeredDiDAgent()
        csv_path = "/tmp/test_staggered_did_data.csv"
        self.df.to_csv(csv_path, index=False)

        artifact = agent.execute(
            csv_path,
            role="Test Staggered DiD",
            parameters={
                "target_col": "sales",
                "unit_col": "unit",
                "time_col": "period",
                "treatment_col": "treatment",
            }
        )
        self.assertTrue(artifact.converged)
        self.assertEqual(artifact.run_id, "run_staggered_did_01")
        self.assertIn("parallel_trends_passed", artifact.diagnostics)
        self.assertTrue(artifact.diagnostics["parallel_trends_passed"])


if __name__ == "__main__":
    unittest.main()
