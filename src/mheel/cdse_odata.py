"""CDSE native Sentinel-2 asset downloads."""
from getpass import getpass
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from time import monotonic, sleep
from urllib.parse import quote
from uuid import UUID

import requests

TOKEN = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
CATALOGUE = "https://catalogue.dataspace.copernicus.eu/odata/v1/Products"
DOWNLOAD = "https://download.dataspace.copernicus.eu/odata/v1/Products"
JP2 = b"\x00\x00\x00\x0cjP  \r\n\x87\n"


class ODataError(RuntimeError):
    pass


def credentials():
    username = os.getenv("CDSE_USERNAME")
    if sys.platform == "darwin":
        query = ["security", "find-generic-password", "-s", "mheel-cdse"]
        if not username:
            metadata = subprocess.run(query, capture_output=True, text=True, timeout=15)
            if metadata.returncode == 0:
                account = re.search(r'^\s*"acct"<blob>="([^"\n]+)"', metadata.stdout, re.MULTILINE)
                if account:
                    username = account.group(1)
        if username:
            result = subprocess.run(
                [*query, "-a", username, "-w"],
                capture_output=True, text=True, timeout=15,
            )
            if result.returncode == 0 and result.stdout.strip():
                return username, result.stdout.rstrip("\n")
    if sys.stdin.isatty():
        username = username or input("CDSE username: ").strip()
        return username, getpass("CDSE password: ")
    return None


class OData:
    def __init__(self, login):
        self.login = login
        self.token = ""
        self.expires = 0

    def authenticate(self):
        if monotonic() < self.expires:
            return
        username, password = self.login
        with requests.post(TOKEN, data={"client_id": "cdse-public", "grant_type": "password",
                                        "username": username, "password": password}, timeout=30) as response:
            if response.status_code != 200:
                raise ODataError(f"OAuth HTTP {response.status_code}")
            payload = response.json()
        self.token = payload["access_token"]
        self.expires = monotonic() + max(0, int(payload["expires_in"]) - 60)

    def resolve(self, name):
        if not re.fullmatch(r"S2[A-Z]_MSIL2A_[A-Z0-9_]+\.SAFE", name):
            raise ODataError("invalid Sentinel-2 product name")
        with requests.get(CATALOGUE, params={"$filter": f"Name eq '{name}'"}, timeout=30) as response:
            response.raise_for_status()
            matches = [p for p in response.json()["value"] if p["Name"] == name]
        if len(matches) != 1:
            raise ODataError("expected one exact catalogue match")
        return str(UUID(matches[0]["Id"]))

    @staticmethod
    def url(product, name, href):
        parts = href.split("/")
        nodes = "".join(f"/Nodes({quote(part, safe='')})" for part in parts[parts.index(name):])
        return f"{DOWNLOAD}({UUID(product)}){nodes}/$value"

    def open(self, url, byte_range=None, timeout=(15, 90)):
        for attempt in range(3):
            self.authenticate()
            headers = {"Authorization": f"Bearer {self.token}", "Accept-Encoding": "identity"}
            if byte_range:
                headers["Range"] = byte_range
            try:
                response = requests.get(url, headers=headers, stream=True, timeout=timeout)
            except (requests.ConnectionError, requests.Timeout):
                if attempt == 2:
                    raise ODataError("download connection failed") from None
                sleep(2 ** attempt)
                continue
            status = response.status_code
            if status == (206 if byte_range else 200):
                return response
            retry_after = response.headers.get("Retry-After", "")
            response.close()
            if status == 401 and attempt == 0:
                self.expires = 0
                continue
            if status in {429, 500, 502, 503, 504} and attempt < 2:
                delay = int(retry_after) if retry_after.isdecimal() else 2 ** attempt
                if delay <= 60:
                    sleep(delay)
                    continue
            raise ODataError(f"download HTTP {status}")
        raise ODataError("download retries exhausted")

    def probe(self, url):
        with self.open(url, "bytes=0-1023") as response:
            data = response.raw.read(1024)
            if (len(data) != 1024 or not data.startswith(JP2)
                    or not re.fullmatch(r"bytes 0-1023/\d+", response.headers.get("Content-Range", ""))):
                raise ODataError("invalid JP2 range response")
        return {"http_status": 206, "bytes_received": 1024, "jp2_signature": True}

    def download(self, url, target: Path, *, max_bytes=None):
        failures = []
        for attempt in range(3):
            try:
                return self._download_once(url, target, max_bytes=max_bytes)
            except (requests.exceptions.ChunkedEncodingError, requests.ConnectionError, requests.Timeout) as exc:
                failures.append({
                    "exception_type": type(exc).__name__,
                    "bytes_received": getattr(exc, "bytes_received", None),
                    "content_length": getattr(exc, "content_length", None),
                    "http_status": getattr(exc, "asset_http_status", None),
                })
                if attempt == 2:
                    error = ODataError("asset body interrupted after three attempts")
                    error.download_attempts = failures
                    raise error from None
                sleep(2 ** attempt)

    def _download_once(self, url, target: Path, *, max_bytes=None):
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as handle:
            temporary = Path(handle.name)
        expected = None
        status = None
        try:
            with self.open(url) as response, temporary.open("wb") as handle:
                status = response.status_code
                expected = response.headers.get("Content-Length")
                if max_bytes is not None and expected is not None and int(expected) > max_bytes:
                    raise ODataError("native asset exceeds staging budget")
                written = 0
                for chunk in response.iter_content(1024 * 1024):
                    written += len(chunk)
                    if max_bytes is not None and written > max_bytes:
                        raise ODataError("native asset exceeds staging budget")
                    handle.write(chunk)
            if expected is not None and temporary.stat().st_size != int(expected):
                raise ODataError("incomplete native asset")
            if target.suffix == ".jp2":
                with temporary.open("rb") as handle:
                    if handle.read(len(JP2)) != JP2:
                        raise ODataError("invalid JP2 signature")
            temporary.replace(target)
        except (requests.exceptions.ChunkedEncodingError, requests.ConnectionError, requests.Timeout) as exc:
            exc.bytes_received = temporary.stat().st_size
            exc.content_length = int(expected) if expected is not None else None
            exc.asset_http_status = status
            raise
        finally:
            temporary.unlink(missing_ok=True)
