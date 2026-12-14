import unittest

from shapely.geometry import box

from mheel.cog_archive import _scaling, item_key, match_scene, scene_key, segment_grid

SCENE = {"scene_id": "S2A_MSIL2A_20210330T070621_N0500_R106_T39RVH_20230518T130401",
         "acquisition_utc": "2021-03-30T07:06:21.024000Z"}
ASSETS = {key: {"href": f"https://example/{key}.tif", "raster:bands": [{"scale": 0.0001, "offset": -0.1}]}
          for key in ("red", "nir", "swir16", "scl")}


def item(identifier, collection, baseline, when="2021-03-30T07:16:00Z", assets=ASSETS, uri=None):
    return {"id": identifier, "collection": collection, "assets": assets, "properties": {
        "datetime": when, "platform": "sentinel-2a", "mgrs:utm_zone": 39, "mgrs:latitude_band": "R",
        "mgrs:grid_square": "VH", "s2:processing_baseline": baseline, "s2:product_uri": uri}}


EXACT = SCENE["scene_id"] + ".SAFE"
OTHER_RUN = "S2A_MSIL2A_20210330T070621_N0500_R106_T39RVH_20230219T003918.SAFE"
OTHER_ORBIT = "S2A_MSIL2A_20210330T070621_N0500_R006_T39RVH_20230518T130401.SAFE"


class CogArchiveTest(unittest.TestCase):
    def test_scene_key_parses_cdse_identifier(self):
        self.assertEqual(scene_key(SCENE["scene_id"]), ("S2A", "2021-03-30", "39RVH", "05.00"))

    def test_item_key_matches_scene_key(self):
        self.assertEqual(item_key(item("a", "sentinel-2-c1-l2a", "05.00")), scene_key(SCENE["scene_id"])[:3])

    def test_exact_product_wins_over_other_processing(self):
        index = {scene_key(SCENE["scene_id"])[:3]: [item("other", "sentinel-2-c1-l2a", "05.00", uri=OTHER_RUN),
                                                    item("exact", "sentinel-2-c1-l2a", "05.00", uri=EXACT)]}
        self.assertEqual(match_scene(SCENE, index)[0]["id"], "exact")
        self.assertEqual(match_scene(SCENE, index)[1], "exact")

    def test_other_processing_needs_explicit_acceptance(self):
        index = {scene_key(SCENE["scene_id"])[:3]: [item("other", "sentinel-2-c1-l2a", "05.00", uri=OTHER_RUN),
                                                    item("legacy", "sentinel-2-l2a", "05.09")]}
        self.assertEqual(match_scene(SCENE, index), (None, "public copy is a different ESA processing of the same acquisition"))
        chosen, outcome = match_scene(SCENE, index, accept_other_processing=True)
        self.assertEqual((chosen["id"], outcome), ("other", "other_processing"))

    def test_requester_pays_jp2_items_are_not_readable(self):
        jp2 = {key: {**value, "href": "s3://sentinel-s2-l2a/tiles/B04.jp2"} for key, value in ASSETS.items()}
        index = {scene_key(SCENE["scene_id"])[:3]: [item("jp2", "sentinel-2-l2a", "05.00", assets=jp2, uri=EXACT)]}
        self.assertEqual(match_scene(SCENE, index), (None, "no public COG of the same acquisition"))

    def test_different_orbit_is_not_the_same_acquisition(self):
        index = {scene_key(SCENE["scene_id"])[:3]: [item("orbit", "sentinel-2-c1-l2a", "05.00", uri=OTHER_ORBIT)]}
        self.assertEqual(match_scene(SCENE, index, accept_other_processing=True),
                         (None, "no public COG of the same acquisition"))

    def test_rejects_distant_time_and_missing_assets(self):
        far = item("far", "sentinel-2-c1-l2a", "05.00", when="2021-03-30T09:00:00Z", uri=EXACT)
        partial = item("partial", "sentinel-2-c1-l2a", "05.00", assets={"red": ASSETS["red"]}, uri=EXACT)
        index = {scene_key(SCENE["scene_id"])[:3]: [far, partial]}
        self.assertEqual(match_scene(SCENE, index), (None, "no public COG of the same acquisition"))

    def test_scaling_matches_native_boa_metadata(self):
        self.assertEqual(_scaling(ASSETS["red"], "05.00"), (-1000, 10000))
        self.assertEqual(_scaling({}, "03.01"), (0, 10000))
        with self.assertRaises(ValueError):
            _scaling({"raster:bands": [{"scale": 0.0001, "offset": 0}]}, "05.00")

    def test_harmonised_legacy_items_need_no_offset(self):
        # The legacy mirror advertises -0.1 but its DN already have it subtracted.
        self.assertEqual(_scaling(ASSETS["red"], "05.09", offset_applied=True), (0, 10000))

    def test_segment_grid_snaps_to_ten_metres(self):
        grid = segment_grid(box(400003, 2700004, 400997, 2700396))
        self.assertEqual(grid["shape"], (40, 100))
        self.assertEqual((grid["transform"].c, grid["transform"].f), (400000, 2700400))
        self.assertTrue(grid["inside"].any())


if __name__ == "__main__":
    unittest.main()
