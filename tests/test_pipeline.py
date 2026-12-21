import sqlite3

import pandas as pd
import pytest

from src.load import read_acs_table, reshape_zhvi
from src.report import compute_index


def test_acs_keeps_counties_and_masks_codes(tmp_path):
    path = tmp_path / "t.dat"
    path.write_text("GEO_ID|B1_E001|B1_M001\n0100000US|10|1\n0500000US24033|90000|5\n"
                    "0500000US01001|-666666666|-1\n")
    df = read_acs_table(path, {"B1_E001": "median_income"})
    assert list(df.index) == ["24033", "01001"]
    assert df.loc["24033", "median_income"] == 90000
    assert pd.isna(df.loc["01001", "median_income"])


def test_zhvi_reshape_pads_fips():
    wide = pd.DataFrame({"RegionName": ["Autauga County"], "State": ["AL"], "StateCodeFIPS": [1],
                         "MunicipalCodeFIPS": [1], "2023-11-30": [None], "2023-12-31": [200000.0]})
    long = reshape_zhvi(wide)
    assert long[["fips", "month", "zhvi"]].values.tolist() == [["01001", "2023-12-31", 200000.0]]


def test_index_ranks_worst_county_first():
    con = sqlite3.connect(":memory:")
    acs, zhvi = [], []
    for i in range(4):  # county 3 is worst on every driver; county 4 is too small
        acs.append(dict(fips=str(i), population=60000 if i < 3 else 10, median_income=80000 - 9000 * i,
                        median_rent=1000, households=100, renter_households=20 + 10 * i,
                        poverty_universe=100, below_poverty=5 + 5 * i, renters_total=110,
                        renters_not_computed=10, burden_30_35=10 + i, burden_35_40=10,
                        burden_40_50=5, burden_50_plus=5))
        zhvi += [dict(fips=str(i), county=f"C{i}", state="XX", month="2018-12-31", zhvi=100000),
                 dict(fips=str(i), county=f"C{i}", state="XX", month="2023-12-31",
                      zhvi=150000 + 20000 * i)]
    pd.DataFrame(acs).to_sql("acs_county", con)
    pd.DataFrame(zhvi).to_sql("zhvi_monthly", con)
    df = compute_index(con)
    assert df["fips"].tolist() == ["2", "1", "0"]
    assert df.loc[0, "risk_index"] == pytest.approx(100)
    assert df.loc[2, "affordability_ratio"] == pytest.approx(150000 / 80000)
    assert df.loc[2, "rent_burden_rate"] == pytest.approx(0.30)
    assert df.loc[2, "price_growth_5y"] == pytest.approx(0.5)
