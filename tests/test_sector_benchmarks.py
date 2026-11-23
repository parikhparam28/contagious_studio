"""
tests/test_sector_benchmarks.py - Unit Tests for Multi-Sector Stress-Testing
"""

import os
import unittest
import pandas as pd

from src.reliability.sector_simulator import (
    generate_cpg_fmcg_data,
    generate_ecommerce_d2c_data,
    generate_b2b_saas_data,
    generate_automotive_durables_data,
    generate_fintech_lending_data,
    generate_all_sector_datasets,
)
from src.reliability.sector_benchmarks import SectorBenchmarkRunner, SectorBenchmarkResult


class TestSectorBenchmarks(unittest.TestCase):
    def setUp(self):
        self.output_dir = "data/sectors"
        os.makedirs(self.output_dir, exist_ok=True)

    def test_cpg_simulation(self):
        df = generate_cpg_fmcg_data(n_weeks=52)
        self.assertEqual(len(df), 52)
        self.assertIn("acv_pct", df.columns)
        self.assertIn("stockout_rate", df.columns)
        self.assertIn("lever_trade_promo", df.columns)
        res = SectorBenchmarkRunner.run_benchmark_for_df(df, "cpg_fmcg")
        self.assertEqual(res.detected_sector, "cpg_fmcg")
        self.assertTrue(res.passed_all_checks)

    def test_ecommerce_simulation(self):
        df = generate_ecommerce_d2c_data(n_weeks=52)
        self.assertEqual(len(df), 52)
        self.assertIn("buybox_share", df.columns)
        self.assertIn("checkout_latency_ms", df.columns)
        res = SectorBenchmarkRunner.run_benchmark_for_df(df, "ecommerce_d2c")
        self.assertEqual(res.detected_sector, "ecommerce_d2c")
        self.assertTrue(res.passed_all_checks)

    def test_b2b_saas_simulation(self):
        df = generate_b2b_saas_data(n_weeks=52)
        self.assertEqual(len(df), 52)
        self.assertIn("mql", df.columns)
        self.assertIn("sql", df.columns)
        res = SectorBenchmarkRunner.run_benchmark_for_df(df, "b2b_saas")
        self.assertEqual(res.detected_sector, "b2b_saas")
        self.assertTrue(res.passed_all_checks)

    def test_automotive_simulation(self):
        df = generate_automotive_durables_data(n_weeks=52)
        self.assertEqual(len(df), 52)
        self.assertIn("financing_apr", df.columns)
        self.assertIn("dealer_visits", df.columns)
        res = SectorBenchmarkRunner.run_benchmark_for_df(df, "automotive_durables")
        self.assertEqual(res.detected_sector, "automotive_durables")
        self.assertTrue(res.passed_all_checks)

    def test_fintech_simulation(self):
        df = generate_fintech_lending_data(n_weeks=52)
        self.assertEqual(len(df), 52)
        self.assertIn("approval_rate", df.columns)
        self.assertIn("kyc_applications", df.columns)
        res = SectorBenchmarkRunner.run_benchmark_for_df(df, "fintech_finance")
        self.assertEqual(res.detected_sector, "fintech_finance")
        self.assertTrue(res.passed_all_checks)

    def test_run_all_sector_benchmarks(self):
        results = SectorBenchmarkRunner.run_all_benchmarks(data_dir=self.output_dir)
        self.assertEqual(len(results), 5)
        for sector, res in results.items():
            self.assertTrue(res.passed_all_checks, f"Sector benchmark failed for {sector}")
            self.assertGreater(res.row_count, 50)
            self.assertGreater(len(res.identified_levers), 0)


if __name__ == "__main__":
    unittest.main()
