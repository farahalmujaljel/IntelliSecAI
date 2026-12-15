"""Compare candidate minimum valid-coverage rules on the archive's coverage records.

    .venv/bin/python scripts/coverage_rule_assessment.py
    .venv/bin/python scripts/coverage_rule_assessment.py --repeatability outputs/review/target_validation_provisional/temporal_reliability/ahsa_salwa_2021/segment_quarter.csv

Reads every outputs/satellite/cog_archive_review/<segment>/<quarter>/coverage.csv
(the finalized per-segment-quarter coverage written by the archive runner) and,
for each candidate cutoff, reports:
  - segment-quarters retained, by corridor and quarter, and why the others fail
    (partial scenes, missing pixels, no scenes)
  - complete forecast rows: lag, issue and target quarters all present and
    passing, counted by the configured target-year split (2021-2023 train,
    2024 validation, 2025 test) and by distinct segments and target quarters
  - where a repeatability table is supplied, the within-quarter half-split
    noise of retained versus rejected segment-quarters and its relation to
    valid fraction and observation density
A cutoff is a project decision; this script only lays out the trade-off.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mheel.io import load_config  # noqa: E402
from mheel.quarters import next_quarter  # noqa: E402

CUTOFFS = [0.0, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99]
OUT = ROOT / "outputs/review/target_validation_provisional/coverage_rule_assessment"


def previous_quarter(q: str) -> str:
    year, n = int(q[:4]), int(q[-1])
    return f"{year - 1}Q4" if n == 1 else f"{year}Q{n - 1}"


def load_coverage(config: dict) -> pd.DataFrame:
    frames = [pd.read_csv(p) for p in sorted((ROOT / "outputs/satellite/cog_archive_review").glob("*/*/coverage.csv"))]
    if not frames:
        raise SystemExit("no coverage.csv found under outputs/satellite/cog_archive_review")
    frame = pd.concat(frames, ignore_index=True)
    frame["corridor_id"] = frame.segment_id.str.rsplit("-", n=1).str[0]
    keep = set(config.get("corridors_in_scope") or config.get("study_corridors") or frame.corridor_id.unique())
    return frame[frame.corridor_id.isin(keep)]


def forecast_rows(passing: set, segments: list[str], quarters: list[str], splits: dict) -> dict:
    rows = []
    for segment in segments:
        for issue in quarters:
            lag, target = previous_quarter(issue), next_quarter(issue)
            if {(segment, lag), (segment, issue), (segment, target)} <= passing:
                year = int(target[:4])
                role = ("train" if year in splits["train_target_years"] else
                        "validation" if year in splits["validation_target_years"] else
                        "test" if year in splits["test_target_years"] else "outside")
                rows.append({"segment_id": segment, "target": target, "role": role})
    frame = pd.DataFrame(rows, columns=["segment_id", "target", "role"])
    frame["corridor_id"] = frame.segment_id.str.rsplit("-", n=1).str[0]
    out = {}
    for (corridor, role), g in frame.groupby(["corridor_id", "role"]):
        out.setdefault(corridor, {})[role] = {"rows": len(g), "segments": int(g.segment_id.nunique()),
                                              "target_quarters": int(g.target.nunique())}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/paper_2027.json")
    ap.add_argument("--repeatability", help="segment_quarter.csv from scripts/temporal_reliability.py")
    a = ap.parse_args()
    config, _ = load_config(ROOT / a.config)
    coverage = load_coverage(config)
    splits = config["splits"]
    quarters = sorted(coverage.quarter.unique())
    segments = sorted(coverage.segment_id.unique())
    status = coverage.status.value_counts().to_dict()
    result = {"segment_quarters_with_coverage": len(coverage), "quarters_present": quarters,
              "segments": len(segments), "status_counts": status,
              "valid_fraction_quantiles": {str(q): float(coverage.valid_fraction.quantile(q))
                                           for q in (0, 0.01, 0.05, 0.25, 0.5)},
              "configured_minimum_valid_coverage": config["target"].get("minimum_valid_coverage"),
              "cutoffs": {}}
    for cut in CUTOFFS:
        ok = coverage.valid_fraction >= cut
        passing = set(zip(coverage.segment_id[ok], coverage.quarter[ok]))
        result["cutoffs"][str(cut)] = {
            "retained": int(ok.sum()),
            "rejected": int((~ok).sum()),
            "rejected_by_status": coverage[~ok].status.value_counts().to_dict(),
            "retained_by_corridor": coverage[ok].groupby("corridor_id").size().to_dict(),
            "forecast_rows": forecast_rows(passing, segments, quarters, splits),
        }
        strict = ok & (coverage.status == "complete")
        strict_pass = set(zip(coverage.segment_id[strict], coverage.quarter[strict]))
        result["cutoffs"][str(cut)]["if_all_catalogued_scenes_required"] = {
            "retained": int(strict.sum()),
            "forecast_rows": forecast_rows(strict_pass, segments, quarters, splits)}
    if a.repeatability:
        rep = pd.read_csv(a.repeatability)
        noise = rep.dropna(subset=["brightness_gap_alt_diff_pp"])
        result["noise_vs_coverage"] = {
            "spearman_noise_vs_valid_fraction": float(noise.brightness_gap_alt_diff_pp.corr(noise.valid_fraction, method="spearman")) if noise.valid_fraction.nunique() > 1 else None,
            "spearman_noise_vs_valid_obs": float(noise.brightness_gap_alt_diff_pp.corr(noise.valid_obs_median, method="spearman")),
            "spearman_noise_vs_scenes": float(noise.brightness_gap_alt_diff_pp.corr(noise.scenes, method="spearman")),
            "valid_fraction_unique_values": int(noise.valid_fraction.nunique()),
            "note": "with every segment-quarter fully observed, coverage cannot explain noise here",
        }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: result[k] for k in ("segment_quarters_with_coverage", "quarters_present", "status_counts")}, indent=1))
    for cut, entry in result["cutoffs"].items():
        print(cut, entry["retained"], entry["rejected_by_status"], json.dumps(entry["forecast_rows"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
