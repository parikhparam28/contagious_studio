"""
tests/test_instrumental_variables.py - Unit Tests for Instrumental Variables 2SLS
"""

import unittest
import numpy as np
import pandas as pd

from src.advanced.instrumental_variables import InstrumentalVariableEstimator, IV2SLSResult
from src.agents.specialists.instrumental_variable import InstrumentalVariableAgent


class TestInstrumentalVariables(unittest.TestCase):
    def setUp(self):
        np.random.seed(42)
        n = 150
        # Exogenous cost shifter (wholesale cost)
        unit_cost = np.random.uniform(20.0, 50.0, n)
        # Endogenous price influenced by cost + unobserved demand shock u
        unobserved_demand_shock = np.random.normal(0, 5.0, n)
        # Price surges when demand surges (simultaneity)
        unit_price = 10.0 + 1.8 * unit_cost + 0.8 * unobserved_demand_shock + np.random.normal(0, 2.0, n)
        # True structural demand: Sales = 500 - 4.5 * Price + Shock
        sales = 500.0 - 4.5 * unit_price + unobserved_demand_shock + np.random.normal(0, 3.0, n)

        self.df = pd.DataFrame({
            "sales": sales,
            "unit_price": unit_price,
            "unit_cost": unit_cost,
            "advertising": np.random.uniform(100, 500, n),
        })

    def test_2sls_relevance_and_estimation(self):
        res: IV2SLSResult = InstrumentalVariableEstimator.fit(
            df=self.df,
            target_col="sales",
            endogenous_col="unit_price",
            instrument_col="unit_cost",
            control_cols=["advertising"],
        )
        # Instrument relevance: Cost strongly predicts price (F > 10)
        self.assertTrue(res.is_instrument_strong)
        self.assertGreater(res.first_stage_f_stat, 10.0)
        
        # IV coefficient should recover negative slope (close to -4.5)
        self.assertLess(res.iv_coefficient, -3.0)
        self.assertGreater(res.iv_coefficient, -6.0)
        self.assertLess(res.ci_90[0], res.iv_coefficient)
        self.assertGreater(res.ci_90[1], res.iv_coefficient)

    def test_agent_execution(self):
        agent = InstrumentalVariableAgent()
        csv_path = "/tmp/test_iv_data.csv"
        self.df.to_csv(csv_path, index=False)
        artifact = agent.execute(csv_path, role="Test 2SLS")
        self.assertTrue(artifact.converged)
        self.assertIn("first_stage_f_stat", artifact.diagnostics)
        self.assertGreater(len(artifact.insights), 0)


if __name__ == "__main__":
    unittest.main()
