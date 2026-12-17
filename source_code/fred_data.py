"""Load the public FRED series used to estimate the GSEs' risk-factor volatilities.

By default the series are read from the cached file ``inputs/fred_series.csv``,
so replicating the results does not require a FRED API key or an internet
connection. To refresh the cache, run the main program with ``--refresh-data``
and set the ``FRED_API_KEY`` environment variable. (Keys are free:
https://fred.stlouisfed.org/docs/api/api_key.html.) Never store a key in the code.
"""

import os
from pathlib import Path

import pandas as pd
import requests

FRED_URL = "https://api.stlouisfed.org/fred/series/observations"
START_DATE = "2000-01-01"

# Column name used in this project -> FRED series ID.
SERIES = {
    "rates_10y": "DGS10",              # 10-year Treasury yield, percent, daily
    "rates_2y": "DGS2",                # 2-year Treasury yield, percent, daily
    "mortgage_rate": "MORTGAGE30US",   # 30-year fixed mortgage rate, percent, weekly
    "delinquency": "DRSFRMACBS",       # Delinquency rate, single-family mortgages, quarterly
    "hpi": "HPIPONM226S",              # FHFA purchase-only house price index, monthly
}


def _download_series(series_id, api_key):
    params = {
        "series_id": series_id,
        "api_key": api_key,
        "file_type": "json",
        "observation_start": START_DATE,
    }
    response = requests.get(FRED_URL, params=params, timeout=30)
    response.raise_for_status()
    obs = pd.DataFrame(response.json()["observations"])
    obs["date"] = pd.to_datetime(obs["date"])
    obs["value"] = pd.to_numeric(obs["value"], errors="coerce")
    return obs.set_index("date")["value"]


def refresh_cache(cache_path):
    """Download every series from FRED and save them to ``cache_path`` (CSV)."""
    api_key = os.environ.get("FRED_API_KEY")
    if not api_key:
        raise RuntimeError(
            "Set the FRED_API_KEY environment variable to download data from FRED."
        )
    raw = pd.DataFrame({name: _download_series(sid, api_key) for name, sid in SERIES.items()})
    cache_path = Path(cache_path)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    raw.to_csv(cache_path, index_label="date")
    return raw


def load_series(cache_path, refresh=False):
    """Return the raw series as a DataFrame indexed by date.

    Args:
        cache_path: Location of the cached CSV.
        refresh: If true, download fresh data from FRED (requires an API key)
            and overwrite the cache.
    """
    cache_path = Path(cache_path)
    if refresh:
        return refresh_cache(cache_path)
    if not cache_path.exists():
        raise FileNotFoundError(
            f"{cache_path} not found. Run with --refresh-data (and FRED_API_KEY set) "
            "to create it."
        )
    return pd.read_csv(cache_path, index_col="date", parse_dates=True)
