"""
tests/test_causal_forest.py - Unit Tests for Heterogeneous Causal Forest CATE
"""

import unittest
import numpy as np
import pandas as pd

from src.advanced.causal_forest import HeterogeneousCausalForestEstimator, HeterogeneousCausalForestResult
from src.agents.specialists.causal_forest import CausalForestAgent


class TestCausalForest(unittest.TestCase):
    def setUp(self):
        np.random.seed(123)
        n = 200
        # Segment 1: New Customers (highly price sensitive, discount effect = -120)
        # Segment 2: Returning Customers (inelastic, discount effect = -10)
        customer_type = np.random.choice(["New", "Returning"], size=n, p=[0.5, 0.5])
        discount = np.random.uniform(0.05, 0.30, n)
        
        sales = np.zeros(n)
        for i in range(n):
            base = 1000.0 if customer_type[i] == "Returning" else 600.0
            effect = 350.0 if customer_type[i] == "New" else 20.0
            sales[i] = base + effect * discount[i] + np.random.normal(0, 15.0)

        self.df = pd.DataFrame({
            "sales_amount": sales,
            "discount_pct": discount,
            "customer_type": customer_type,
            "region": np.random.choice(["North", "South"], size=n),
        })

    def test_heterogeneity_detection(self):
        res: HeterogeneousCausalForestResult = HeterogeneousCausalForestEstimator.fit(
            df=self.df,
            target_col="sales_amount",
            treatment_col="discount_pct",
            segmenting_features=["customer_type"],
        )
        self.assertTrue(res.heterogeneity_detected)
        self.assertGreater(len(res.segment_effects), 1)

        # Check that New customers have higher sensitivity than Returning customers
        new_seg = next(s for s in res.segment_effects if s.segment_value == "New")
        ret_seg = next(s for s in res.segment_effects if s.segment_value == "Returning")
        self.assertGreater(new_seg.estimated_effect, ret_seg.estimated_effect)
        self.assertEqual(new_seg.elasticity_tier, "HIGH_SENSITIVITY")

    def test_agent_execution(self):
        agent = CausalForestAgent()
        csv_path = "/tmp/test_cf_data.csv"
        self.df.to_csv(csv_path, index=False)
        artifact = agent.execute(csv_path, role="Test CATE")
        self.assertTrue(artifact.converged)
        self.assertIn("heterogeneity_detected", artifact.diagnostics)
        self.assertTrue(artifact.diagnostics["heterogeneity_detected"])


if __name__ == "__main__":
    unittest.main()
