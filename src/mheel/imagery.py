from __future__ import annotations

from typing import Any

import numpy as np

# Sentinel-2 L2A SCL classes retained for land-surface mapping. Saturated/defective,
# dark/no-data, cloud/shadow/cirrus and snow are unknown. Water is valid non-sand.
DEFAULT_VALID_SCL = {4, 5, 6, 7}
FROZEN_BRIGHTNESS_GAP = 0.505116656422615


def scl_valid_mask(scl: np.ndarray, valid_classes: set[int] | None = None) -> np.ndarray:
    return np.isin(scl, list(valid_classes or DEFAULT_VALID_SCL))


def quarterly_median(arrays: list[np.ndarray], masks: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    if not arrays or len(arrays) != len(masks):
        raise ValueError("equal non-empty imagery and mask lists are required")
    shape = arrays[0].shape
    if any(array.shape != shape or mask.shape != shape for array, mask in zip(arrays, masks, strict=True)):
        raise ValueError("all imagery and masks must share a grid")
    stack = np.stack([np.where(mask, array, np.nan) for array, mask in zip(arrays, masks, strict=True)])
    with np.errstate(all="ignore"):
        composite = np.nanmedian(stack, axis=0)
    valid_count = np.sum(np.stack(masks), axis=0)
    return composite, valid_count > 0, valid_count


def provisional_sand_rule(red: np.ndarray, nir: np.ndarray, swir: np.ndarray, valid: np.ndarray, *, ndvi_max: float = 0.2, brightness_min: float = 0.12, swir_min: float = 0.08) -> dict[str, np.ndarray]:
    """Configurable provisional rule; parameters must be frozen with development labels."""
    denominator = nir + red
    ndvi = np.divide(nir - red, denominator, out=np.full_like(red, np.nan, dtype=float), where=denominator != 0)
    brightness = (red + nir + swir) / 3.0
    sand = valid & (ndvi <= ndvi_max) & (brightness >= brightness_min) & (swir >= swir_min)
    non_sand = valid & ~sand
    unknown = ~valid
    return {"sand": sand, "non_sand": non_sand, "unknown": unknown, "ndvi": ndvi, "brightness": brightness}


def frozen_brightness_gap_rule(red: np.ndarray, nir: np.ndarray, swir: np.ndarray, valid: np.ndarray) -> dict[str, np.ndarray]:
    """Frozen exploratory mapper; independent validation and approval remain pending."""
    return provisional_sand_rule(red, nir, swir, valid, brightness_min=FROZEN_BRIGHTNESS_GAP)


def area_counts(classes: dict[str, np.ndarray], pixel_area: np.ndarray | float) -> dict[str, float]:
    weights = np.broadcast_to(pixel_area, classes["sand"].shape)
    return {name + "_area": float(weights[classes[name]].sum()) for name in ("sand", "non_sand", "unknown")}

