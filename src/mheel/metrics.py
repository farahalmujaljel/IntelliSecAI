from __future__ import annotations

import math
from typing import Iterable


def regression_metrics(observed: Iterable[float], predicted: Iterable[float]) -> dict[str, float | int | None]:
    pairs = list(zip(observed, predicted, strict=True))
    if not pairs:
        return {"n": 0, "mae_pp": None, "rmse_pp": None, "r2": None}
    errors = [prediction - observation for observation, prediction in pairs]
    mae = sum(abs(error) for error in errors) / len(errors)
    rmse = math.sqrt(sum(error * error for error in errors) / len(errors))
    mean = sum(observation for observation, _ in pairs) / len(pairs)
    denominator = sum((observation - mean) ** 2 for observation, _ in pairs)
    r2 = None if denominator == 0 else 1 - sum(error * error for error in errors) / denominator
    return {"n": len(pairs), "mae_pp": mae, "rmse_pp": rmse, "r2": r2}

