"""
tests/test_refuters.py - Unit Tests for Placebo Refuters and Sensitivity Bounds
"""

import unittest
import numpy as np
import pandas as pd

from src.core.refuters import CausalRobustnessAuditor, CausalRefutationSuite


class TestCausalRefuters(unittest.TestCase):
    def setUp(self):
        np.random.seed(42)
        n = 100
        # True treatment effect of 25.0
        treatment = np.random.uniform(10.0, 50.0, n)
        outcome = 200.0 + 25.0 * treatment + np.random.normal(0, 10.0, n)
        self.df = pd.DataFrame({
            "target": outcome,
            "treatment": treatment,
            "control_x": np.random.normal(0, 1.0, n),
        })

    def test_placebo_and_sensitivity_battery(self):
        suite: CausalRefutationSuite = CausalRobustnessAuditor.audit_robustness(
            df=self.df,
            target_col="target",
            treatment_col="treatment",
            control_cols=["control_x"],
        )
        # Placebo test should pass (random permutation slope is ~ 0)
        self.assertTrue(suite.placebo_test.placebo_passed)
        # True effect is strong (t ~ 25/SE), so RV should be high (> 0.10)
        self.assertTrue(suite.sensitivity_bounds.is_robust_against_confounding)
        self.assertGreater(suite.sensitivity_bounds.robustness_value_rv, 0.10)
        self.assertTrue(suite.all_tests_passed)


if __name__ == "__main__":
    unittest.main()
