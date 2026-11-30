import unittest
from setup_assessment import rank_investigations, review_summary

CAR = "Holden VF Commodore - 2014"


class SetupAssessmentTests(unittest.TestCase):
    def test_three_clean_laps_required(self):
        one = {"setting": "Front grip", "laps": 2, "votes": 2}
        self.assertEqual(rank_investigations([one], car=CAR), [])
        self.assertIn("3 clean laps", review_summary([one], car=CAR))

    def test_multiple_distinct_topics_are_preserved(self):
        findings = [
            {"setting": "Front grip", "laps": 3, "votes": 3},
            {"setting": "Rear traction", "laps": 4, "votes": 3},
            {"setting": "Braking stability", "laps": 5, "votes": 4},
        ]
        ranked = rank_investigations(findings, car=CAR)
        self.assertEqual(len(ranked), 3)
        self.assertEqual([x["setting"] for x in ranked],
                         ["Front grip", "Rear traction", "Braking stability"])
        self.assertTrue(all("unconfirmed" in x["assessment"] for x in ranked))

    def test_duplicate_and_unsupported_signals_excluded(self):
        findings = [
            {"setting": "Front grip", "laps": 4, "votes": 4},
            {"setting": "Front grip", "laps": 3, "votes": 3},
            {"setting": "Guess wing", "laps": 4, "votes": 4},
        ]
        self.assertEqual(len(rank_investigations(findings, car=CAR)), 1)

    def test_unsupported_car_receives_no_assessment(self):
        x = {"setting": "Front grip", "laps": 4, "votes": 3}
        self.assertEqual(rank_investigations([x], car="Generic GT3"), [])
        self.assertIn("Unsupported", review_summary([x], car="Generic GT3"))

    def test_bad_telemetry_counts_are_rejected(self):
        x = {"setting": "Rear traction", "laps": "bad", "votes": 3}
        self.assertEqual(rank_investigations([x], car=CAR), [])
        x["laps"] = 3
        x["votes"] = 5
        self.assertEqual(rank_investigations([x], car=CAR), [])


if __name__ == "__main__":
    unittest.main()
