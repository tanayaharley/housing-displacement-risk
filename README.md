# Housing Affordability & Displacement Risk Index

Ranks 990 U.S. counties (50,000+ residents) by displacement pressure, combining Zillow home values
with Census ACS 2019-2023 estimates in a SQL pipeline.

- [Top 50 counties](results/top_50_counties.csv)
- [Policy brief: eight under-resourced markets](results/policy_brief.md)
- Interactive maps: `results/choropleth_plotly.html` and `results/map_folium.html` (download and open)

## How the index works

[`sql/risk_index.sql`](sql/risk_index.sql) turns five drivers into percentile ranks and averages them:

| Driver | Definition |
|---|---|
| Affordability ratio | Zillow home value / median household income |
| Price growth | 5-year change in home value, Dec 2018 to Dec 2023 |
| Rent burden | Share of renters paying 30% or more of income |
| Renter share | Renter households / all households |
| Poverty rate | Residents below the poverty line |

Highest-ranked: Clarke County GA, Watauga County NC, Madison County ID, Miami-Dade County FL, Coconino County AZ.

## Limits

- Equal weights are a judgment call, not fitted to observed displacement.
- **College towns rank high** (Clarke, Watauga, Madison, Alachua, Benton). Students count as low-income
  renters, which raises poverty and rent-burden figures. Read those counties with care.
- Connecticut is missing: the 2023 ACS uses planning regions, while Zillow uses the older counties.

## Run it

```bash
pip install -r requirements.txt
python -m pytest
python -m src.report
```

Downloads about 260 MB of public data on first run. No API keys needed.
