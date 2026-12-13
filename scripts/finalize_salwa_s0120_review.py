"""Record the prediction-blind review of the Salwa s0120 contact sheet."""
from pathlib import Path

from mheel.io import read_csv, write_csv

PACKET = Path("outputs/review/sand_mapping_cross_corridor_followup/fresh_assessment/ahsa_salwa-s0120")
EVIDENCE = {
    "B01P01": "Bare ground on the edge of a pale track",
    "B01P02": "Orange bare ground near a linear boundary and built feature",
    "B02P01": "Mottled patch surrounded by a contrasting muted surface",
    "B02P02": "Orange bare patch adjacent to a distinct compound boundary",
    "B03P01": "Subtle transition between orange and muted bare surfaces",
    "B03P02": "Diffuse bare-ground patches without diagnostic texture",
    "B04P01": "Muted bare patch beside a diffuse orange margin",
    "B04P02": "Orange patch beside road margin with ambiguous substrate",
    "B05P01": "Muted patch surrounded by orange-toned ground",
    "B05P02": "Orange-toned bare surface near the road without diagnostic sand morphology",
}


def main():
    rows = read_csv(PACKET / "registered_cells.csv")
    assert {row["sample_id"].rsplit("-", 1)[-1] for row in rows} == EVIDENCE.keys()
    for row in rows:
        row.update(
            reference_label="uncertain",
            reviewer="Codex blind visual interpretation",
            label_justification=EVIDENCE[row["sample_id"].rsplit("-", 1)[-1]],
            registration_status="nominal_grid_only",
            exclusion_reason="Surface is mixed or substrate-ambiguous; independent two-axis alignment and shift stability are unverified",
            approval_status="excluded_from_classifier_scoring",
        )
    write_csv(PACKET / "blind_review.csv", rows, list(rows[0]))


if __name__ == "__main__":
    main()
