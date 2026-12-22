-- ============================================================================
-- Q1 (Required): Top 5 Funds by AUM
-- ============================================================================
SELECT
    d.amfi_code,
    d.scheme_name,
    d.fund_house,
    d.sub_category,
    d.plan,
    p.aum_crore,
    p.return_3yr_pct,
    p.expense_ratio_pct,
    p.morningstar_rating
FROM fact_performance p
JOIN dim_fund d ON p.amfi_code = d.amfi_code
ORDER BY p.aum_crore DESC
LIMIT 5;

-- ============================================================================
-- Q2 (Required): Average NAV per Month (Original Trading Days Only)
-- Excludes weekend/holiday forward-fills (is_ffilled = 0) so averages reflect
-- trading days rather than repeated closing values.
-- ============================================================================
SELECT
    dt.year_month,
    d.amfi_code,
    d.scheme_name,
    ROUND(AVG(n.nav), 4) AS avg_nav,
    ROUND(MIN(n.nav), 4) AS min_nav,
    ROUND(MAX(n.nav), 4) AS max_nav,
    COUNT(*)             AS trading_days
FROM fact_nav n
JOIN dim_date dt ON n.date_key = dt.date_key
JOIN dim_fund d  ON n.amfi_code = d.amfi_code
WHERE n.is_ffilled = 0
GROUP BY dt.year_month, d.amfi_code, d.scheme_name
ORDER BY dt.year_month, d.amfi_code;

-- ============================================================================
-- Q3 (Required): Monthly SIP YoY Growth (Reported vs Window-Computed Check)
-- ============================================================================
WITH sip_calc AS (
    SELECT
        month,
        sip_inflow_crore,
        active_sip_accounts_crore,
        new_sip_accounts_lakh,
        sip_aum_lakh_crore,
        yoy_growth_pct AS reported_yoy_pct,
        LAG(sip_inflow_crore, 12) OVER (ORDER BY month) AS prev_year_inflow_cr
    FROM fact_sip_inflows
)
SELECT
    month,
    sip_inflow_crore,
    prev_year_inflow_cr,
    reported_yoy_pct,
    ROUND(100.0 * (sip_inflow_crore - prev_year_inflow_cr) / NULLIF(prev_year_inflow_cr, 0), 2) AS computed_yoy_pct,
    ROUND(
        reported_yoy_pct - ROUND(100.0 * (sip_inflow_crore - prev_year_inflow_cr) / NULLIF(prev_year_inflow_cr, 0), 2),
        2
    ) AS diff_pct_pts,
    active_sip_accounts_crore,
    sip_aum_lakh_crore
FROM sip_calc
ORDER BY month;

-- ============================================================================
-- Q4 (Required): Transactions & Net Flows by State
-- Uses signed_amount_inr so Redemptions reduce net inflow.
-- ============================================================================
SELECT
    state,
    COUNT(*) AS txn_count,
    SUM(CASE WHEN transaction_type = 'SIP' THEN amount_inr ELSE 0 END)        AS sip_inr,
    SUM(CASE WHEN transaction_type = 'Lumpsum' THEN amount_inr ELSE 0 END)    AS lumpsum_inr,
    SUM(CASE WHEN transaction_type = 'Redemption' THEN amount_inr ELSE 0 END) AS redemption_inr,
    SUM(signed_amount_inr)                                                     AS net_flow_inr,
    ROUND(AVG(amount_inr), 0)                                                  AS avg_ticket_inr,
    SUM(geo_anomaly_flag)                                                      AS geo_anomaly_rows
FROM fact_transactions
GROUP BY state
ORDER BY net_flow_inr DESC;

-- ============================================================================
-- Q5 (Required): Funds with Expense Ratio < 1.0%
-- ============================================================================
SELECT
    d.amfi_code,
    d.scheme_name,
    d.fund_house,
    d.category,
    d.sub_category,
    d.plan,
    d.expense_ratio_pct,
    p.return_3yr_pct,
    p.sharpe_ratio,
    p.aum_crore
FROM dim_fund d
JOIN fact_performance p ON d.amfi_code = p.amfi_code
WHERE d.expense_ratio_pct < 1.0
ORDER BY d.expense_ratio_pct ASC, p.aum_crore DESC;

