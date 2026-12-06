"""
Test suite for SIM-001 and SIM-002 Simulation Engine capabilities.

SIM-001 Requirements:
Merchant inputs:
- Discount = 15%
- Duration = 14 days

Backend calculates:
- expected_units_sold
- expected_revenue
- estimated_recovery
- discount_cost
- remaining_exposure

SIM-002 Requirements (Scenario Comparison):
Compares scenarios side by side (e.g. 10%, 15%, 20%):
- Expected sales
- Recovery
- Remaining capital
- Margin impact
"""

import os
import sys
from django.test import TestCase

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.analytics.decision_support_architecture import DecisionContextBuilder
from src.analytics.discount_simulation_engine import DiscountSimulationEngine


class TestSimulationEngineSIM001SIM002(TestCase):

    def setUp(self):
        self.builder = DecisionContextBuilder()
        self.sim_engine = DiscountSimulationEngine()

        self.ctx = self.builder.build_sku_decision_context(
            risk_record={
                "sku": "SIM_TEST_SKU",
                "slow_moving_risk_class": "CRITICAL",
                "unit_price": 100000.0,
                "unit_cost": 70000.0,
                "stock_on_hand": 100
            },
            capital_record={
                "capital_exposure": 7000000.0,  # 100 * 70,000 = 7,000,000 VNĐ
                "inventory_age_days": 180
            }
        )

        # Sales velocity is always expressed directly in products per day.
        self.ctx["demand_context"] = {
            "sales_velocity_30d": 1.0,
            "sales_velocity_7d": 1.0
        }

    def test_sim_001_single_scenario_calculation(self):
        """SIM-001: Verifies interactive simulation for Discount=15% and Duration=14 days."""
        sim = self.sim_engine.simulate_single_scenario(
            decision_context=self.ctx,
            discount_rate=0.15,
            duration_days=14
        )

        self.assertEqual(sim["sku"], "SIM_TEST_SKU")
        self.assertEqual(sim["discount_rate"], 0.15)
        self.assertEqual(sim["duration_days"], 14)

        # Verified Outputs Required by SIM-001:
        self.assertIn("expected_units_sold", sim)
        self.assertIn("expected_revenue", sim)
        self.assertIn("estimated_recovery", sim)
        self.assertIn("discount_cost", sim)
        self.assertIn("remaining_exposure", sim)

        # Math check:
        # Baseline daily velocity = 1.0 unit/day.  The engine must not invent
        # an uplift from discount rate without a merchant-approved response
        # assumption, so the 14-day quantity remains 14 units.
        self.assertEqual(sim["expected_units_sold"], 14.0)
        self.assertEqual(sim["demand_response_status"], "BASELINE_OBSERVED_VELOCITY")

        # Simulated price = 100k * 0.85 = 85,000 VNĐ; gross sales = 85k * 14.
        self.assertEqual(sim["expected_revenue"], 1190000.0)

        # estimated_recovery is a compatibility alias for inventory cost
        # expected to rotate, not revenue or realised cash.
        self.assertEqual(sim["estimated_recovery"], 980000.0)

        self.assertEqual(sim["discount_cost"], 210000.0)

        self.assertEqual(sim["remaining_exposure"], 6020000.0)

    def test_sim_002_scenario_comparison(self):
        """SIM-002: Verifies side-by-side comparison across 10%, 15%, 20% discount scenarios."""
        cmp_result = self.sim_engine.compare_scenarios(
            decision_context=self.ctx,
            discount_rates=[0.10, 0.15, 0.20],
            duration_days=14
        )

        self.assertEqual(cmp_result["sku"], "SIM_TEST_SKU")
        self.assertEqual(cmp_result["duration_days"], 14)
        self.assertEqual(len(cmp_result["scenarios"]), 3)

        table = cmp_result["comparison_table"]
        self.assertEqual(table["headers"], ["10%", "15%", "20%"])

        metrics = table["metrics"]
        self.assertEqual(len(metrics["expected_sales"]), 3)
        self.assertEqual(len(metrics["recovery"]), 3)
        self.assertEqual(len(metrics["remaining_capital"]), 3)
        self.assertEqual(len(metrics["margin_impact"]), 3)

        # Every scenario keeps the observed velocity until a versioned,
        # approved demand-response assumption is supplied.
        self.assertEqual(metrics["expected_sales"], [14.0, 14.0, 14.0])
        self.assertGreater(
            cmp_result["scenarios"][0]["expected_revenue"],
            cmp_result["scenarios"][1]["expected_revenue"],
        )
        self.assertGreater(
            cmp_result["scenarios"][1]["expected_revenue"],
            cmp_result["scenarios"][2]["expected_revenue"],
        )
