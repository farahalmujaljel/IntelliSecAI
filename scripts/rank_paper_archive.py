"""Rank missing composite work by structural forecast support before approval."""
from collections import defaultdict
from pathlib import Path

from mheel.io import load_config, read_csv, write_csv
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


if __name__ == "__main__":
    main()
