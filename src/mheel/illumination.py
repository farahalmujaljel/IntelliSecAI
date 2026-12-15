"""Illumination-robust sand mapping candidates (development only).

Two ways to make a sand rule less sensitive to the seasonal brightness shift
seen in Salwa 2021:

* BRDF c-factor normalisation (Roy et al. 2016, Remote Sensing of
  Environment 176, 255-271; the HLS approach). Each reflectance is multiplied
  by the ratio of a fixed-coefficient RossThick-LiSparse-R BRDF model at a
  reference geometry (nadir view, fixed solar zenith) to the same model at
  the acquisition geometry. The coefficients are global MODIS-derived values,
  not fitted to desert surfaces, so the correction can only remove the
  generic part of the angular effect.
* Scale-invariant indices. A normalised difference (a - b) / (a + b) is
  unchanged when both bands are multiplied by the same factor, so a uniform
  brightness shift cancels. It does not cancel an additive error such as an
  aerosol residual in the blue band.

Nothing here is fitted to the six independent evaluation sites. Thresholds
come from the development points only (midpoint of the pooled class gap, the
same rule that froze the brightness-gap candidate).
"""
from __future__ import annotations

import math

import numpy as np

# Roy et al. (2016) Table 1, fixed BRDF coefficients (f_iso, f_geo, f_vol).
ROY_COEFFICIENTS = {
    "blue": (0.0774, 0.0079, 0.0372),
    "green": (0.1306, 0.0178, 0.0580),
    "red": (0.1690, 0.0227, 0.0574),
    "nir": (0.3093, 0.0330, 0.1535),
    "swir16": (0.3430, 0.0453, 0.1154),
    "swir22": (0.2658, 0.0387, 0.0639),
}
REFERENCE_SOLAR_ZENITH = 30.0  # degrees; fixed a priori near the 2021 Salwa annual mean, not tuned


def ross_thick(sza: float, vza: float, raa: float) -> float:
    """RossThick volumetric kernel; angles in degrees, raa = sun azimuth - view azimuth."""
    s, v, r = map(math.radians, (sza, vza, raa))
    cos_xi = math.cos(s) * math.cos(v) + math.sin(s) * math.sin(v) * math.cos(r)
    xi = math.acos(max(-1.0, min(1.0, cos_xi)))
    return ((math.pi / 2 - xi) * cos_xi + math.sin(xi)) / (math.cos(s) + math.cos(v)) - math.pi / 4


def li_sparse_r(sza: float, vza: float, raa: float, hb: float = 2.0, br: float = 1.0) -> float:
    """LiSparse-Reciprocal geometric kernel (h/b = 2, b/r = 1)."""
    s, v, r = map(math.radians, (sza, vza, raa))
    s, v = math.atan(br * math.tan(s)), math.atan(br * math.tan(v))
    cos_xi = math.cos(s) * math.cos(v) + math.sin(s) * math.sin(v) * math.cos(r)
    d = math.sqrt(max(0.0, math.tan(s) ** 2 + math.tan(v) ** 2 - 2 * math.tan(s) * math.tan(v) * math.cos(r)))
    sec_s, sec_v = 1 / math.cos(s), 1 / math.cos(v)
    cos_t = hb * math.sqrt(d ** 2 + (math.tan(s) * math.tan(v) * math.sin(r)) ** 2) / (sec_s + sec_v)
    t = math.acos(max(-1.0, min(1.0, cos_t)))
    overlap = (t - math.sin(t) * math.cos(t)) * (sec_s + sec_v) / math.pi
    return overlap - sec_s - sec_v + 0.5 * (1 + cos_xi) * sec_s * sec_v


def brdf_model(band: str, sza: float, vza: float, raa: float) -> float:
    iso, geo, vol = ROY_COEFFICIENTS[band]
    return iso + geo * li_sparse_r(sza, vza, raa) + vol * ross_thick(sza, vza, raa)


def c_factor(band: str, sza: float, vza: float, raa: float, reference_sza: float = REFERENCE_SOLAR_ZENITH) -> float:
    """Multiplier taking a reflectance at (sza, vza, raa) to nadir view and the reference solar zenith."""
    return brdf_model(band, reference_sza, 0.0, 0.0) / brdf_model(band, sza, vza, raa)


def normalised_difference(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    a, b = np.asarray(a, dtype="float64"), np.asarray(b, dtype="float64")
    total = a + b
    return np.divide(a - b, total, out=np.full(np.broadcast(a, b).shape, np.nan), where=total != 0)


def gap_threshold(sand: np.ndarray, non_sand: np.ndarray) -> dict:
    """Midpoint of the pooled development class gap; reports when the classes overlap."""
    sand, non_sand = np.asarray(sand, float), np.asarray(non_sand, float)
    if sand.min() > non_sand.max():
        return {"separable": True, "direction": "sand_above", "threshold": float((sand.min() + non_sand.max()) / 2),
                "gap": float(sand.min() - non_sand.max())}
    if non_sand.min() > sand.max():
        return {"separable": True, "direction": "sand_below", "threshold": float((non_sand.min() + sand.max()) / 2),
                "gap": float(non_sand.min() - sand.max())}
    return {"separable": False, "direction": None, "threshold": None, "gap": float(max(sand.min() - non_sand.max(),
                                                                                     non_sand.min() - sand.max()))}
