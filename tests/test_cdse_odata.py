from io import BytesIO
from unittest.mock import MagicMock, patch

import pytest

from mheel.cdse_odata import JP2, OData, ODataError


def response(status, data=b"", headers=None):
    result = MagicMock(status_code=status, headers=headers or {}, raw=BytesIO(data))
    result.__enter__.return_value = result
    return result


def test_probe_checks_partial_response_and_signature():
    client = OData(("fixture", "fixture"))
    headers = {"Content-Range": "bytes 0-1023/2048"}
    with patch.object(client, "open", return_value=response(206, JP2.ljust(1024), headers)):
        assert client.probe("fixture")["bytes_received"] == 1024
    with patch.object(client, "open", return_value=response(206, bytes(1024), headers)):
        with pytest.raises(ODataError, match="invalid JP2"):
            client.probe("fixture")


def test_authentication_failure_is_sanitized():
    with patch("mheel.cdse_odata.requests.post", return_value=response(403)):
        with pytest.raises(ODataError, match="OAuth HTTP 403"):
            OData(("fixture", "fixture")).authenticate()


def test_expired_token_is_reissued_after_unauthorized():
    client = OData(("fixture", "fixture"))
    oauth = response(200)
    oauth.json.side_effect = [
        {"access_token": "old", "expires_in": 1800},
        {"access_token": "new", "expires_in": 1800},
    ]
    with patch("mheel.cdse_odata.requests.post", return_value=oauth) as auth:
        with patch("mheel.cdse_odata.requests.get", side_effect=[response(401), response(206)]) as get:
            client.open("fixture", "bytes=0-1023")
    assert auth.call_count == 2
    assert get.call_args.kwargs["headers"]["Authorization"] == "Bearer new"


def test_download_failure_does_not_publish_file(tmp_path):
    client = OData(("fixture", "fixture"))
    truncated = response(200, headers={"Content-Length": "100"})
    truncated.iter_content.return_value = [JP2]
    with patch.object(client, "open", return_value=truncated):
        with pytest.raises(ODataError, match="incomplete"):
            client.download("fixture", tmp_path / "asset.jp2")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("headers", [{"Content-Length": "100"}, {}])
def test_staging_budget_covers_declared_and_streamed_sizes(tmp_path, headers):
    client = OData(("fixture", "fixture"))
    download = response(200, headers=headers)
    download.iter_content.return_value = [JP2, bytes(100)]
    existing = tmp_path / "existing.jp2"
    existing.write_bytes(JP2)
    with patch.object(client, "open", return_value=download):
        with pytest.raises(ODataError, match="staging budget"):
            client.download("fixture", tmp_path / "staged.jp2", max_bytes=16)
    assert list(tmp_path.iterdir()) == [existing]
    assert existing.read_bytes() == JP2
