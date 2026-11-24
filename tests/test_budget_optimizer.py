"""
tests/test_budget_optimizer.py - Unit Tests for Constrained Causal Budget Optimizer
"""

import unittest
from src.advanced.budget_optimizer import CausalBudgetOptimizer, BudgetOptimizationResult
from src.agents.specialists.budget_optimizer import BudgetOptimizerAgent


class TestBudgetOptimizer(unittest.TestCase):
    def setUp(self):
        # 3 channels with different current efficiency / saturation
        # Search: current spend $50k, lift $200k (high return, mROI high)
        # Social: current spend $80k, lift $100k (saturated, low return)
        # Display: current spend $30k, lift $60k
        self.spends = {
            "paid_search": 50000.0,
            "paid_social": 80000.0,
            "display_ads": 30000.0,
        }
        self.lifts = {
            "paid_search": 200000.0,
            "paid_social": 100000.0,
            "display_ads": 60000.0,
        }
        self.total_budget = 160000.0

    def test_convex_optimization_lift(self):
        res: BudgetOptimizationResult = CausalBudgetOptimizer.optimize(
            channel_spends=self.spends,
            channel_lifts=self.lifts,
            total_budget=self.total_budget,
            price_elasticity=-1.85,
        )
        self.assertGreater(res.revenue_lift_from_reallocation, 0.0)
        self.assertGreater(res.optimal_projected_revenue, res.current_projected_revenue)

        # High-performing search should be allocated more budget
        search_alloc = next(a for a in res.channel_allocations if a.channel_name == "paid_search")
        social_alloc = next(a for a in res.channel_allocations if a.channel_name == "paid_social")
        self.assertGreater(search_alloc.optimal_spend, search_alloc.current_spend)
        self.assertLess(social_alloc.optimal_spend, social_alloc.current_spend)

        # Total spend should not exceed total budget
        total_opt_spend = sum(a.optimal_spend for a in res.channel_allocations)
        self.assertAlmostEqual(total_opt_spend, self.total_budget, delta=100.0)

        # Check pricing guidance contains elasticity insight
        self.assertIn("elastic", res.pricing_discount_guidance.lower())

    def test_agent_execution(self):
        agent = BudgetOptimizerAgent()
        # Create dummy CSV for agent
        import pandas as pd
        df = pd.DataFrame({
            "sales": [1000, 2000, 3000],
            "paid_search": [500, 600, 700],
            "paid_social": [800, 900, 1000],
        })
        csv_path = "/tmp/test_optimizer_data.csv"
        df.to_csv(csv_path, index=False)

        artifact = agent.execute(csv_path, role="Optimize marketing budget")
        self.assertTrue(artifact.converged)
        self.assertEqual(artifact.run_id, "run_budget_optimizer_01")
        self.assertIn("projected_revenue_lift", artifact.diagnostics)


if __name__ == "__main__":
    unittest.main()
