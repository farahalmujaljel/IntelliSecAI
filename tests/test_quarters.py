import unittest

from mheel.quarters import next_quarter, parse_quarter, previous_year_same_quarter


class QuarterTests(unittest.TestCase):
    def test_rollover(self):
        self.assertEqual(next_quarter("2024Q4"), "2025Q1")
        self.assertEqual(next_quarter("2024Q2"), "2024Q3")

    def test_previous_year(self):
        self.assertEqual(previous_year_same_quarter("2025Q1"), "2024Q1")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            parse_quarter("2024-Q5")


if __name__ == "__main__":
    unittest.main()

