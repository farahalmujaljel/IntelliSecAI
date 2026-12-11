"""Estimate later Salwa quarters only after the complete Q1 batch publishes."""
import argparse
import json
from statistics import mean
from xml.etree import ElementTree

from mheel.io import load_config, read_csv, sha256, write_json


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--q1-start-epoch", required=True, type=int)
    args = parser.parse_args()
    config, root = load_config("configs/project.json")
    out = root / config["paths"]["outputs"] / "satellite"
    segment = "ahsa_salwa-s0001"
    base = out / "bounded_archive_review" / segment
    coverage_path = base / "2021Q1/coverage.csv"
    if not coverage_path.exists():
        raise SystemExit("pending: Q1 composite has not published")
    [q1] = read_csv(coverage_path)
    expected = int(q1["scenes_expected"])
    if q1["status"] != "complete" or not expected or int(q1["scenes_validated"]) != expected:
        raise SystemExit("pending: Q1 composite is partial")
    seconds = coverage_path.stat().st_mtime - args.q1_start_epoch
    if seconds <= 0:
        raise ValueError("invalid measured Q1 duration")
    audit = json.loads((base / "2021Q1/scene_audit.json").read_text())
    accepted = [scene for scene in audit if scene["status"] == "validated"]
    if len({scene["scene_id"] for scene in accepted}) != expected:
        raise ValueError("Q1 scene provenance differs from the coverage count")
    source_bytes = []
    for scene in accepted:
        local_bytes = sum((root / asset["asset"]).stat().st_size for asset in scene["assets"].values()
                          if not asset.get("temporary_stage"))
        source_bytes.append(scene["native_source_bytes"] - local_bytes)
    native = root / config["paths"]["satellite"] / "odata"
    cached = set()
    suffixes = ("_B04_10m.jp2", "_B08_10m.jp2", "_B11_20m.jp2", "_SCL_20m.jp2")
    for metadata in native.glob("*/MTD_MSIL2A.xml"):
        product = ElementTree.parse(metadata).findtext(".//PRODUCT_URI", "").removesuffix(".SAFE")
        names = [path.name for path in metadata.parent.glob("*.jp2")]
        if product and all(any(name.endswith(suffix) for name in names) for suffix in suffixes):
            cached.add(product)
    timings = {"cached": [], "uncached": []}
    last = args.q1_start_epoch
    checkpoints = sorted((base / "2021Q1/crops").glob("*.json"), key=lambda path: path.stat().st_mtime)
    known = dict(zip((scene["scene_id"] for scene in accepted), source_bytes, strict=True))
    for checkpoint in checkpoints:
        if checkpoint.stem not in known:
            continue
        finished = checkpoint.stat().st_mtime
        if finished > last:
            timings["uncached" if known[checkpoint.stem] else "cached"].append(finished - last)
            last = finished
    rates = {key: mean(values) if values else seconds / expected for key, values in timings.items()}
    later = []
    for quarter in ("2021Q2", "2021Q3"):
        catalog = json.loads((out / "archive_inventory" / "ahsa_salwa" / f"{quarter}.json").read_text())
        required = {scene["scene_id"] for scene in catalog["scenes"] if segment in scene["segment_ids"]}
        completed = set()
        for checkpoint in (base / quarter / "crops").glob("*.json"):
            crop = checkpoint.with_suffix(".npz")
            if (checkpoint.stem in required and crop.exists() and
                    sha256(crop) == json.loads(checkpoint.read_text())["crop_sha256"]):
                completed.add(checkpoint.stem)
        outstanding = required - completed
        reusable = len(outstanding & cached)
        uncached = len(outstanding) - reusable
        later.append({"quarter": quarter, "required": len(required), "verified_crops": len(completed),
                      "remaining": len(outstanding), "native_cache_reuse": reusable,
                      "requires_native_acquisition": uncached,
                      "estimated_seconds_at_q1_rate": reusable * rates["cached"] + uncached * rates["uncached"]})
    file = base / "sequence_timing.json"
    write_json(file, {"q1_seconds": seconds, "q1_scenes": expected, "q1_scenes_per_hour": expected * 3600 / seconds,
                      "q1_validated": len(accepted), "q1_failed_scenes_in_final_audit": [
                          scene for scene in audit if scene["status"] != "validated"],
                      "q1_successful_native_download_bytes": sum(source_bytes),
                      "q1_cached_scene_count": source_bytes.count(0),
                      "mean_seconds_by_cache_class": rates, "timing_samples_by_cache_class": {
                          key: len(values) for key, values in timings.items()},
                      "q1_coverage_sha256": sha256(coverage_path), "later_quarters": later,
                      "assumption": "uses checkpoint intervals by cache class when observed, else overall Q1 mean; "
                                    "successful asset bytes exclude interrupted or failed partial transfers; "
                                    "final audit does not reconstruct prior attempts"})
    print(file)


if __name__ == "__main__":
    main()
