import json
import tarfile

import pytest

from mheel.artifact_transfer import (
    Entry, apply_import, build_package, entry_for, load_manifest, plan_import, restriction, safe_relative, verify,
)


def write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return rel


def test_restricted_and_unsafe_paths():
    assert restriction("outputs/review/reference_validation/sites/batha_haradh-s0065/reference.png")
    assert restriction("outputs/review/reference_validation/sites/x/cells_3.png")
    assert restriction("outputs/review/reference_validation/site_screen/previews/tiles/a.png")
    assert restriction("config/.cdsapirc") == "credential_or_secret"
    assert restriction("outputs/review/reference_validation/sites/x/blind_labels.csv") is None
    with pytest.raises(ValueError):
        safe_relative("../etc/passwd")
    with pytest.raises(ValueError):
        safe_relative("/abs/path")


def test_build_excludes_restricted_and_changed_files(tmp_path):
    ok = write(tmp_path, "outputs/review/reference_validation/a.csv", "x\n")
    img = write(tmp_path, "outputs/review/reference_validation/sites/s/reference.png", "png")
    changed = write(tmp_path, "outputs/review/reference_validation/b.json", "{}")
    expected = {changed: Entry(changed, 2, "0" * 64)}
    result = build_package(tmp_path, [ok, img, changed], tmp_path / "out", "pkg", expected=expected)
    assert [f["path"] for f in result["files"]] == [ok]
    reasons = {row["path"]: row["reason"] for row in result["excluded"]}
    assert reasons == {img: "esri_world_imagery_export", changed: "checksum_differs_from_source_manifest"}
    with tarfile.open(tmp_path / "out/pkg.tar.gz") as tar:
        names = tar.getnames()
    assert "pkg/transfer_manifest.json" in names and f"pkg/{ok}" in names and f"pkg/{img}" not in names
    assert (tmp_path / "out/pkg.tar.gz.sha256").read_text().split()[0] == result["package_sha256"]


def test_import_refuses_conflicts_and_stages_incoming(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    a = write(src, "outputs/a.csv", "new\n")
    b = write(src, "outputs/b.csv", "same\n")
    c = write(src, "outputs/c.csv", "incoming\n")
    write(dst, b, "same\n")
    write(dst, c, "local newer\n")
    entries = [entry_for(src, rel) for rel in (a, b, c)]
    plan = plan_import(src, dst, entries)
    assert plan["new"] == [a] and plan["identical"] == [b] and plan["conflict"] == [c]
    with pytest.raises(FileExistsError):
        apply_import(src, dst, entries)
    assert not (dst / a).exists()
    record = apply_import(src, dst, entries, keep_both=True)
    assert (dst / c).read_text() == "local newer\n"
    assert (dst / "outputs/c.csv.incoming").read_text() == "incoming\n"
    assert set(record["written"]) == {a, "outputs/c.csv.incoming"}


def test_import_refuses_corrupt_source(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    a = write(src, "outputs/a.csv", "data\n")
    entry = entry_for(src, a)
    (src / a).write_text("tampered\n")
    assert verify(src, [entry])[0]["problem"] in {"size", "sha256"}
    with pytest.raises(ValueError):
        apply_import(src, dst, [entry])


def test_manifest_accepts_size_or_bytes(tmp_path):
    path = tmp_path / "m.json"
    path.write_text(json.dumps({"files": [{"path": "a", "size": 3, "sha256": "AB"}, {"path": "b", "bytes": 4, "sha256": "cd"}]}))
    assert load_manifest(path) == [Entry("a", 3, "ab"), Entry("b", 4, "cd")]


def test_csv_inventory_with_alternative_column_names(tmp_path):
    path = tmp_path / "inventory.csv"
    path.write_text("relative_path,size_bytes,sha256\noutputs/a.json,12,ABC\n")
    assert load_manifest(path) == [Entry("outputs/a.json", 12, "abc")]
    bad = tmp_path / "bad.csv"
    bad.write_text("path,sha256\noutputs/a.json,abc\n")
    with pytest.raises(ValueError):
        load_manifest(bad)


def test_reconcile_separates_packed_from_inventory_only():
    from mheel.artifact_transfer import reconcile
    inventory = [Entry("a.json", 1, "x"), Entry("b.png", 2, "y"), Entry("c.csv", 3, "z")]
    packed = [Entry("a.json", 1, "x"), Entry("c.csv", 3, "WRONG")]
    r = reconcile(packed, inventory)
    assert r["packed_and_listed"] == 1 and r["inventory_only"] == ["b.png"]
    assert r["checksum_or_size_mismatch"] == ["c.csv"] and r["packed_not_in_inventory"] == []
