"""Read a segment-quarter's catalogue, source cache, and crop checkpoints."""
import argparse
from datetime import datetime
import json
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

from mheel.io import load_config, sha256


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("corridor")
    parser.add_argument("segment")
    parser.add_argument("quarter")
    args = parser.parse_args()
    config, root = load_config("configs/project.json")
    sat = root / config["paths"]["outputs"] / "satellite"
    directory = sat / "bounded_archive_review" / args.segment / args.quarter
    source = sat / "archive_inventory" / args.corridor / f"{args.quarter}.json"
    scenes = {row["scene_id"] for row in json.loads(source.read_text())["scenes"]
              if args.segment in row["segment_ids"]}
    cache = root / config["paths"]["satellite"] / "odata"
    suffixes = ("_B04_10m.jp2", "_B08_10m.jp2", "_B11_20m.jp2", "_SCL_20m.jp2")
    cached = set()
    for metadata in cache.glob("*/MTD_MSIL2A.xml"):
        try:
            product = ElementTree.parse(metadata).findtext(".//PRODUCT_URI", "").removesuffix(".SAFE")
        except (OSError, ElementTree.ParseError):
            continue
        files = [path.name for path in metadata.parent.glob("*.jp2")]
        if product in scenes and all(any(name.endswith(suffix) for name in files) for suffix in suffixes):
            cached.add(product)
    validated = set()
    for checkpoint in (directory / "crops").glob("*.json"):
        audit = json.loads(checkpoint.read_text())
        crop = checkpoint.with_suffix(".npz")
        if (checkpoint.stem in scenes and crop.exists() and audit["audit"]["status"] == "validated"
                and sha256(crop) == audit["crop_sha256"]):
            validated.add(checkpoint.stem)
    staged = []
    for path in sorted((directory / "_stage").glob("*/*")):
        try:
            stat = path.stat()
        except FileNotFoundError:
            continue
        if path.is_file():
            staged.append({"scene": path.parent.name, "file": path.name, "bytes": stat.st_size,
                           "modified_epoch": stat.st_mtime})
    candidates = [item["modified_epoch"] for item in staged]
    candidates.extend(path.stat().st_mtime for path in (directory / "crops").glob("*.json"))
    latest = datetime.fromtimestamp(max(candidates), ZoneInfo("Asia/Riyadh")).isoformat() if candidates else None
    print(json.dumps({"segment": args.segment, "quarter": args.quarter, "required": len(scenes),
                      "fully_cached_native_scenes": len(cached), "validated_crop_scenes": len(validated),
                      "pending_validation": len(scenes - validated), "staged": staged,
                      "latest_progress_riyadh": latest}, indent=2))


if __name__ == "__main__":
    main()
