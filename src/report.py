"""Build the index, dashboards, and policy brief:  python -m src.report"""
from __future__ import annotations

import json
from pathlib import Path

import folium
import pandas as pd
import plotly.express as px

from src.load import GEOJSON_URL, ROOT, build_database, fetch

RESULTS = ROOT / "results"
DRIVERS = {"r_affordability": "home prices relative to income", "r_growth": "5-year price growth",
           "r_burden": "rent burden", "r_renters": "share of renters", "r_poverty": "poverty rate"}


def compute_index(con) -> pd.DataFrame:
    con.executescript((ROOT / "sql" / "risk_index.sql").read_text())
    return pd.read_sql("SELECT * FROM county_risk ORDER BY risk_rank, fips", con)


def round_coords(node):
    if isinstance(node, float):
        return round(node, 3)
    return [round_coords(n) for n in node] if isinstance(node, list) else node


def load_geojson(fips: set[str]) -> dict:
    geo = json.loads(fetch(GEOJSON_URL, "counties.geojson").read_text(encoding="latin-1"))
    geo["features"] = [f for f in geo["features"] if f["id"] in fips]
    for f in geo["features"]:
        f["geometry"]["coordinates"] = round_coords(f["geometry"]["coordinates"])
    return geo


def plotly_dashboard(df: pd.DataFrame, geo: dict):
    fig = px.choropleth(
        df, geojson=geo, locations="fips", color="risk_index", scope="usa",
        color_continuous_scale="YlOrRd", hover_name="label",
        hover_data={"fips": False, "risk_index": ":.1f", "risk_rank": True,
                    "affordability_ratio": ":.2f", "price_growth_5y": ":.0%",
                    "rent_burden_rate": ":.0%", "renter_share": ":.0%", "poverty_rate": ":.0%"},
        title="County displacement-risk index (0-100, counties with 50k+ people)")
    fig.update_layout(margin=dict(l=0, r=0, t=50, b=0))
    fig.write_html(RESULTS / "choropleth_plotly.html", include_plotlyjs="cdn")


def folium_map(df: pd.DataFrame, geo: dict):
    by_fips = df.set_index("fips")
    for f in geo["features"]:
        r = by_fips.loc[f["id"]]
        f["properties"] = {"county": r["label"], "index": round(r["risk_index"], 1),
                           "rank": int(r["risk_rank"]),
                           "price_to_income": round(r["affordability_ratio"], 2)}
    m = folium.Map(location=[39, -96], zoom_start=4, tiles="OpenStreetMap")
    layer = folium.Choropleth(geo_data=geo, data=df, columns=["fips", "risk_index"],
                              key_on="feature.id", fill_color="YlOrRd", line_weight=0.2,
                              legend_name="Displacement-risk index").add_to(m)
    layer.geojson.add_child(folium.GeoJsonTooltip(["county", "index", "rank", "price_to_income"]))
    m.save(RESULTS / "map_folium.html")


def policy_brief(top: pd.DataFrame, n_counties: int) -> str:
    """Eight highest-poverty counties within the top 50."""
    focus = top.sort_values("poverty_rate", ascending=False).head(8)
    lines = ["# Policy brief: eight under-resourced, high-risk housing markets", "",
             f"Of {n_counties} counties with at least 50,000 residents, these eight have the highest "
             "poverty rates among the 50 with the highest displacement-risk index. "
             "Generated from the data by `src/report.py`.", "",
             "| County | Risk rank | Price-to-income | 5-yr price growth | Rent-burdened renters | "
             "Renters | Poverty |", "|---|---|---|---|---|---|---|"]
    for r in focus.itertuples():
        lines.append(f"| {r.label} | {r.risk_rank} | {r.affordability_ratio:.1f} | "
                     f"{r.price_growth_5y:.0%} | {r.rent_burden_rate:.0%} | "
                     f"{r.renter_share:.0%} | {r.poverty_rate:.0%} |")
    lines += ["", "## What drives each market", ""]
    for r in focus.itertuples():
        first, second = sorted(DRIVERS, key=lambda d: getattr(r, d), reverse=True)[:2]
        lines.append(f"- **{r.label}**: ranks highest on {DRIVERS[first]} "
                     f"({getattr(r, first):.0%} percentile), then {DRIVERS[second]} "
                     f"({getattr(r, second):.0%} percentile).")
    lines += ["", "## How to use this", "",
              "- Where rent burden and renter share lead, renter protections and rental assistance "
              "address the measured pressure most directly.",
              "- Where price growth or price-to-income leads, preserving existing affordable units "
              "and adding supply are the closer match.",
              "- The index ranks exposure to displacement pressure. It does not measure how many "
              "households were displaced, and it does not establish causes.", ""]
    return "\n".join(lines)


def main():
    RESULTS.mkdir(exist_ok=True)
    df = compute_index(build_database())
    df["label"] = df["county"] + ", " + df["state"]
    top = df.head(50)
    top.drop(columns=[c for c in df if c.startswith("r_")]).round(4).to_csv(
        RESULTS / "top_50_counties.csv", index=False)
    geo = load_geojson(set(df["fips"]))
    plotly_dashboard(df, geo)
    folium_map(df[df["fips"].isin({f["id"] for f in geo["features"]})], geo)
    (RESULTS / "policy_brief.md").write_text(policy_brief(top, len(df)))
    print(f"{len(df)} counties scored, {len(geo['features'])} mapped")
    print(top[["label", "risk_index", "affordability_ratio", "poverty_rate"]].head(10))


if __name__ == "__main__":
    main()
