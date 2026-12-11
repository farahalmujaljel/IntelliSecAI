# Canonical panel data dictionary

Quarterly wind features include mean eastward `u10` and northward `v10` in m/s. Directional components average the unit vectors pointing toward the source of the wind. They use `-u10/speed` eastward and `-v10/speed` northward over non-calm hours. An all-calm quarter has blank directional components. Relative humidity uses the Magnus approximation from hourly temperature and dew point in Celsius, clipped to 0–100% before averaging.

Required fields:

| Field | Meaning |
|---|---|
| `target_version` | Frozen mapping-rule and coverage-rule version |
| `corridor_id`, `segment_id` | Stable text identifiers; never numeric-coerced |
| `issue_quarter` | Forecast issue quarter, `YYYYQn` |
| `target_quarter` | Exact next calendar quarter |
| `feature_cutoff_utc` | Latest timestamp allowed for predictors |
| `latest_observation_utc` | Latest actual input timestamp |
| `sand_percent` | Available historical mapped sand percentage |
| `target_sand_percent` | Next-quarter outcome; blank when unavailable/ineligible |
| `valid_coverage` | Valid observed area divided by total area, from 0 to 1 |
| `scene_count` | Count of contributing scenes after overlap handling |
| `qa_status` | Eligibility or explicit exclusion reason |
| `weather_*` | Historical weather only, with unit-bearing names preferred |
| `provenance_id` | Key to scene/weather/source records |

Percentages use 0–100; fractions use 0–1. Blank means missing. Zero is an observation, never a missing-value code. The key is `(target_version, corridor_id, segment_id, issue_quarter)`.

ERA5-Land NetCDF inputs may expose `time` or `valid_time`; both are normalized to the internal UTC field `time` only after strict payload validation. For `reanalysis-era5-land-timeseries`, `tp` is already de-accumulated to hourly depth in metres. `weather_rainfall_sum_m` is therefore the sum of validated hourly `tp` values over the feature period, with no filling or second de-accumulation.

