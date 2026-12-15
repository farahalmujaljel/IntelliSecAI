"""Checksummed transfer of git-ignored research artifacts between devices.

A transfer manifest lists repository-relative paths with byte sizes and
SHA-256 digests. Packages are built only from files that match their recorded
checksum, never include files whose redistribution is restricted, and are
imported without silently replacing a different local file.
"""
from __future__ import annotations

import csv
import fnmatch
import hashlib
import io
import json
import shutil
import tarfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

# Images assembled from Esri World Imagery tiles. The layer is licensed under
# the Esri Master License Agreement and "is not intended to be used to export
# tiles for offline" use, so the mosaics stay on the device that fetched them.
# They can be rebuilt from the tile ranges and tile checksums recorded in each
# site's reference.json.
RESTRICTED_PATTERNS = {
    "outputs/review/reference_validation/sites/*/reference.png": "esri_world_imagery_export",
    "outputs/review/reference_validation/sites/*/registration.png": "esri_world_imagery_export",
    "outputs/review/reference_validation/sites/*/cells_*.png": "esri_world_imagery_export",
    "outputs/review/reference_validation/site_screen/previews/*.png": "esri_world_imagery_export",
    "outputs/review/reference_validation/site_screen/previews/*/*.png": "esri_world_imagery_export",
    "outputs/review/reference_validation/human_review/chips/*": "esri_world_imagery_export",
}
FORBIDDEN_NAMES = (".env", "*.netrc", "*credentials*", "*secret*", "*.pem", "*token*", "cdsapirc", ".cdsapirc")


@dataclass(frozen=True)
class Entry:
    path: str
    bytes: int
    sha256: str


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def safe_relative(path: str) -> str:
    """Return a normalised repository-relative POSIX path or raise."""
    posix = PurePosixPath(str(path).replace("\\", "/"))
    if posix.is_absolute() or ".." in posix.parts or not posix.parts:
        raise ValueError(f"unsafe artifact path: {path}")
    return posix.as_posix()


def restriction(path: str) -> str | None:
    rel = safe_relative(path)
    name = PurePosixPath(rel).name.lower()
    if any(fnmatch.fnmatch(name, pattern) for pattern in FORBIDDEN_NAMES):
        return "credential_or_secret"
    for pattern, reason in RESTRICTED_PATTERNS.items():
        if fnmatch.fnmatch(rel, pattern):
            return reason
    return None


PATH_KEYS = ("path", "relative_path", "repo_path", "file")
SIZE_KEYS = ("bytes", "size", "size_bytes", "file_size")
SHA_KEYS = ("sha256", "sha256sum", "checksum_sha256")


def _pick(row: dict, keys: tuple[str, ...], what: str, source: Path):
    for key in keys:
        if key in row and str(row[key]).strip() != "":
            return row[key]
    raise ValueError(f"{source}: a row has no {what} column (tried {', '.join(keys)})")


def load_manifest(path: Path) -> list[Entry]:
    """Read a JSON manifest ({"files": [...]}) or a CSV inventory with path, size and SHA-256 columns."""
    path = Path(path)
    if path.suffix.lower() == ".csv":
        with path.open(newline="") as handle:
            rows = list(csv.DictReader(handle))
    else:
        data = json.loads(path.read_text())
        rows = data["files"] if isinstance(data, dict) else data
    out = []
    for row in rows:
        rel = safe_relative(_pick(row, PATH_KEYS, "path", path))
        size = int(float(_pick(row, SIZE_KEYS, "size", path)))
        out.append(Entry(rel, size, str(_pick(row, SHA_KEYS, "sha256", path)).strip().lower()))
    return out


def entry_for(root: Path, rel: str) -> Entry:
    path = Path(root) / safe_relative(rel)
    return Entry(safe_relative(rel), path.stat().st_size, sha256_file(path))


def verify(root: Path, entries: list[Entry]) -> list[dict]:
    """Return one problem record per entry that is missing or differs."""
    problems = []
    for entry in entries:
        path = Path(root) / entry.path
        if not path.is_file():
            problems.append({"path": entry.path, "problem": "missing"})
            continue
        size = path.stat().st_size
        if size != entry.bytes:
            problems.append({"path": entry.path, "problem": "size", "expected": entry.bytes, "found": size})
            continue
        digest = sha256_file(path)
        if digest != entry.sha256:
            problems.append({"path": entry.path, "problem": "sha256", "expected": entry.sha256, "found": digest})
    return problems


