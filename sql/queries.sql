-- Example analytical queries against data/processed/cambs_insight.sqlite
-- Run with:  py src/run_sql.py   (or any SQLite client, e.g. DB Browser for SQLite)

-- name: lsoas_in_most_deprived_20pct_by_district
-- How many neighbourhoods in each district are in England's most deprived 20%?
SELECT d.lad_name,
       COUNT(*)                                   AS lsoas,
       SUM(f.nat_most_deprived_20pct)             AS most_deprived_20pct,
       ROUND(100.0 * SUM(f.nat_most_deprived_20pct) / COUNT(*), 1) AS pct_of_lsoas
FROM fact_lsoa_profile f
JOIN dim_lsoa l     ON l.lsoa_code = f.lsoa_code
JOIN dim_district d ON d.lad_code = l.lad_code
GROUP BY d.lad_name
ORDER BY most_deprived_20pct DESC;

-- name: top10_vulnerable_rural_lsoas
-- Rural neighbourhoods where older residents are most vulnerable
SELECT l.lsoa_name, l.ruc_name, f.opvi_score, f.pop_65_plus, f.pct_hh_one_person_66_plus, f.pct_no_car
FROM fact_lsoa_profile f
JOIN dim_lsoa l ON l.lsoa_code = f.lsoa_code
WHERE l.urban_rural = 'Rural'
ORDER BY f.opvi_score DESC
LIMIT 10;

-- name: older_population_growth_2015_2025
-- Growth in the 65+ and 85+ population by district (ONS mid-year estimates)
SELECT area_name, age_group,
       MAX(CASE WHEN year = 2015 THEN population END) AS pop_2015,
       MAX(CASE WHEN year = 2025 THEN population END) AS pop_2025,
       ROUND(100.0 * (MAX(CASE WHEN year = 2025 THEN population END) -
                      MAX(CASE WHEN year = 2015 THEN population END)) /
             MAX(CASE WHEN year = 2015 THEN population END), 1) AS growth_pct
FROM fact_population
WHERE age_group IN ('Aged 65+', 'Aged 85+') AND area_code <> 'E92000001'
GROUP BY area_name, age_group
ORDER BY age_group, growth_pct DESC;

-- name: falls_rank_in_peer_group_latest
-- Peer-group league table for falls admissions (lower is better)
WITH latest AS (
    SELECT MAX(period_sort) AS p FROM fact_benchmark WHERE indicator_id = 22401
)
SELECT RANK() OVER (ORDER BY value ASC) AS rank, area_name, ROUND(value, 1) AS rate_per_100k, area_role
FROM fact_benchmark, latest
WHERE indicator_id = 22401 AND period_sort = latest.p AND area_role <> 'England'
ORDER BY rank;

-- name: deprivation_vs_health_by_imd_decile
-- Average health outcomes by national IMD decile (Cambridgeshire LSOAs only)
SELECT imd_decile,
       COUNT(*)                         AS lsoas,
       ROUND(AVG(pct_bad_health), 2)    AS avg_pct_bad_health,
       ROUND(AVG(pct_disabled), 2)      AS avg_pct_disabled,
       ROUND(AVG(opvi_score), 1)        AS avg_opvi_score
FROM fact_lsoa_profile
GROUP BY imd_decile
ORDER BY imd_decile;
