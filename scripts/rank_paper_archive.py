"""Rank missing composite work by structural forecast support before approval."""
from collections import defaultdict
import json

from mheel.io import load_config, read_csv, sha256, write_csv
from mheel.quarters import next_quarter


def main():
    config, root = load_config("configs/paper_2027.json")
    out = root / config["paths"]["outputs"] / "paper_2027"
    inventory = read_csv(out / "segment_quarter_audit.csv")
    scope = {item["id"] for item in config["corridors"]}
    rows = {(r["segment_id"], r["quarter"]): r for r in inventory if r["corridor_id"] in scope}
    roles = {str(year): role for role in ("train", "validation", "test")
             for year in config["splits"][f"{role}_target_years"]}
    batches = defaultdict(list)
    bundles = defaultdict(list)
    satellite = out.parent / "satellite"
    scene_index = defaultdict(set)
    for corridor in scope:
        for path in (satellite / "archive_inventory" / corridor).glob("*.json"):
            for scene in json.loads(path.read_text())["scenes"]:
                for segment in scene["segment_ids"]:
                    scene_index[(segment, path.stem)].add(scene["scene_id"])
    verified = set()
    for path in (satellite / "bounded_archive_review").glob("*/*/crops/*.json"):
        if path.parents[2].name.rsplit("-", 1)[0] not in scope:
            continue
        crop = path.with_suffix(".npz")
        record = json.loads(path.read_text())
        if crop.is_file() and record["audit"]["status"] == "validated" and sha256(crop) == record["crop_sha256"]:
            verified.add((path.parents[2].name, path.parents[1].name, path.stem))
    for (segment, lag), row in rows.items():
        issue = next_quarter(lag)
        target = next_quarter(issue)
        keys = [(segment, quarter) for quarter in (lag, issue, target)]
        role = roles.get(target[:4])
        if not role or any(key not in rows for key in keys):
            continue
        if rows[(segment, issue)]["weather_status"] != "available":
            continue
        missing = [rows[key] for key in keys if rows[key]["composite_status"] != "complete"]
        if missing and all(gap["expected_scenes"] != "0" for gap in missing):
            corridor = row["corridor_id"]
            held_out = corridor if role == "test" else next(iter(scope - {corridor}))
            periods = tuple(gap["quarter"] for gap in missing)
            bundles[(corridor, held_out, role, periods)].append((segment, target))
        for gap in missing:
            batches[(row["corridor_id"], gap["quarter"], role)].append((segment, target, len(missing)))
    ranked = []
    for (corridor, quarter, role), sequences in batches.items():
        direct = [item for item in sequences if item[2] == 1]
        ranked.append(dict(
            corridor_id=corridor, batch_quarter=quarter, target_split=role,
            immediately_unlocked_sequences=len(direct),
            immediately_unlocked_segments=len({item[0] for item in direct}),
            sequences_with_one_additional_gap=sum(item[2] == 2 for item in sequences),
            sequences_with_two_additional_gaps=sum(item[2] == 3 for item in sequences),
            candidate_segments=len({item[0] for item in sequences}),
            candidate_target_quarters=";".join(sorted({item[1] for item in sequences})),
        ))
    ranked.sort(key=lambda r: (-r["immediately_unlocked_segments"],
                               -r["immediately_unlocked_sequences"],
                               -r["sequences_with_one_additional_gap"],
                               -r["candidate_segments"], r["corridor_id"], r["batch_quarter"]))
    write_csv(out / "archive_batch_priority.csv", ranked, list(ranked[0]))
    bundle_rows = [
        dict(corridor_id=corridor, held_out_corridor=holdout, target_split=role,
             missing_quarters=";".join(periods), missing_quarter_count=len(periods),
             structural_sequences=len(sequences),
             distinct_segments=len({segment for segment, _ in sequences}),
             target_quarters=";".join(sorted({target for _, target in sequences})),
             segment_ids=";".join(sorted({segment for segment, _ in sequences})))
        for (corridor, holdout, role, periods), sequences in bundles.items()
    ]
    for bundle in bundle_rows:
        required = {(segment, quarter, scene)
                    for segment in bundle["segment_ids"].split(";")
                    for quarter in bundle["missing_quarters"].split(";")
                    for scene in scene_index[(segment, quarter)]}
        pending = required - verified
        unique_pending = {scene for _, _, scene in pending}
        bundle.update(required_scene_segment_crops=len(required),
                      verified_crops=len(required & verified),
                      pending_crops=len(pending),
                      unique_scenes_for_pending_crops=len(unique_pending),
                      shared_scene_crop_opportunities=len(pending)-len(unique_pending))
    bundle_rows.sort(key=lambda r: (r["missing_quarter_count"], -r["distinct_segments"],
                                    -r["structural_sequences"], r["corridor_id"], r["missing_quarters"]))
    if bundle_rows:
        write_csv(out / "archive_quarter_bundles.csv", bundle_rows, list(bundle_rows[0]))


if __name__ == "__main__":
    main()
