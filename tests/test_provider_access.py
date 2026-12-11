import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np
import pandas as pd
import xarray as xr

from mheel.provider_access import check_cds, check_cdse
from mheel.weather import REQUIRED_NETCDF_VARIABLES, WeatherValidationError, validate_netcdf_payload


def _payload(root: Path, coordinate: str = "valid_time", *, times=None, variables=REQUIRED_NETCDF_VARIABLES) -> Path:
    times = pd.date_range("2024-01-01", periods=24, freq="h") if times is None else times
    dataset = xr.Dataset(
        {name: ((coordinate, "latitude", "longitude"), np.ones((len(times), 1, 1))) for name in variables},
        coords={coordinate: times, "latitude": [25.9], "longitude": [49.7]},
    )
    netcdf = root / "sample.nc"
    dataset.to_netcdf(netcdf)
    target = root / "sample.zip"
    with ZipFile(target, "w") as archive:
        archive.write(netcdf, netcdf.name)
    return target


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

    def test_valid_time_is_normalized_and_fully_validated(self):
        with tempfile.TemporaryDirectory() as temporary:
            audit, frame = validate_netcdf_payload(_payload(Path(temporary)), start="2024-01-01", end="2024-01-01", latitude=25.9, longitude=49.7)
        self.assertTrue(audit["valid"])
        self.assertEqual(audit["hour_count"], 24)
        self.assertEqual(audit["weather_value_count"], 120)
        self.assertEqual(frame.columns[0], "time")

    def test_time_coordinate_is_supported(self):
        with tempfile.TemporaryDirectory() as temporary:
            audit, _ = validate_netcdf_payload(_payload(Path(temporary), "time"), start="2024-01-01", end="2024-01-01", latitude=25.9, longitude=49.7)
        self.assertEqual(set(audit["source_time_coordinates"].values()), {"time"})

    def test_empty_temporal_dimension_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = _payload(Path(temporary), times=pd.DatetimeIndex([]))
            with self.assertRaisesRegex(WeatherValidationError, "temporal dimension is empty"):
                validate_netcdf_payload(path, start="2024-01-01", end="2024-01-01", latitude=25.9, longitude=49.7)

    def test_missing_hour_fails(self):
        times = pd.date_range("2024-01-01", periods=24, freq="h").delete(7)
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaisesRegex(WeatherValidationError, "missing 1 expected hourly timestamps"):
                validate_netcdf_payload(_payload(Path(temporary), times=times), start="2024-01-01", end="2024-01-01", latitude=25.9, longitude=49.7)

    def test_duplicate_timestamp_fails(self):
        times = pd.DatetimeIndex(list(pd.date_range("2024-01-01", periods=23, freq="h")) + [pd.Timestamp("2024-01-01 22:00")])
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaisesRegex(WeatherValidationError, "duplicate timestamps"):
                validate_netcdf_payload(_payload(Path(temporary), times=times), start="2024-01-01", end="2024-01-01", latitude=25.9, longitude=49.7)

    def test_missing_required_variable_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaisesRegex(WeatherValidationError, "missing required variables"):
                validate_netcdf_payload(_payload(Path(temporary), variables=REQUIRED_NETCDF_VARIABLES[:-1]), start="2024-01-01", end="2024-01-01", latitude=25.9, longitude=49.7)

    def test_misaligned_timestamps_across_members_fail(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "sample.zip"
            with ZipFile(target, "w") as archive:
                for index, variable in enumerate(REQUIRED_NETCDF_VARIABLES):
                    times = pd.date_range("2024-01-01", periods=24, freq="h")
                    if index == 1:
                        times = times + timedelta(hours=1)
                    dataset = xr.Dataset(
                        {variable: (("valid_time", "latitude", "longitude"), np.ones((24, 1, 1)))},
                        coords={"valid_time": times, "latitude": [25.9], "longitude": [49.7]},
                    )
                    member = root / f"{variable}.nc"
                    dataset.to_netcdf(member)
                    archive.write(member, member.name)
            with self.assertRaisesRegex(WeatherValidationError, "timestamps are not aligned"):
                validate_netcdf_payload(target, start="2024-01-01", end="2024-01-01", latitude=25.9, longitude=49.7)


if __name__ == "__main__":
    unittest.main()