-- ============================================================================
-- Q6 (Custom): Direct vs Regular Plan Comparison (TER Saving & Anomaly Check)
-- Flags synthetic pairs where Direct Plan 3Y return is below Regular Plan.
-- ============================================================================
WITH scheme_base AS (
    SELECT
        d.amfi_code,
        d.fund_house,
        d.sub_category,
        d.plan,
        TRIM(
            REPLACE(
                REPLACE(
                    REPLACE(
                        REPLACE(d.scheme_name, ' - Regular Plan - Growth', ''),
                        ' - Direct Plan - Growth', ''
                    ),
                    ' - Regular - Growth', ''
                ),
                ' - Direct - Growth', ''
            )
        ) AS base_name,
        p.expense_ratio_pct,
        p.return_3yr_pct,
        p.return_5yr_pct,
        p.benchmark_3yr_pct
    FROM dim_fund d
    JOIN fact_performance p ON d.amfi_code = p.amfi_code
)
SELECT
    reg.base_name,
    reg.fund_house,
    reg.sub_category,
    reg.expense_ratio_pct AS reg_ter_pct,
    dir.expense_ratio_pct AS dir_ter_pct,
    ROUND(reg.expense_ratio_pct - dir.expense_ratio_pct, 2) AS ter_saving_pct,
    reg.return_3yr_pct AS reg_3yr_pct,
    dir.return_3yr_pct AS dir_3yr_pct,
    ROUND(dir.return_3yr_pct - reg.return_3yr_pct, 2) AS dir_minus_reg_3yr_pct,
    reg.benchmark_3yr_pct AS reg_bench_3yr,
    dir.benchmark_3yr_pct AS dir_bench_3yr,
    CASE
        WHEN dir.return_3yr_pct < reg.return_3yr_pct THEN 'ANOMALY: Direct < Regular 3Y'
        ELSE 'Normal'
    END AS consistency_status
FROM scheme_base reg
JOIN scheme_base dir
  ON reg.base_name = dir.base_name
 AND reg.plan = 'Regular'
 AND dir.plan = 'Direct'
ORDER BY reg.base_name;

-- ============================================================================
-- Q7 (Custom): Fund House AUM Market Share & Growth (Earliest vs Latest Date)
-- ============================================================================
WITH bounds AS (
    SELECT MIN(date) AS start_date, MAX(date) AS end_date FROM fact_aum
),
latest_total AS (
    SELECT SUM(aum_crore) AS total_aum
    FROM fact_aum
    WHERE date = (SELECT end_date FROM bounds)
)
SELECT
    e.fund_house,
    s.date AS start_date,
    s.aum_crore AS start_aum_cr,
    e.date AS end_date,
    e.aum_crore AS end_aum_cr,
    e.aum_crore - s.aum_crore AS abs_growth_cr,
    ROUND(100.0 * (e.aum_crore - s.aum_crore) / NULLIF(s.aum_crore, 0), 2) AS growth_pct,
    ROUND(100.0 * e.aum_crore / NULLIF(t.total_aum, 0), 2) AS latest_market_share_pct,
    e.num_schemes AS latest_num_schemes
FROM fact_aum e
JOIN bounds b ON e.date = b.end_date
JOIN fact_aum s ON e.fund_house = s.fund_house AND s.date = b.start_date
CROSS JOIN latest_total t
ORDER BY e.aum_crore DESC;

-- ============================================================================
-- Q8 (Custom): Investor Behavior by City Tier (T30 vs B30) & Payment Mode
-- ============================================================================
SELECT
    city_tier,
    payment_mode,
    COUNT(*) AS txn_count,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_of_txns,
    SUM(amount_inr) AS gross_amount_inr,
    SUM(signed_amount_inr) AS net_flow_inr,
    ROUND(AVG(amount_inr), 0) AS avg_ticket_inr,
    ROUND(AVG(annual_income_lakh), 2) AS avg_income_lakh
FROM fact_transactions
GROUP BY city_tier, payment_mode
ORDER BY city_tier, gross_amount_inr DESC;

-- ============================================================================
-- Q9 (Custom): Portfolio Sector Exposure & Single-Stock >10% Concentration Flags
-- Covers the 34 Equity schemes in fact_portfolio_holdings.
-- ============================================================================
SELECT
    h.sector,
    COUNT(DISTINCT h.amfi_code) AS schemes_holding,
    COUNT(*)                    AS holding_positions,
    ROUND(SUM(h.market_value_cr), 2) AS total_market_value_cr,
    ROUND(AVG(h.weight_pct), 2)      AS avg_weight_pct,
    ROUND(MAX(h.weight_pct), 2)      AS max_single_weight_pct,
    SUM(h.weight_over_10pct_flag)    AS positions_above_10pct
FROM fact_portfolio_holdings h
GROUP BY h.sector
ORDER BY total_market_value_cr DESC;

-- ============================================================================
-- Q10 (Custom): Sub-Category Risk-Adjusted Performance Summary
-- ============================================================================
SELECT
    d.category,
    d.sub_category,
    COUNT(*) AS num_schemes,
    SUM(p.aum_crore) AS total_aum_cr,
    ROUND(AVG(p.return_1yr_pct), 2)   AS avg_1yr_pct,
    ROUND(AVG(p.return_3yr_pct), 2)   AS avg_3yr_pct,
    ROUND(AVG(p.return_5yr_pct), 2)   AS avg_5yr_pct,
    ROUND(AVG(p.alpha), 2)            AS avg_alpha,
    ROUND(AVG(p.sharpe_ratio), 2)     AS avg_sharpe,
    ROUND(AVG(p.sortino_ratio), 2)    AS avg_sortino,
    ROUND(AVG(p.std_dev_ann_pct), 2)  AS avg_std_dev_pct,
    ROUND(AVG(p.max_drawdown_pct), 2) AS avg_max_drawdown_pct
FROM dim_fund d
JOIN fact_performance p ON d.amfi_code = p.amfi_code
GROUP BY d.category, d.sub_category
ORDER BY avg_3yr_pct DESC;