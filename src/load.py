"""Download Zillow ZHVI + Census ACS 5-year data and load them into SQLite.

The ACS tables come from the Census table-based summary files, which (unlike the
Census API) need no API key.
"""
from __future__ import annotations

import sqlite3
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
ACS_YEAR = 2023
ACS_URL = ("https://www2.census.gov/programs-surveys/acs/summary_file/{y}/"
           "table-based-SF/data/5YRData/acsdt5y{y}-{t}.dat")
ZHVI_URL = ("https://files.zillowstatic.com/research/public_csvs/zhvi/"
            "County_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv")
GEOJSON_URL = "https://raw.githubusercontent.com/plotly/datasets/master/geojson-counties-fips.json"

# table -> {summary-file column: name}
ACS_TABLES = {
    "b01003": {"B01003_E001": "population"},
    "b19013": {"B19013_E001": "median_income"},
    "b25064": {"B25064_E001": "median_rent"},
    "b25003": {"B25003_E001": "households", "B25003_E003": "renter_households"},
    "b17001": {"B17001_E001": "poverty_universe", "B17001_E002": "below_poverty"},
    "b25070": {"B25070_E001": "renters_total", "B25070_E011": "renters_not_computed",
               "B25070_E007": "burden_30_35", "B25070_E008": "burden_35_40",
               "B25070_E009": "burden_40_50", "B25070_E010": "burden_50_plus"},
}


def fetch(url: str, name: str) -> Path:
    path = DATA / name
    if not path.exists():
        DATA.mkdir(exist_ok=True)
        print("downloading", url)
        urllib.request.urlretrieve(url, path)
    return path


def read_acs_table(path: Path, columns: dict[str, str]) -> pd.DataFrame:
    df = pd.read_csv(path, sep="|", usecols=["GEO_ID", *columns])
    df = df[df["GEO_ID"].str.startswith("0500000US")].copy()  # counties only
    df["fips"] = df.pop("GEO_ID").str[-5:]
    df = df.rename(columns=columns).set_index("fips")
    return df.mask(df < 0)  # negative values are Census "not available" codes


def reshape_zhvi(wide: pd.DataFrame) -> pd.DataFrame:
    """Wide monthly ZHVI -> one row per county and month."""
    wide = wide.copy()
    wide["fips"] = (wide["StateCodeFIPS"].astype(int).astype(str).str.zfill(2)
                    + wide["MunicipalCodeFIPS"].astype(int).astype(str).str.zfill(3))
    months = [c for c in wide.columns if c[:2] in ("19", "20") and c.count("-") == 2]
    long = wide.melt(id_vars=["fips", "RegionName", "State"], value_vars=months,
                     var_name="month", value_name="zhvi").dropna(subset=["zhvi"])
    return long.rename(columns={"RegionName": "county", "State": "state"})


def build_database(db_path: Path = DATA / "housing.db") -> sqlite3.Connection:
    acs = pd.concat([read_acs_table(fetch(ACS_URL.format(y=ACS_YEAR, t=t), f"{t}.dat"), cols)
                     for t, cols in ACS_TABLES.items()], axis=1).reset_index()
    zhvi = reshape_zhvi(pd.read_csv(fetch(ZHVI_URL, "zhvi.csv")))
    con = sqlite3.connect(db_path)
    acs.to_sql("acs_county", con, if_exists="replace", index=False)
    zhvi.to_sql("zhvi_monthly", con, if_exists="replace", index=False)
    con.execute("CREATE INDEX IF NOT EXISTS ix_zhvi ON zhvi_monthly (fips, month)")
    con.commit()
    return con
