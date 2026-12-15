import math

import numpy as np

from mheel.illumination import brdf_model, c_factor, gap_threshold, li_sparse_r, normalised_difference, ross_thick


def test_kernels_vanish_at_nadir_with_overhead_sun():
    assert abs(ross_thick(0, 0, 0)) < 1e-12
    assert abs(li_sparse_r(0, 0, 0)) < 1e-12


def test_kernels_are_reciprocal():
    assert math.isclose(ross_thick(40, 10, 70), ross_thick(10, 40, 70), rel_tol=1e-12)
    assert math.isclose(li_sparse_r(40, 10, 70), li_sparse_r(10, 40, 70), rel_tol=1e-12)


def test_c_factor_is_one_at_reference_geometry_and_brightens_low_sun():
    assert math.isclose(c_factor("red", 30, 0, 0, reference_sza=30), 1.0)
    # with nadir view, a lower sun lowers the modelled reflectance, so the factor rises above 1
    assert brdf_model("red", 45, 0, 0) < brdf_model("red", 30, 0, 0)
    assert c_factor("red", 45, 0, 0, reference_sza=30) > 1.0


def test_normalised_difference_ignores_a_uniform_scale():
    a, b = np.array([0.4, 0.2]), np.array([0.3, 0.1])
    assert np.allclose(normalised_difference(a, b), normalised_difference(1.07 * a, 1.07 * b))
    assert np.isnan(normalised_difference(np.array([0.0]), np.array([0.0])))[0]


def test_gap_threshold_midpoint_and_overlap():
    assert gap_threshold([0.6, 0.7], [0.3, 0.4]) == {"separable": True, "direction": "sand_above",
                                                     "threshold": 0.5, "gap": 0.19999999999999996}
    assert gap_threshold([0.1, 0.2], [0.3, 0.5])["direction"] == "sand_below"
    assert gap_threshold([0.2, 0.5], [0.3, 0.4])["separable"] is False
