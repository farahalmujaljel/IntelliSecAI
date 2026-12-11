import unittest

import numpy as np
import pandas as pd

from mheel.imagery import area_counts, provisional_sand_rule, quarterly_median, scl_valid_mask
from mheel.weather import aggregate_weather, audit_hourly


class ImageryWeatherTests(unittest.TestCase):
    def test_scl_mask_composite_and_unknown(self):
        scl = np.array([[4, 8], [5, 6]])
        mask = scl_valid_mask(scl)
        self.assertEqual(mask.tolist(), [[True, False], [True, True]])
        composite, valid, counts = quarterly_median([np.ones((2, 2)), np.full((2, 2), 3.0)], [mask, np.ones((2, 2), dtype=bool)])
        self.assertEqual(composite[0, 0], 2)
        self.assertEqual(composite[0, 1], 3)
        self.assertEqual(counts[0, 1], 1)
        classes = provisional_sand_rule(composite / 10, composite / 10, composite / 10, valid)
        areas = area_counts(classes, 100)
        self.assertAlmostEqual(sum(areas.values()), 400)

    def test_weather_hour_audit_and_hourly_precip_sum(self):
        frame = pd.DataFrame({
            "time": ["2024-02-29T00:00:00Z", "2024-02-29T01:00:00Z", "2024-02-29T01:00:00Z"],
            "u10": [3, 3, 3], "v10": [4, 4, 4], "t2m": [300, 300, 300],
            "d2m": [290, 290, 290], "tp": [0.001, 0.002, 0.003],
        })
        audit = audit_hourly(frame)
        self.assertEqual(audit["duplicate_hours"], 1)
        features = aggregate_weather(frame)
        self.assertEqual(features["weather_wind_mean_ms"], 5)
        self.assertAlmostEqual(features["weather_rainfall_sum_m"], 0.006)
        self.assertAlmostEqual(features["weather_wind_from_east_mean"], -0.6)
        self.assertAlmostEqual(features["weather_wind_from_north_mean"], -0.8)
        self.assertAlmostEqual(features["weather_u10_mean_ms"], 3)
        self.assertAlmostEqual(features["weather_v10_mean_ms"], 4)


if __name__ == "__main__":
    unittest.main()

