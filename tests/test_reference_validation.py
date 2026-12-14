import unittest
from unittest import mock

import numpy as np

from mheel.reference_validation import confusion, exact_item, snapped_grid, spectral_features

SCENE = "S2A_MSIL2A_20211115T071151_N0500_R106_T39RUH_20230106T013026"
ASSETS = {key: {"href": f"https://example.test/{key}.tif"} for key in
          ("blue", "green", "red", "nir", "swir16", "swir22", "scl")}


def feature(uri, assets=ASSETS, collection="sentinel-2-c1-l2a"):
    return {"id": uri or "legacy", "collection": collection, "assets": assets,
            "properties": {"s2:product_uri": uri, "s2:processing_baseline": "05.00"}}


class Response:
    def __init__(self, features):
        self.features = features

    def raise_for_status(self):
        return None

    def json(self):
        return {"features": self.features}


class ReferenceValidationTest(unittest.TestCase):
    def test_grid_snaps_outward_to_ten_metres(self):
        grid = snapped_grid((100003.0, 200007.0, 100021.0, 200019.0))
        self.assertEqual(grid["bounds"], (100000, 200000, 100030, 200020))
        self.assertEqual(grid["shape"], (2, 3))

    def test_red_swir2_matches_the_development_table_definition(self):
        a = {key: np.array([[value]], dtype="float32") for key, value in
             dict(blue=0.3, green=0.35, red=0.4028, nir=0.4640, swir16=0.5358, swir22=0.4790).items()}
        f = spectral_features(a)
        self.assertAlmostEqual(float(f["red_swir2"][0, 0]), (0.4790 - 0.4028) / (0.4790 + 0.4028), places=6)
        self.assertAlmostEqual(float(f["ndvi"][0, 0]), (0.4640 - 0.4028) / (0.4640 + 0.4028), places=6)
        self.assertTrue(bool(f["provisional_sand"][0, 0]))

    def test_confusion_counts(self):
        counts = confusion(["sand", "sand", "non_sand", "non_sand"], ["sand", "non_sand", "sand", "non_sand"])
        self.assertEqual(counts, {"tp": 1, "fn": 1, "fp": 1, "tn": 1})

    def test_exact_product_is_preferred_and_substitutes_need_consent(self):
        other = SCENE.replace("20230106T013026", "20230218T000000")
        session = mock.Mock()
        session.post.return_value = Response([feature(other + ".SAFE"), feature(SCENE + ".SAFE")])
        self.assertEqual(exact_item(SCENE, 50.0, 25.0, session)["processing_match"], "exact")
        session.post.return_value = Response([feature(other + ".SAFE")])
        with self.assertRaises(LookupError):
            exact_item(SCENE, 50.0, 25.0, session)
        self.assertEqual(exact_item(SCENE, 50.0, 25.0, session, accept_other_processing=True)["processing_match"],
                         "other_processing")

    def test_other_orbit_or_jp2_assets_are_never_used(self):
        orbit = SCENE.replace("_R106_", "_R006_")
        jp2 = {key: {"href": f"s3://bucket/{key}.jp2"} for key in ASSETS}
        session = mock.Mock()
        session.post.return_value = Response([feature(orbit + ".SAFE"), feature(SCENE + ".SAFE", assets=jp2)])
        with self.assertRaises(LookupError):
            exact_item(SCENE, 50.0, 25.0, session, accept_other_processing=True)


if __name__ == "__main__":
    unittest.main()
