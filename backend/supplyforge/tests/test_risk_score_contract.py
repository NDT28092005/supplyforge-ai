from django.test import SimpleTestCase

from supplyforge.services.risk_score_contract import build_risk_score_contract


class RiskScoreContractTests(SimpleTestCase):
    def test_contract_marks_cross_source_scores_not_comparable(self):
        contract = build_risk_score_contract(
            source_type='CSV',
            engine_version='slow_moving_operational_v4',
            analysis_as_of='2026-11-12T23:59:59+00:00',
            source_scope_fingerprint='a' * 64,
        )

        self.assertEqual(contract['metric'], 'PRIORITY_SCORE')
        self.assertEqual(contract['score_semantics'], 'RULE_PRIORITY_NOT_PROBABILITY')
        self.assertFalse(contract['is_calibrated_probability'])
        self.assertEqual(contract['scale'], {'minimum': 0, 'maximum': 100})
        self.assertEqual(contract['cross_source_comparison']['status'], 'NOT_COMPARABLE')
        self.assertFalse(contract['cross_source_comparison']['allowed'])
        self.assertIn('risk_engine_version', contract['cross_source_comparison']['required_alignment'])
