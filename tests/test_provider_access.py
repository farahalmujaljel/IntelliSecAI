import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mheel.provider_access import check_cds, check_cdse


class ProviderAccessTests(unittest.TestCase):
    def test_missing_credentials_are_sanitized_and_independent(self):
        config = {"paths": {"outputs": "outputs"}, "sources": {"weather_dataset": "reanalysis-era5-land-timeseries"}}
        with tempfile.TemporaryDirectory() as temporary, patch.dict("os.environ", {}, clear=True), patch("pathlib.Path.home", return_value=Path(temporary) / "empty-home"):
            root = Path(temporary)
            cds = check_cds(config, root)
            cdse = check_cdse(config, root)
            self.assertEqual(cds["status"], "blocked_missing_credentials")
            self.assertEqual(cdse["status"], "blocked_missing_credentials")
            self.assertFalse(cds["retrieval_attempted"])
            self.assertFalse(cdse["retrieval_attempted"])
            self.assertFalse(cds["credentials_present"])
            self.assertFalse(cdse["credentials_present"])


if __name__ == "__main__":
    unittest.main()
