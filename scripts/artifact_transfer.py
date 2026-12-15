"""Build, verify and import checksummed artifact packages between devices.

    # Batool -> Farah: package the reference-validation outputs
    .venv/bin/python scripts/artifact_transfer.py build --name reference_validation_transfer_2026-12-15 \
        --manifest outputs/review/reference_validation/artifact_manifest.json \
        --dir outputs/review/reference_validation --dir outputs/review/target_validation_provisional/cog_repeatability_brightness_gap

    # On the receiving device, after extracting into a scratch folder
    .venv/bin/python scripts/artifact_transfer.py verify <extracted>/<name>/transfer_manifest.json --root <extracted>/<name>
    .venv/bin/python scripts/artifact_transfer.py import <extracted>/<name>/transfer_manifest.json --from <extracted>/<name> --to .

Restricted imagery (Esri World Imagery exports) and credential-like files are
never packed; they are listed under ``excluded`` in the manifest.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mheel.artifact_transfer import apply_import, build_package, load_manifest, plan_import, verify  # noqa: E402

OUT = ROOT / "outputs/transfer"


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def cmd_build(a) -> int:
    expected = {}
    candidates: list[str] = []
    for manifest in a.manifest:
        for entry in load_manifest(Path(manifest)):
            expected[entry.path] = entry
            candidates.append(entry.path)
    candidates += [str(Path(f)) for f in a.file]
    for directory in a.dir:
        base = ROOT / directory
        candidates += [str(p.relative_to(ROOT)) for p in base.rglob("*") if p.is_file() and p.name != ".DS_Store"]
    meta = {"source_branch": git("branch", "--show-current"), "source_commit": git("rev-parse", "HEAD"),
            "source_manifests": a.manifest,
            "excluded_imagery_note": ("Esri World Imagery mosaics are not redistributed. Rebuild them on the "
                                      "receiving device with scripts/register_reference_site.py and "
                                      "scripts/blind_cell_sheet.py; reference.json records the tile range and "
                                      "tiles_sha256 to confirm the same imagery was served.")}
    result = build_package(ROOT, candidates, Path(a.out_dir), a.name, expected=expected, meta=meta)
    summary = {k: result[k] for k in ("package", "file_count", "total_bytes", "package_bytes", "package_sha256",
                                      "source_branch", "source_commit")}
    summary["excluded_by_reason"] = {}
    for row in result["excluded"]:
        summary["excluded_by_reason"][row["reason"]] = summary["excluded_by_reason"].get(row["reason"], 0) + 1
    print(json.dumps(summary, indent=2))
    return 1 if summary["excluded_by_reason"].get("checksum_differs_from_source_manifest") else 0


def cmd_verify(a) -> int:
    problems = verify(Path(a.root), load_manifest(Path(a.manifest)))
    print(json.dumps({"checked": len(load_manifest(Path(a.manifest))), "problems": problems}, indent=2))
    return 1 if problems else 0


def cmd_import(a) -> int:
    entries = load_manifest(Path(a.manifest))
    if a.dry_run:
        plan = plan_import(Path(a.source), Path(a.to), entries)
        print(json.dumps({k: (v if k == "source_problems" else len(v)) for k, v in plan.items()}
                         | {"conflicts": plan["conflict"]}, indent=2))
        return 1 if plan["source_problems"] or plan["conflict"] else 0
    data = json.loads(Path(a.manifest).read_text())
    provenance = {k: data.get(k) for k in ("package", "created", "source_branch", "source_commit") if isinstance(data, dict)}
    provenance["manifest_path"] = str(a.manifest)
    record = apply_import(Path(a.source), Path(a.to), entries, keep_both=a.keep_both, provenance=provenance)
    log = Path(a.to) / "outputs/transfer/import_log.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a") as handle:
        handle.write(json.dumps(record) + "\n")
    print(json.dumps({"written": len(record["written"]), "identical_skipped": len(record["identical_skipped"]),
                      "conflicts_staged_as_incoming": record["conflicts_staged_as_incoming"],
                      "log": str(log)}, indent=2))
    return 0


def cmd_reconcile(a) -> int:
    from mheel.artifact_transfer import reconcile
    result = reconcile(load_manifest(Path(a.package_manifest)), load_manifest(Path(a.inventory)))
    print(json.dumps(result, indent=2))
    return 1 if result["checksum_or_size_mismatch"] or result["packed_not_in_inventory"] else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    b.add_argument("--name", required=True)
    b.add_argument("--manifest", action="append", default=[])
    b.add_argument("--dir", action="append", default=[])
    b.add_argument("--file", action="append", default=[], help="repository-relative file to add")
    b.add_argument("--out-dir", default=str(OUT))
    b.set_defaults(func=cmd_build)
    v = sub.add_parser("verify")
    v.add_argument("manifest")
    v.add_argument("--root", default=str(ROOT))
    v.set_defaults(func=cmd_verify)
    i = sub.add_parser("import")
    i.add_argument("manifest")
    i.add_argument("--from", dest="source", required=True)
    i.add_argument("--to", default=str(ROOT))
    i.add_argument("--keep-both", action="store_true", help="stage conflicting files as <name>.incoming")
    i.add_argument("--dry-run", action="store_true")
    i.set_defaults(func=cmd_import)
    r = sub.add_parser("reconcile", help="compare a package manifest with the sender's full inventory")
    r.add_argument("package_manifest")
    r.add_argument("inventory")
    r.set_defaults(func=cmd_reconcile)
    a = ap.parse_args()
    return a.func(a)


if __name__ == "__main__":
    raise SystemExit(main())
