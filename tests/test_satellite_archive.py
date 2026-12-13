from mheel import satellite_archive
from mheel.io import sha256, write_json
from mheel.satellite_review import staged_product_bytes


def test_staging_cap_counts_only_the_active_product(tmp_path):
    active = tmp_path / "stage" / "active"
    sibling = tmp_path / "stage" / "failed-sibling"
    active.mkdir(parents=True)
    sibling.mkdir(parents=True)
    (active / "band.jp2").write_bytes(b"a" * 11)
    (sibling / "retained.jp2").write_bytes(b"b" * 29)
    assert staged_product_bytes(active) == 11


def test_shared_product_kept_until_both_crops_commit(tmp_path, monkeypatch):
    base = tmp_path / "out"
    segments = ["c-s0001", "c-s0002"]
    scene = {"scene_id": "same-scene", "acquisition_utc": "2024-01-01T10:00:00Z"}
    cached = tmp_path / "existing.jp2"
    cached.write_bytes(b"user cache")
    opened = []

    def review(config, root, *, archive_batch, limit=None):
        segment = archive_batch["segment"]
        if not archive_batch.get("checkpoint_only"):
            return [{"segment_id": segment, "quarter": "2024Q1", "status": "complete"}]
        stage = archive_batch["shared_stage"]
        stage.mkdir(parents=True, exist_ok=True)
        native = stage / "native.jp2"
        if opened:
            assert native.read_bytes() == b"single stage"
        else:
            native.write_bytes(b"single stage")
        opened.append(segment)
        crop = base / segment / "2024Q1/crops/same-scene.npz"
        crop.parent.mkdir(parents=True)
        crop.write_bytes(segment.encode())
        write_json(crop.with_suffix(".json"), {
            "crop_sha256": sha256(crop), "audit": {"assets": {
                "staged": {"asset": str(native.relative_to(root)), "temporary_stage": True},
                "cached": {"asset": str(cached.relative_to(root))},
            }},
        })
        return []

    monkeypatch.setattr(satellite_archive, "build_satellite_review", review)
    assert satellite_archive._shared_batch({}, tmp_path, base, "c", "2024Q1",
        ("2024-01-01", "2024-03-31"), segments, {segment: [scene] for segment in segments}, 1, 400) == 2
    assert opened == segments
    assert not list(base.glob("_shared_stage/**/*.jp2"))
    assert cached.read_bytes() == b"user cache"
