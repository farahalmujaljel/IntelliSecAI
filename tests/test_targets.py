import unittest

from mheel.targets import apply_coverage_rule, sand_cover_percent


class TargetTests(unittest.TestCase):
    def test_valid_area_denominator_excludes_unknown(self):
        result = sand_cover_percent(20, 60, 20)
        self.assertEqual(result["sand_percent"], 25)
        self.assertEqual(result["valid_coverage"], 0.8)

    def test_low_coverage_is_missing_not_zero(self):
        result = apply_coverage_rule(sand_cover_percent(1, 1, 8), 0.5)
        self.assertIsNone(result["sand_percent"])
        self.assertEqual(result["qa_status"], "insufficient_coverage")


if __name__ == "__main__":
    unittest.main()

