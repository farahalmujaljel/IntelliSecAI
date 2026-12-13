"""Save the blind visual assessment of the Batha s0040 contact sheet."""
import json
from pathlib import Path

from mheel.io import read_csv, write_csv, write_json

PACKET = Path("outputs/review/sand_mapping_cross_corridor_followup/fresh_assessment/batha_haradh-s0040")
EVIDENCE = {
    "B01P01": "Mottled bare ground near a linear track",
    "B01P02": "Orange bare patch beside tracks with poorly resolved boundaries",
    "B02P01": "Bare ground with a diagonal track crossing the surrounding footprint",
    "B02P02": "Diffuse orange patch with indistinct edges",
    "B03P01": "Muted bare strip between pale linear features",
    "B03P02": "Orange and muted surfaces meet near the cell",
    "B04P01": "Muted surface between a bright patch and a pale track",
    "B04P02": "Linear disturbance with mixed adjacent surfaces",
    "B05P01": "Dark spot within muted ground beside a pale band",
    "B05P02": "Muted bare ground near branching tracks",
}


def main():
    rows = read_csv(PACKET / "registered_cells.csv")
    summary = json.loads((PACKET / "alignment_summary.json").read_text())
    assert {row["sample_id"].rsplit("-", 1)[-1] for row in rows} == EVIDENCE.keys()
    for row in rows:
        row.update(reference_label="uncertain",
                   reviewer="Codex blind visual interpretation",
                   label_justification=EVIDENCE[row["sample_id"].rsplit("-", 1)[-1]],
                   alignment_sensitive="cannot_bound_along_road_displacement",
                   registration_status="nominal_grid_only",
                   exclusion_reason="No distinct cross-image landmark constrains along-road shift at 10 m",
                   approval_status="excluded_from_classifier_scoring")
    write_csv(PACKET / "blind_review.csv", rows, list(rows[0]))
    write_json(PACKET / "review_status.json", {
        "labels": {"sand": 0, "non_sand": 0, "uncertain": len(rows)},
        "full_cells_covered_by_dated_polygon": sum(
            row["footprint_coverage"] == "covered_by_dated_polygon" for row in rows),
        "accepted_registration_count": 0,
        "road_cross_section_rmse_m": summary["rmse_m"],
        "road_cross_section_max_residual_m": summary["maximum_residual_m"],
        "classifier_scored": False,
    })


if __name__ == "__main__":
    main()
