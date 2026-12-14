"""Record blind s0010 evidence and render shifted cells for visual review."""
from pathlib import Path

from check_salwa_s0020_landmarks import main as render
from mheel.io import read_csv, write_csv

PACKET = Path("outputs/review/sand_mapping_cross_corridor_followup/targeted_two_class_screen/ahsa_salwa-s0010")
EVIDENCE = {
    "B01P01": "Bright bare lot near pavement; substrate unresolved",
    "B01P02": "Bare lot near junction and trees",
    "B02P01": "Compound edge with built and open surfaces",
    "B02P02": "Roadside border between paved and open surfaces",
    "B03P01": "Dense orchard canopy dominates all nine tested cell positions",
    "B03P02": "Orchard edge adjacent to buildings",
    "B04P01": "Roof and open-ground boundary",
    "B04P02": "Disturbed bare ground with uncertain substrate",
    "B05P01": "Small structures and open surfaces in close proximity",
    "B05P02": "Bright open lot with uncertain substrate",
}


if __name__ == "__main__":
    rows = read_csv(PACKET / "registered_cells.csv")
    for row in rows:
        row.update(reference_label="uncertain",
                   label_justification=EVIDENCE[row["sample_id"].rsplit("-", 1)[-1]],
                   reviewer="Codex blind imagery review",
                   approval_status="excluded_pending_registration_validation")
    write_csv(PACKET / "blind_review.csv", rows, list(rows[0]))
    render(PACKET, [
        ("northwest diagonal side-road intersection", (149, 215), (935, 215)),
        ("north warehouse roof centre", (293, 179), (1078, 177)),
        ("central side-road junction", (316, 417), (1100, 419)),
    ], ((15, 801), 101, 572, 626),
       check=("eastern large warehouse roof centre", (470, 270), (1252, 271)),
       interpretation=EVIDENCE, stable_cell="B03P01")
    final = read_csv(PACKET / "cell_shift_review.csv")
    for row in final:
        if (row["sample_id"].endswith("B03P01") and row["footprint_coverage"] == "covered_by_dated_polygon"
                and row["shifted_full_cells_inside_dated_footprint"] == "True"):
            row.update(revised_label="non_sand", approval_status="technical_blind_label_pending_project_review")
    write_csv(PACKET / "final_blind_review.csv", final, list(final[0]))