def plan_import(source_root: Path, target_root: Path, entries: list[Entry]) -> dict:
    """Classify each incoming file as new, identical or conflicting.

    Source files are verified first; a conflict is a target file that exists
    with different content. Nothing is written here.
    """
    source_problems = verify(source_root, entries)
    bad = {p["path"] for p in source_problems}
    plan = {"new": [], "identical": [], "conflict": [], "source_problems": source_problems}
    for entry in entries:
        if entry.path in bad:
            continue
        target = Path(target_root) / entry.path
        if not target.exists():
            plan["new"].append(entry.path)
        elif target.is_file() and target.stat().st_size == entry.bytes and sha256_file(target) == entry.sha256:
            plan["identical"].append(entry.path)
        else:
            plan["conflict"].append(entry.path)
    return plan


def apply_import(source_root: Path, target_root: Path, entries: list[Entry], *,
                 keep_both: bool = False, provenance: dict | None = None) -> dict:
    """Copy new files; refuse conflicts unless ``keep_both`` writes ``.incoming`` copies."""
    plan = plan_import(source_root, target_root, entries)
    if plan["source_problems"]:
        raise ValueError(f"{len(plan['source_problems'])} source files fail verification; nothing imported")
    if plan["conflict"] and not keep_both:
        raise FileExistsError("conflicting local files (rerun with --keep-both to stage .incoming copies): "
                              + ", ".join(plan["conflict"][:10]))
    written = []
    for rel in plan["new"] + (plan["conflict"] if keep_both else []):
        destination = Path(target_root) / rel
        if rel in plan["conflict"]:
            destination = destination.with_name(destination.name + ".incoming")
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(source_root) / rel, destination)
        written.append(str(destination.relative_to(target_root)))
    by_path = {e.path: e for e in entries}
    record = {
        "imported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "provenance": provenance or {},
        "written": written,
        "identical_skipped": plan["identical"],
        "conflicts_staged_as_incoming": plan["conflict"] if keep_both else [],
        "files": [{"path": p, "bytes": by_path[p].bytes, "sha256": by_path[p].sha256}
                  for p in plan["new"] + plan["conflict"] if p in by_path],
    }
    return record


def build_package(root: Path, candidates: list[str], out_dir: Path, name: str, *,
                  expected: dict[str, Entry] | None = None, meta: dict | None = None) -> dict:
    """Write ``<name>.tar.gz`` with an embedded manifest, plus the manifest beside it.

    Files that are restricted, missing or differ from ``expected`` are listed
    under ``excluded`` with a reason and are never packed.
    """
    root = Path(root)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    included, excluded = [], []
    for rel in sorted(set(safe_relative(c) for c in candidates)):
        reason = restriction(rel)
        path = root / rel
        if reason:
            row = {"path": rel, "reason": reason}
            if path.is_file():
                row.update(bytes=path.stat().st_size, sha256=sha256_file(path))
            excluded.append(row)
            continue
        if not path.is_file():
            excluded.append({"path": rel, "reason": "missing"})
            continue
        entry = entry_for(root, rel)
        if expected and rel in expected and expected[rel] != entry:
            excluded.append({"path": rel, "reason": "checksum_differs_from_source_manifest"})
            continue
        included.append(entry)
    manifest = {
        "package": f"{name}.tar.gz",
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **(meta or {}),
        "file_count": len(included),
        "total_bytes": sum(e.bytes for e in included),
        "files": [e.__dict__ for e in included],
        "excluded": excluded,
    }
    manifest_bytes = (json.dumps(manifest, indent=2) + "\n").encode()
    tar_path = out_dir / f"{name}.tar.gz"
    with tarfile.open(tar_path, "w:gz", format=tarfile.PAX_FORMAT) as tar:
        info = tarfile.TarInfo(f"{name}/transfer_manifest.json")
        info.size, info.mtime, info.mode = len(manifest_bytes), int(datetime.now().timestamp()), 0o644
        tar.addfile(info, io.BytesIO(manifest_bytes))
        for entry in included:
            tar.add(root / entry.path, arcname=f"{name}/{entry.path}", recursive=False)
    (out_dir / f"{name}.manifest.json").write_bytes(manifest_bytes)
    digest = sha256_file(tar_path)
    (out_dir / f"{name}.tar.gz.sha256").write_text(f"{digest}  {name}.tar.gz\n")
    return manifest | {"package_sha256": digest, "package_bytes": tar_path.stat().st_size}


def reconcile(packed: list[Entry], inventory: list[Entry]) -> dict:
    """Compare a package's included files with the sender's full inventory."""
    inv = {e.path: e for e in inventory}
    pk = {e.path: e for e in packed}
    mismatched = sorted(p for p in pk.keys() & inv.keys() if (pk[p].sha256, pk[p].bytes) != (inv[p].sha256, inv[p].bytes))
    return {"inventory": len(inv), "packed": len(pk),
            "packed_and_listed": len(pk.keys() & inv.keys()) - len(mismatched),
            "inventory_only": sorted(inv.keys() - pk.keys()),
            "packed_not_in_inventory": sorted(pk.keys() - inv.keys()),
            "checksum_or_size_mismatch": mismatched}
