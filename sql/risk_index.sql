-- County displacement-risk index.
-- (1.0 * forces real division: SQLite truncates integer / integer.)
-- Each driver becomes a percentile rank across counties; the index is their mean x 100.
DROP TABLE IF EXISTS county_risk;
CREATE TABLE county_risk AS
WITH params AS (
    -- Compare prices with the final year of the ACS window so both sides line up.
    SELECT '2023-12-31' AS month_now, '2018-12-31' AS month_then
),
prices AS (
    SELECT n.fips, n.county, n.state, n.zhvi AS home_value, t.zhvi AS home_value_5y_ago
    FROM params p
    JOIN zhvi_monthly n ON n.month = p.month_now
    JOIN zhvi_monthly t ON t.month = p.month_then AND t.fips = n.fips
),
metrics AS (
    SELECT
        p.fips, p.county, p.state,
        CAST(a.population AS INTEGER) AS population,
        a.median_income, a.median_rent, p.home_value,
        1.0 * p.home_value / a.median_income AS affordability_ratio,
        1.0 * p.home_value / p.home_value_5y_ago - 1 AS price_growth_5y,
        1.0 * (a.burden_30_35 + a.burden_35_40 + a.burden_40_50 + a.burden_50_plus)
            / NULLIF(a.renters_total - a.renters_not_computed, 0) AS rent_burden_rate,
        1.0 * a.renter_households / a.households AS renter_share,
        1.0 * a.below_poverty / a.poverty_universe AS poverty_rate
    FROM prices p
    JOIN acs_county a USING (fips)
    WHERE a.population >= 50000        -- small counties have wide ACS error margins
      AND a.median_income IS NOT NULL
),
ranked AS (
    SELECT *,
        PERCENT_RANK() OVER (ORDER BY affordability_ratio) AS r_affordability,
        PERCENT_RANK() OVER (ORDER BY price_growth_5y)     AS r_growth,
        PERCENT_RANK() OVER (ORDER BY rent_burden_rate)    AS r_burden,
        PERCENT_RANK() OVER (ORDER BY renter_share)        AS r_renters,
        PERCENT_RANK() OVER (ORDER BY poverty_rate)        AS r_poverty
    FROM metrics
)
SELECT *,
    100.0 * (r_affordability + r_growth + r_burden + r_renters + r_poverty) / 5 AS risk_index,
    RANK() OVER (ORDER BY (r_affordability + r_growth + r_burden + r_renters + r_poverty) DESC)
        AS risk_rank
FROM ranked;
