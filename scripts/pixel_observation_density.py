"""Where does a scene-count requirement apply: segment, pixel or quarter?

    .venv/bin/python scripts/pixel_observation_density.py [--corridor ahsa_salwa] [--quarters 2021Q1 ...]

Reads only the SCL masks of the per-scene windows and, for each
segment-quarter, counts valid observations per buffer pixel. It reports the
candidate rule ("at least 80% valid coverage and at least 4 valid scenes")
under three readings, because they are not the same rule:

  segment   >= 80% of buffer pixels valid in at least one scene, and >= 4
            scenes with any valid buffer pixel
  pixel     >= 80% of buffer pixels each valid in at least 4 scenes
  strict    the pixel reading, plus every catalogued scene validated

Quarters, not the forecast cutoff, are the unit; nothing here looks at
sand values. Partial and failed scenes only exist in the finished archive,
so on complete quarters the readings may coincide.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mheel.cog_archive import segment_grid  # noqa: E402
from mheel.imagery import DEFAULT_VALID_SCL  # noqa: E402

OUT = ROOT / "outputs/review/target_validation_provisional/coverage_rule_assessment"
COVERAGE, SCENES = 0.80, 4


def evaluate(n_obs: np.ndarray, inside: np.ndarray, scenes_with_valid: int, all_validated: bool) -> dict:
    n = n_obs[inside]
    cov1, cov4 = float((n >= 1).mean()), float((n >= SCENES).mean())
    return {"coverage_any": cov1, "coverage_ge4": cov4, "scenes_with_valid": scenes_with_valid,
            "obs_median": float(np.median(n)), "obs_p10": float(np.percentile(n, 10)),
            "pass_segment": cov1 >= COVERAGE and scenes_with_valid >= SCENES,
            "pass_pixel": cov4 >= COVERAGE,
            "pass_strict": cov4 >= COVERAGE and all_validated}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corridor", default="ahsa_salwa")
    ap.add_argument("--quarters", nargs="+", default=["2021Q1", "2021Q2", "2021Q3", "2021Q4"])
    a = ap.parse_args()
    buffers = gpd.read_file(ROOT / "data/processed/geometry.gpkg", layer="buffers_200m").set_index("segment_id").geometry
    segments = sorted(s for s in buffers.index if s.startswith(a.corridor))
    grids = {s: segment_grid(buffers[s]) for s in segments}
    rows = []
    for quarter in a.quarters:
        run = json.loads((ROOT / f"outputs/satellite/cog_archive_review/_runs/{a.corridor}/{quarter}.json").read_text())
        scenes = [s for s in run["scenes"] if s.get("status") == "validated"]
        all_validated = len(scenes) == len(run["scenes"])
        counts = {s: np.zeros(grids[s]["shape"], dtype="int16") for s in segments}
        seen = {s: 0 for s in segments}
        for sc in scenes:
            with np.load(ROOT / run["scene_windows"] / f"{sc['scene_id']}.npz") as w:
                for seg in segments:
                    if f"{seg}__scl" not in w.files:
                        continue
                    m = np.isin(w[f"{seg}__scl"], list(DEFAULT_VALID_SCL)) & (w[f"{seg}__dn"] != 0).all(axis=0)
                    m &= grids[seg]["inside"]
                    counts[seg] += m
                    seen[seg] += int(m.any())
        for seg in segments:
            rows.append({"segment_id": seg, "quarter": quarter, "catalogued": len(run["scenes"]), "validated": len(scenes),
                         **evaluate(counts[seg], grids[seg]["inside"], seen[seg], all_validated)})
        print(quarter, "done", flush=True)
    frame = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    name = f"{a.corridor}_{a.quarters[0]}_{a.quarters[-1]}"
    frame.to_csv(OUT / f"pixel_density_{name}.csv", index=False)
    summary = {"definitions": {"segment": "coverage_any >= 0.80 and scenes_with_valid >= 4",
                               "pixel": "share of buffer pixels with >= 4 valid observations >= 0.80",
                               "strict": "pixel, and every catalogued scene validated"},
               "segment_quarters": len(frame),
               "pass_rates": {k: float(frame[f"pass_{k}"].mean()) for k in ("segment", "pixel", "strict")},
               "by_quarter": frame.groupby("quarter").agg(obs_median=("obs_median", "median"), obs_p10=("obs_p10", "median"),
                                                          scenes=("scenes_with_valid", "median"),
                                                          coverage_ge4_min=("coverage_ge4", "min")).round(3).to_dict("index"),
               "coverage_ge4_quantiles": frame.coverage_ge4.quantile([0, 0.01, 0.05, 0.5]).round(4).to_dict()}
    (OUT / f"pixel_density_{name}.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
