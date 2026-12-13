"""Record the prediction-blind interpretation of the ten Salwa s0020 cells."""
from pathlib import Path

from mheel.io import read_csv, write_csv

PACKET = Path("outputs/review/sand_mapping_cross_corridor_followup/fresh_assessment/ahsa_salwa-s0020")
EVIDENCE = {
    "B01P01": "Vegetation and disturbed ground at access-road edge",
    "B01P02": "Mottled bare ground without diagnostic dune morphology",
    "B02P01": "Bright bare surface with tracks nearby and ambiguous substrate",
    "B02P02": "Disturbed patch with mixed bright and dark surfaces",
    "B03P01": "Bare ground near track and contrasting surface boundary",
    "B03P02": "Mottled ground near darker patch without diagnostic sand texture",
    "B04P01": "Pale track crosses cell and borders darker ground",
    "B04P02": "Cell crosses bright and darker bare-ground transition",
    "B05P01": "Uniform muted bare surface with ambiguous substrate",
    "B05P02": "Greenhouse edge with vegetation and exposed ground nearby",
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
            alignment_sensitive="two_dimensional_residual_not_quantified",
            exclusion_reason="Road profiles constrain only cross-road offset; independent landmark residual and shift test pending",
            approval_status="excluded_from_classifier_scoring",
        )
    write_csv(PACKET / "blind_review.csv", rows, list(rows[0]))


if __name__ == "__main__":
    main()
