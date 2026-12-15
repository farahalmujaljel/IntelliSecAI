import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from red_blue_development_sites import candidates, draw  # noqa: E402


def test_candidates_drop_2025_used_and_drawn_segments():
    screen = pd.DataFrame({"segment_id": ["ahsa_salwa-s0002", "ahsa_salwa-s0039", "ahsa_salwa-s0004", "ahsa_salwa-s0005",
                                          "ahsa_salwa-s0006"],
                           "status": ["candidate"] * 4 + ["rejected"],
                           "reference_date": ["2024-01-01", "2024-01-01", "2025-03-01", "2022-05-05", "2022-05-05"]})
    kept = candidates(screen, drawn={"ahsa_salwa-s0005"})
    assert kept.segment_id.tolist() == ["ahsa_salwa-s0002"]


def test_draw_returns_requested_count_without_repeats():
    frame = pd.DataFrame({"segment_id": [f"s{i}" for i in range(12)],
                          "reference_date": ["a"] * 8 + ["b"] * 3 + ["c"]})
    picked = draw(frame, 5, np.random.default_rng(1))
    assert len(picked) == 5 and picked.segment_id.is_unique and set(picked.reference_date) == {"a", "b", "c"}
