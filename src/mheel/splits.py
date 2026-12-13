from __future__ import annotations

from typing import Any

from .quarters import parse_quarter


def build_chronological_manifest(rows: list[dict[str, str]], config: dict[str, Any]) -> list[dict[str, str]]:
    """Assign the pooled primary split using target year only.

    Corridors stay pooled in every role; the later target periods are never
    available to training. Spatial/corridor holdouts are built separately.
    """
    train = set(config["splits"]["train_target_years"])
    validation = set(config["splits"]["validation_target_years"])
    test = set(config["splits"]["test_target_years"])
    output: list[dict[str, str]] = []
    for row in rows:
        year, _ = parse_quarter(row["target_quarter"])
        if year in train:
            role, reason = "train", "target year in 2021-2023"
        elif year in validation:
            role, reason = "validation", "target year in 2024"
        elif year in test:
            role, reason = "test", "target year in 2025"
        else:
            role, reason = "dropped", "target year outside configured split"
        output.append({
            "fold": "chronological_primary", "held_out_corridor": "",
            "corridor_id": row["corridor_id"], "segment_id": row["segment_id"],
            "issue_quarter": row["issue_quarter"], "target_quarter": row["target_quarter"],
            "role": role, "reason": reason,
        })
    return output


def build_loco_manifests(rows: list[dict[str, str]], config: dict[str, Any]) -> list[dict[str, str]]:
    train = set(config["splits"]["train_target_years"])
    validation = set(config["splits"]["validation_target_years"])
    test = set(config["splits"]["test_target_years"])
    output: list[dict[str, str]] = []
    for held_out in (item["id"] for item in config["corridors"]):
        for row in rows:
            year, _ = parse_quarter(row["target_quarter"])
            corridor = row["corridor_id"]
            if corridor == held_out and year in test:
                role, reason = "test", "held-out corridor and 2025 target"
            elif corridor != held_out and year in train:
                role, reason = "train", "non-held-out corridor and 2021-2023 target"
            elif corridor != held_out and year in validation:
                role, reason = "validation", "non-held-out corridor and 2024 target"
            else:
                role, reason = "dropped", "outside fold role/year rule"
            output.append({
                "fold": f"holdout_{held_out}", "held_out_corridor": held_out,
                "corridor_id": corridor, "segment_id": row["segment_id"],
                "issue_quarter": row["issue_quarter"], "target_quarter": row["target_quarter"],
                "role": role, "reason": reason,
            })
    return output

