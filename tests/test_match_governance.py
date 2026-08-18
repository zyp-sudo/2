import unittest

from scripts.evaluate_match_governance import analyze_records, apply_isotonic, fit_isotonic


class MatchGovernanceTests(unittest.TestCase):
    def test_empty_input_reports_evidence_shortage_without_fake_metrics(self):
        report = analyze_records([])
        self.assertEqual(report["status"], "no_records")
        self.assertEqual(report["outcomeLinkage"]["linkedOutcomeCount"], 0)
        self.assertNotIn("brierScore", report["calibration"])
        self.assertEqual(report["fairness"]["status"], "not_evaluated_no_group_data")


    def test_isotonic_mapping_is_monotonic(self):
        mapping = fit_isotonic([10, 20, 30, 40, 50, 60], [0, 1, 0, 1, 1, 1])
        probabilities = [block["probability"] for block in mapping]
        self.assertEqual(probabilities, sorted(probabilities))
        predictions = [apply_isotonic(score, mapping) for score in [10, 20, 30, 40, 50, 60]]
        self.assertEqual(predictions, sorted(predictions))


    def test_ready_report_calibrates_on_candidate_level_holdout_and_audits_groups(self):
        rows = []
        for index in range(240):
            score = (index * 17) % 101
            outcome = 1 if (score >= 58 and index % 7 != 0) or index % 19 == 0 else 0
            rows.append({
                "assessment_id": f"a-{index}",
                "candidate_id": f"c-{index}",
                "job_id": "backend",
                "score": score,
                "outcome": outcome,
                "outcome_source": "synthetic_unit_test_only",
                "group_gender": "A" if index % 2 == 0 else "B",
            })
        report = analyze_records(rows, ["group_gender"], min_total=100, min_class=20, min_group=30)
        self.assertEqual(report["status"], "ready")
        self.assertEqual(report["calibration"]["status"], "ready")
        self.assertGreaterEqual(report["calibration"]["raw"]["brierScore"], 0)
        self.assertTrue(report["calibration"]["isotonic"]["mapping"])
        self.assertIn(report["fairness"]["status"], {"review_required", "no_threshold_breach_observed"})
        self.assertFalse(report["dataGovernance"]["protectedAttributesUsedForScoring"])


    def test_small_groups_are_not_given_a_fairness_verdict(self):
        rows = [
            {"assessment_id": f"a-{index}", "candidate_id": f"c-{index}", "score": 80, "outcome": 1, "group_age_band": "x" if index < 5 else "y"}
            for index in range(10)
        ]
        report = analyze_records(rows, ["group_age_band"], min_total=1, min_class=0, min_group=30)
        self.assertEqual(report["fairness"]["status"], "insufficient_group_samples")


    def test_mixed_score_versions_are_blocked_until_one_version_is_selected(self):
        rows = []
        for index in range(120):
            rows.append({
                "assessment_id": f"a-{index}",
                "candidate_id": f"c-{index}",
                "score": index % 101,
                "score_version": "v1" if index < 60 else "v2",
                "outcome": index % 2,
            })
        mixed = analyze_records(rows, min_total=20, min_class=5)
        self.assertIn("multiple score versions", " ".join(mixed["calibration"]["reasons"]))
        selected = analyze_records(rows, min_total=20, min_class=5, score_version="v2")
        self.assertEqual(selected["outcomeLinkage"]["scoreVersionCounts"], {"v2": 60})


if __name__ == "__main__":
    unittest.main()
