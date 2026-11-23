"""
tests/test_dashboard_server.py - Tests for Dashboard Handler Logic and API Endpoints
"""

import unittest
from unittest.mock import MagicMock
import json

from src.dashboard.server import CausalDashboardHandler, DashboardState


class DummyHandler(CausalDashboardHandler):
    """Instantiate without actual socket for pure unit testing of business logic."""
    def __init__(self):
        pass


class TestDashboardLogic(unittest.TestCase):
    def setUp(self):
        self.handler = DummyHandler()

    def test_system_status(self):
        st = self.handler._get_system_status()
        self.assertEqual(st["status"], "ONLINE")
        self.assertIn("active_sector", st)
        self.assertIn("environments", st)
        self.assertIn("env-bayes", st["environments"])

    def test_sectors_list(self):
        sec = self.handler._get_sectors_list()
        self.assertIn("sectors", sec)
        self.assertGreaterEqual(len(sec["sectors"]), 5)

    def test_active_profile(self):
        prof = self.handler._get_active_profile()
        self.assertIn("observations", prof)
        self.assertIn("frequency", prof)
        self.assertIn("plan_steps", prof)
        self.assertGreater(len(prof["plan_steps"]), 0)

    def test_audit_heal_handler(self):
        res = self.handler._handle_audit_heal()
        self.assertIn("audit", res)
        self.assertIn("healing", res)
        self.assertIn("health_score", res["audit"])
        self.assertIn("actions_taken", res["healing"])

    def test_simulate_handler(self):
        payload = {
            "multipliers": {"lever_paid_search": 1.20},
            "price_change_pct": 5.0,
            "promo_depth_change": -2.0,
        }
        sim = self.handler._handle_simulate(payload)
        self.assertIn("base_revenue", sim)
        self.assertIn("forecasted_revenue", sim)
        self.assertIn("net_lift", sim)
        self.assertIn("price_impact", sim)
        self.assertIn("channel_details", sim)


    def test_chat_handler(self):
        payload = {
            "message": "What is the unconfounded causal impact of Discount and Unit_Price on Sales_Amount?",
        }
        res = self.handler._handle_chat(payload)
        self.assertEqual(res["status"], "SUCCESS")
        self.assertIn("summary_markdown", res)
        self.assertIn("waterfall", res)
        self.assertIn("target_column", res)


if __name__ == "__main__":
    unittest.main()
