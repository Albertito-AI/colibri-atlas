import unittest
from domain import EXAMPLE, analyse


class DriftTests(unittest.TestCase):
    def test_relocation(self):
        result = analyse(EXAMPLE)
        self.assertEqual(result["finding"], "moved")
        self.assertEqual(result["first_five"][0]["start"], 15)

    def test_context_change_without_moving_quote(self):
        report = analyse({**EXAMPLE, "after": "Never. Review in 30 days."})
        self.assertTrue(report["same_offset_matches"])
        self.assertTrue(report["first_five"][0]["left_context_changed"])

    def test_unicode_and_missing_quote(self):
        report = analyse({"before": "🐦 café", "after": "🐦 cafe", "quote": "café",
                          "start": 2, "end": 6})
        self.assertEqual(report["finding"], "absent")

    def test_overlapping_hits_even_at_original_offset(self):
        report = analyse({"before": "aa", "after": "aaaaaaaaaa", "quote": "aa",
                          "start": 0, "end": 2})
        self.assertEqual(report["finding"], "ambiguous")
        self.assertEqual(report["occurrences"], 9)
        self.assertEqual(len(report["first_five"]), 5)

    def test_invalid_original_span_including_clipped_end(self):
        for end in [24, 26]:
            with self.assertRaises(ValueError):
                analyse({**EXAMPLE, "end": end})
