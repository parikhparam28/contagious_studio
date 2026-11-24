"""
tests/test_cannibalization.py - Unit Tests for Cross-Elasticity & Portfolio Cannibalization
"""

import unittest
import numpy as np
import pandas as pd

from src.advanced.cannibalization import PortfolioCannibalizationEstimator, CannibalizationAnalysisResult
from src.agents.specialists.cannibalization import CannibalizationAgent


class TestCannibalization(unittest.TestCase):
    def setUp(self):
        np.random.seed(123)
        n = 300
        # 2 products: Premium (P1) vs Standard (P2)
        # When Price of Standard drops (P2 drops), demand for Premium (Q1) decreases (cannibalization, eta_12 > 0)
        # Own-price: when P1 drops, Q1 increases (eta_11 < 0)
        p1 = np.random.uniform(50.0, 100.0, n)
        p2 = np.random.uniform(20.0, 50.0, n)

        # Log linear demand
        # ln(Q1) = 10 - 1.5 * ln(P1) + 0.8 * ln(P2) (P2 is a cannibal substitute for P1)
        # ln(Q2) = 12 - 2.0 * ln(P2) + 0.3 * ln(P1)
        ln_q1 = 10.0 - 1.5 * np.log(p1) + 0.8 * np.log(p2) + np.random.normal(0, 0.05, n)
        ln_q2 = 12.0 - 2.0 * np.log(p2) + 0.3 * np.log(p1) + np.random.normal(0, 0.05, n)

        q1 = np.exp(ln_q1)
        q2 = np.exp(ln_q2)

        # Melt into transactional format
        rows = []
        for i in range(n):
            date_str = f"2025-W{i % 25:02d}"
            rows.append({"date": date_str, "product": "Premium", "price": p1[i], "quantity": q1[i]})
            rows.append({"date": date_str, "product": "Standard", "price": p2[i], "quantity": q2[i]})

        self.df = pd.DataFrame(rows)

    def test_cannibalization_detection(self):
        res: CannibalizationAnalysisResult = PortfolioCannibalizationEstimator.fit(
            df=self.df,
            product_col="product",
            price_col="price",
            quantity_col="quantity",
            time_col="date",
        )
        self.assertEqual(len(res.products_analyzed), 2)
        self.assertGreater(res.portfolio_average_pci, 0.10)

        # Check for substitute/cannibal relationship between Standard and Premium
        cannibal_pair = next(
            (p for p in res.cross_elasticity_pairs if p.target_product == "Premium" and p.lever_product == "Standard"),
            None
        )
        self.assertIsNotNone(cannibal_pair)
        self.assertEqual(cannibal_pair.relationship, "SUBSTITUTE_CANNIBAL")
        self.assertGreater(cannibal_pair.cross_elasticity, 0.0)

    def test_agent_execution(self):
        agent = CannibalizationAgent()
        csv_path = "/tmp/test_cannibalization_data.csv"
        self.df.to_csv(csv_path, index=False)

        artifact = agent.execute(
            csv_path,
            role="Test Cannibalization",
            parameters={
                "product_col": "product",
                "price_col": "price",
                "quantity_col": "quantity",
                "time_col": "date",
            }
        )
        self.assertTrue(artifact.converged)
        self.assertEqual(artifact.run_id, "run_cannibalization_01")
        self.assertIn("average_pci", artifact.diagnostics)


if __name__ == "__main__":
    unittest.main()
