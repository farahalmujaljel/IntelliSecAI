"""Fetch named native assets of one exact CDSE Sentinel-2 L2A product and verify them.

    .venv/bin/python scripts/fetch_native_product.py 8eccec5e-b636-4394-a876-fd626c2fb46b \
        --name S2A_MSIL2A_20230701T071621_N0510_R006_T39RUJ_20240912T232057.SAFE \
        --baseline 05.10 --bands B04_10m B08_10m B11_20m [--dry-run]

Bounded: one product, the listed bands plus MTD_MSIL2A.xml and the granule's
MTD_TL.xml, nothing else. No other product or baseline is ever substituted:
the catalogue entry for the UUID must carry exactly the given name and
processor version, and the downloaded product metadata must state the same
baseline.

Downloads use the repository's CDSE credentials (CDSE_USERNAME with the
Keychain item "mheel-cdse", or an interactive prompt); this script never
stores or prints them. Bodies are fetched in ranged pieces (default 16 MiB)
that are retried on their own, so one stall does not restart a 114 MB band.

Files land in data/raw/satellite/odata/<UUID>/<file name>, the native cache
layout of mheel.satellite_review, and a manifest with per-file SHA-256, size,
source URL, JP2 signature, CRS, geotransform and resolution is written next
to them as native_manifest.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from time import sleep
from urllib.parse import quote

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mheel.cdse_odata import CATALOGUE, DOWNLOAD, JP2, OData, ODataError, credentials  # noqa: E402

ZIPPER = "https://zipper.dataspace.copernicus.eu/odata/v1/Products"
PIECE = 16 * 1024 * 1024
RESOLUTION = {"10m": 10.0, "20m": 20.0, "60m": 60.0}


def nodes(*parts: str) -> str:
    return "".join(f"/Nodes({quote(p, safe='')})" for p in parts)


def listing(uuid: str, *parts: str) -> list[dict]:
    response = requests.get(f"{ZIPPER}({uuid}){nodes(*parts)}/Nodes", timeout=60)
    response.raise_for_status()
    return response.json()["result"]


def catalogue(uuid: str) -> dict:
    response = requests.get(f"{CATALOGUE}({uuid})", params={"$expand": "Attributes"}, timeout=60)
    response.raise_for_status()
    data = response.json()
    attrs = {a["Name"]: a["Value"] for a in data.get("Attributes", [])}
    return {"id": data["Id"], "name": data["Name"], "online": data.get("Online"),
            "content_start": data["ContentDate"]["Start"], "processor_version": attrs.get("processorVersion"),
            "platform": attrs.get("platformSerialIdentifier"), "relative_orbit": attrs.get("relativeOrbitNumber"),
            "tile": attrs.get("tileId"), "product_type": attrs.get("productType")}


def plan(uuid: str, name: str, bands: list[str]) -> list[dict]:
    granules = listing(uuid, name, "GRANULE")
    if len(granules) != 1:
        raise SystemExit("expected exactly one granule")
    granule = granules[0]["Name"]
    wanted = [{"label": "product_metadata", "parts": [name, "MTD_MSIL2A.xml"]},
              {"label": "tile_metadata", "parts": [name, "GRANULE", granule, "MTD_TL.xml"]}]
    for band in bands:
        code, res = band.split("_")
        folder = f"R{res}"
        files = [f for f in listing(uuid, name, "GRANULE", granule, "IMG_DATA", folder)
                 if re.search(rf"_{code}_{res}\.jp2$", f["Name"])]
        if len(files) != 1:
            raise SystemExit(f"expected one {band} file in {folder}")
        wanted.append({"label": band, "parts": [name, "GRANULE", granule, "IMG_DATA", folder, files[0]["Name"]],
                       "resolution_m": RESOLUTION[res]})
    for w in wanted:
        parent = listing(uuid, *w["parts"][:-1])
        match = [f for f in parent if f["Name"] == w["parts"][-1]]
        w["expected_bytes"] = int(match[0]["ContentLength"])
        w["relative_path"] = "/".join(w["parts"])
        w["url"] = f"{DOWNLOAD}({uuid}){nodes(*w['parts'])}/$value"
    return wanted


def fetch(client: OData, url: str, target: Path, size: int) -> None:
    """Ranged download with per-piece retries; resumes from a partial file."""
    part = target.with_suffix(target.suffix + ".part")
    have = part.stat().st_size if part.exists() else 0
    with part.open("ab") as handle:
        while have < size:
            end = min(have + PIECE, size) - 1
            for attempt in range(6):
                try:
                    with client.open(url, f"bytes={have}-{end}") as response:
                        data = response.raw.read(end - have + 1)
                    if len(data) != end - have + 1:
                        raise ODataError("short piece")
                    break
                except (ODataError, requests.RequestException) as exc:
                    if attempt == 5:
                        raise ODataError(f"piece {have}-{end} failed: {exc}") from None
                    sleep(min(60, 2 ** attempt))
            handle.write(data)
            handle.flush()
            have += len(data)
            print(f"  {target.name}: {have:,}/{size:,}", flush=True)
    part.replace(target)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def check_jp2(path: Path, resolution: float) -> dict:
    import rasterio
    with path.open("rb") as handle:
        signature = handle.read(len(JP2)) == JP2
    with rasterio.open(path) as src:
        return {"jp2_signature": signature, "crs": str(src.crs), "transform": list(src.transform)[:6],
                "width": src.width, "height": src.height, "resolution_m": list(src.res), "dtype": src.dtypes[0],
                "resolution_ok": all(abs(r - resolution) < 1e-6 for r in src.res)}


def baseline_from(xml: Path) -> str | None:
    for element in ET.parse(xml).iter():
        if element.tag.endswith("PROCESSING_BASELINE"):
            return (element.text or "").strip()
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("uuid")
    ap.add_argument("--name", required=True)
    ap.add_argument("--baseline", required=True)
    ap.add_argument("--bands", nargs="+", required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    meta = catalogue(a.uuid)
    if meta["name"] != a.name or meta["processor_version"] != a.baseline:
        raise SystemExit(f"catalogue identity mismatch: {meta}")
    assets = plan(a.uuid, a.name, a.bands)
    print(json.dumps({"catalogue": meta, "assets": [{k: w[k] for k in ("label", "relative_path", "expected_bytes")}
                                                     for w in assets]}, indent=2))
    if a.dry_run:
        return 0
    login = credentials()
    if login is None:
        raise SystemExit("no CDSE credentials: set CDSE_USERNAME and the Keychain item mheel-cdse, or run in a terminal")
    client = OData(login)
    out = ROOT / "data/raw/satellite/odata" / a.uuid
    out.mkdir(parents=True, exist_ok=True)
    records = []
    for w in assets:
        target = out / w["parts"][-1]
        if not (target.exists() and target.stat().st_size == w["expected_bytes"]):
            fetch(client, w["url"], target, w["expected_bytes"])
        record = {"label": w["label"], "file": target.name, "safe_path": w["relative_path"], "source_url": w["url"],
                  "bytes": target.stat().st_size, "expected_bytes": w["expected_bytes"], "sha256": sha256(target)}
        if target.suffix == ".jp2":
            record.update(check_jp2(target, w["resolution_m"]))
        records.append(record)
    baseline = baseline_from(out / "MTD_MSIL2A.xml")
    checks = {"sizes_exact": all(r["bytes"] == r["expected_bytes"] for r in records),
              "jp2_signatures": all(r.get("jp2_signature", True) for r in records),
              "resolutions": all(r.get("resolution_ok", True) for r in records),
              "crs_epsg32639": all(r.get("crs", "EPSG:32639") == "EPSG:32639" for r in records),
              "metadata_baseline": baseline == a.baseline}
    manifest = {"product_uuid": a.uuid, "product_name": a.name, "catalogue": meta, "metadata_baseline": baseline,
                "retrieved_utc": datetime.now(timezone.utc).isoformat(), "files": records, "checks": checks,
                "note": "transfer implies no approval; native-versus-COG comparison happens on the receiving device"}
    (out / "native_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"checks": checks, "files": [(r["file"], r["bytes"], r["sha256"]) for r in records]}, indent=2))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
