import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from pixel_observation_density import evaluate  # noqa: E402


def test_segment_and_pixel_readings_differ():
    inside = np.ones((10, 10), bool)
    n_obs = np.full((10, 10), 2)  # every pixel seen twice
    r = evaluate(n_obs, inside, scenes_with_valid=6, all_validated=True)
    assert r["pass_segment"] and not r["pass_pixel"] and not r["pass_strict"]
    n_obs[:] = 5
    assert evaluate(n_obs, inside, 6, all_validated=False)["pass_pixel"]
    assert not evaluate(n_obs, inside, 6, all_validated=False)["pass_strict"]
