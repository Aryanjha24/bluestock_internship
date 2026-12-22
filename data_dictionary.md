# Mutual Fund Analytics — Data Dictionary

**Project:** Bluestock Fintech Data Analytics Internship (`Aryanjha24/bluestock_internship`)  
**Database:** `bluestock_mf.db` (SQLite 3, Star Schema with `PRAGMA foreign_keys = ON`)  
**Updated:** 2026-12-22  

> **Data Caveat (Day 1 & Day 2 Validation):** The 10 provided CSV datasets contain synthetic/placeholder identifiers and anomalies. Cross-checks against `https://api.mfapi.in/mf/{code}` showed 5 of 6 scheme codes map to different AMCs/schemes and `118632` differs by plan type (`Direct` vs `Regular`). Keep live `mfapi.in` extracts isolated in `data/raw/`.

---

## 1. Schema Overview (Source CSV -> Cleaned CSV -> SQLite Table)

| Source Raw CSV | Cleaned CSV (`data/processed/`) | SQLite Table | Role | Grain / Primary Key |
| --- | --- | --- | --- | --- |
| `01_fund_master.csv` | `01_fund_master_clean.csv` | `dim_fund` | Dimension | 1 row per scheme (`amfi_code`) |
| *(Generated)* | *(Generated in `load_sqlite.py`)* | `dim_date` | Dimension | 1 row per calendar day (`date_key`) |
| `02_nav_history.csv` | `02_nav_history_clean.csv` | `fact_nav` | Fact (Core) | 1 row per `(amfi_code, date_key)` (calendar days, ffilled) |
| `08_investor_transactions.csv` | `08_investor_transactions_clean.csv` | `fact_transactions` | Fact (Core) | 1 row per transaction (`transaction_id`) |
| `07_scheme_performance.csv` | `07_scheme_performance_clean.csv` | `fact_performance` | Fact (Core) | 1 row per scheme snapshot (`amfi_code`) |
| `03_aum_by_fund_house.csv` | `03_aum_by_fund_house_clean.csv` | `fact_aum` | Fact (Core) | 1 row per `(date_key, fund_house)` |
| `04_monthly_sip_inflows.csv` | `04_monthly_sip_inflows_clean.csv` | `fact_sip_inflows` | Fact (Support) | 1 row per month (`month`) |
| `05_category_inflows.csv` | `05_category_inflows_clean.csv` | `fact_category_inflows` | Fact (Support) | 1 row per `(month, category)` |
| `06_industry_folio_count.csv` | `06_industry_folio_count_clean.csv` | `fact_industry_folios` | Fact (Support) | 1 row per reported period (`month`) |
| `09_portfolio_holdings.csv` | `09_portfolio_holdings_clean.csv` | `fact_portfolio_holdings` | Fact (Support) | 1 row per `(amfi_code, stock_symbol, date_key)` |
| `10_benchmark_indices.csv` | `10_benchmark_indices_clean.csv` | `fact_benchmarks` | Fact (Support) | 1 row per `(date_key, index_name)` |

---

## 2. Dimension Tables

### `dim_fund` (Source: `01_fund_master_clean.csv`, 40 rows)
| Column | SQLite Type | Constraint | Business Definition |
| --- | --- | --- | --- |
| `amfi_code` | `INTEGER` | `PRIMARY KEY` | Unique 6-digit scheme identifier (`100016`–`149324`). |
| `fund_house` | `TEXT` | `NOT NULL` | Asset Management Company (AMC) name (10 unique values; matches `fact_aum`). |
| `scheme_name` | `TEXT` | `NOT NULL` | Full scheme name including plan and growth option. |
| `category` | `TEXT` | `NOT NULL`, `CHECK` | Broad asset class: `Equity` (34 schemes) or `Debt` (6 schemes). |
| `sub_category` | `TEXT` | `NOT NULL` | Granular category (12 values: ELSS, Flexi Cap, Gilt, Index, Index/ETF, Large & Mid Cap, Large Cap, Liquid, Mid Cap, Short Duration, Small Cap, Value). |
| `plan` | `TEXT` | `NOT NULL`, `CHECK` | Distribution plan: `Regular` (32) or `Direct` (8). |
| `launch_date` | `TEXT` | `NOT NULL` | Scheme inception date in ISO `YYYY-MM-DD` format (not FK-linked to `dim_date` due to pre-2022 dates). |
| `benchmark` | `TEXT` | `NOT NULL` | Stated total-return or debt benchmark index name. |
| `expense_ratio_pct` | `REAL` | `NOT NULL`, `>= 0` | Annual Total Expense Ratio (TER) in percentage points. |
| `exit_load_pct` | `REAL` | `NOT NULL`, `>= 0` | Exit load percentage applied on early redemption. |
| `min_sip_amount` | `INTEGER` | `NOT NULL`, `> 0` | Minimum SIP installment in INR (constant `500` in source). |
| `min_lumpsum_amount` | `INTEGER` | `NOT NULL`, `> 0` | Minimum one-time purchase amount in INR. |
| `fund_manager` | `TEXT` | `NOT NULL` | Primary named fund manager. |
| `risk_category` | `TEXT` | `NOT NULL` | Riskometer band (`Low`, `Moderate`, `Moderately High`, `High`, `Very High`). |
| `sebi_category_code` | `TEXT` | `NOT NULL` | Short dataset category code (9 codes: `DC01`–`DC02`, `EC01`–`EC06`, `EI01`). |

### `dim_date` (Generated in `load_sqlite.py`, full calendar years across fact tables)
| Column | SQLite Type | Constraint | Business Definition |
| --- | --- | --- | --- |
| `date_key` | `INTEGER` | `PRIMARY KEY` | Surrogate date integer formatted as `YYYYMMDD`. |
| `full_date` | `TEXT` | `UNIQUE NOT NULL` | ISO calendar date `YYYY-MM-DD`. |
| `year` | `INTEGER` | `NOT NULL` | Calendar year. |
| `quarter` | `INTEGER` | `NOT NULL`, `1..4` | Calendar quarter (`1` = Jan–Mar … `4` = Oct–Dec). |
| `month` | `INTEGER` | `NOT NULL`, `1..12` | Calendar month number. |
| `month_name` | `TEXT` | `NOT NULL` | Full English month name (`January`–`December`). |
| `year_month` | `TEXT` | `NOT NULL` | Reporting period string `YYYY-MM`. |
| `day` | `INTEGER` | `NOT NULL`, `1..31` | Day of month. |
| `day_of_week` | `INTEGER` | `NOT NULL`, `0..6` | Weekday index (`0` = Monday … `6` = Sunday). |
| `day_name` | `TEXT` | `NOT NULL` | Full weekday name (`Monday`–`Sunday`). |
| `is_weekend` | `INTEGER` | `NOT NULL`, `0/1` | `1` for Saturday/Sunday, `0` for weekdays. |
| `fiscal_year` | `TEXT` | `NOT NULL` | Indian Financial Year (April–March), e.g., `FY2025-26`. |
| `fiscal_quarter` | `TEXT` | `NOT NULL` | Indian FY quarter (`Q1` = Apr–Jun, `Q2` = Jul–Sep, `Q3` = Oct–Dec, `Q4` = Jan–Mar). |

---

## 3. Core Star-Schema Fact Tables

### `fact_nav` (Source: `02_nav_history_clean.csv`, 46,000 raw rows before calendar forward-fill)
| Column | SQLite Type | Constraint | Business Definition |
| --- | --- | --- | --- |
| `amfi_code` | `INTEGER` | `PK`, `FK -> dim_fund` | Scheme identifier. |
| `date_key` | `INTEGER` | `PK`, `FK -> dim_date` | Calendar day key (`YYYYMMDD`). |
| `date` | `TEXT` | `NOT NULL` | ISO date `YYYY-MM-DD`. |
| `nav` | `REAL` | `NOT NULL`, `> 0` | Net Asset Value per unit in INR; weekends/holidays forward-filled from prior valid trading day. |
| `is_ffilled` | `INTEGER` | `NOT NULL`, `0/1` | `0` = original raw CSV observation; `1` = forward-filled weekend/holiday row (filter `= 0` for trading-day averages). |

### `fact_transactions` (Source: `08_investor_transactions_clean.csv`, 32,778 raw rows)
| Column | SQLite Type | Constraint | Business Definition |
| --- | --- | --- | --- |
| `transaction_id` | `INTEGER` | `PK AUTOINCREMENT` | Surrogate transaction ID assigned during SQLite load. |
| `investor_id` | `TEXT` | `NOT NULL` | Anonymized investor code. |
| `transaction_date` | `TEXT` | `NOT NULL` | ISO transaction date `YYYY-MM-DD`. |
| `date_key` | `INTEGER` | `FK -> dim_date` | Date dimension key (`YYYYMMDD`). |
| `amfi_code` | `INTEGER` | `FK -> dim_fund` | Scheme traded. |
| `transaction_type` | `TEXT` | `CHECK` | Standardized type: `SIP`, `Lumpsum`, or `Redemption`. |
| `amount_inr` | `INTEGER` | `NOT NULL`, `> 0` | Gross transaction magnitude in INR (always positive). |
| `signed_amount_inr` | `INTEGER` | `NOT NULL` | Derived cash flow: `+amount_inr` for `SIP`/`Lumpsum`, `-amount_inr` for `Redemption`. |
| `state` | `TEXT` | `NOT NULL` | Investor state name. |
| `city` | `TEXT` | `NOT NULL` | Investor city name. |
| `city_tier` | `TEXT` | `CHECK` | AMFI city classification: `T30` (top 30) or `B30` (beyond top 30). |
| `age_group` | `TEXT` | `NOT NULL` | Investor age bracket. |
| `gender` | `TEXT` | `NOT NULL` | Investor gender label. |
| `annual_income_lakh` | `REAL` | `>= 0` | Self-reported annual income in INR lakhs. |
| `payment_mode` | `TEXT` | `NOT NULL` | Payment channel. |
| `kyc_status` | `TEXT` | `NOT NULL` | Standardized KYC status (`Verified`, `Pending`, etc.). *Synthetic data includes `Pending` KYC rows with active transactions.* |
| `geo_anomaly_flag` | `INTEGER` | `0/1` | `1` when `state = 'Delhi'` is paired with UP/Haryana NCR cities (`Noida`, `Gurugram`, `Faridabad`, `Ghaziabad`, etc.). |

### `fact_performance` (Source: `07_scheme_performance_clean.csv`, 40 rows)
| Column | SQLite Type | Constraint | Business Definition |
| --- | --- | --- | --- |
| `amfi_code` | `INTEGER` | `PK`, `FK -> dim_fund` | Scheme identifier. |
| `scheme_name` | `TEXT` | `NOT NULL` | Scheme name from performance snapshot. |
| `fund_house` | `TEXT` | `NOT NULL` | AMC name. |
| `category` | `TEXT` | `NOT NULL` | Sub-category label (maps to `dim_fund.sub_category`). |
| `plan` | `TEXT` | `CHECK` | `Regular` or `Direct`. |
| `return_1yr_pct` | `REAL` | Nullable | 1-year return (%). |
| `return_3yr_pct` | `REAL` | Nullable | 3-year annualized return (%). |
| `return_5yr_pct` | `REAL` | Nullable | 5-year annualized return (%). |
| `benchmark_3yr_pct` | `REAL` | Nullable | 3-year benchmark return (%). |
| `alpha` | `REAL` | Nullable | Excess 3Y return over benchmark. |
| `beta` | `REAL` | Nullable | Sensitivity to benchmark volatility. |
| `sharpe_ratio` | `REAL` | Nullable | Risk-adjusted return per unit of total volatility. |
| `sortino_ratio` | `REAL` | Nullable | Risk-adjusted return per unit of downside volatility. |
| `std_dev_ann_pct` | `REAL` | Nullable | Annualized standard deviation (%). |
| `max_drawdown_pct` | `REAL` | Nullable | Peak-to-trough percentage drop (negative values). |
| `aum_crore` | `INTEGER` | `>= 0` | Scheme AUM in INR crores. |
| `expense_ratio_pct` | `REAL` | `NOT NULL` | Total Expense Ratio (%). |
| `morningstar_rating` | `INTEGER` | `1..5` | Star rating (`1` lowest to `5` highest). |
| `risk_grade` | `TEXT` | `NOT NULL` | Risk grade (matches `dim_fund.risk_category`). |
| `expense_ratio_valid` | `INTEGER` | `0/1` | `1` if `expense_ratio_pct` is within `[0.1%, 2.5%]`; `0` otherwise. |
| `anomaly_flags` | `TEXT` | `NOT NULL` | Semicolon-delimited QA flags (`ALPHA_MISMATCH`, `DIRECT_LOWER_3YR_THAN_REGULAR`, `BENCHMARK_MISMATCH_VS_PAIR`, `HIGH_SHARPE_OUTLIER`, etc.), or `OK`. |

### `fact_aum` (Source: `03_aum_by_fund_house_clean.csv`, 90 rows)
| Column | SQLite Type | Constraint | Business Definition |
| --- | --- | --- | --- |
| `date_key` | `INTEGER` | `PK`, `FK -> dim_date` | Reporting date key (`YYYYMMDD`). |
| `date` | `TEXT` | `NOT NULL` | ISO reporting date `YYYY-MM-DD`. |
| `fund_house` | `TEXT` | `PK`, `NOT NULL` | AMC name (matches `dim_fund.fund_house`). |
| `aum_lakh_crore` | `REAL` | `> 0` | AMC total AUM in INR lakh crores. |
| `aum_crore` | `INTEGER` | `> 0` | AMC total AUM in INR crores (`aum_lakh_crore * 100,000`). |
| `num_schemes` | `INTEGER` | `> 0` | Active scheme count managed by the AMC on that date. |

---

## 4. Supporting Fact Tables

### `fact_sip_inflows` (Source: `04_monthly_sip_inflows_clean.csv`, 48 rows)
- `month` (`TEXT PK`, `YYYY-MM`), `date_key` (`FK -> dim_date`), `month_date` (`YYYY-MM-01`), `sip_inflow_crore` (`INTEGER`), `active_sip_accounts_crore` (`REAL`), `new_sip_accounts_lakh` (`REAL`), `sip_aum_lakh_crore` (`REAL`), `yoy_growth_pct` (`REAL`, nullable — 2022 months have no prior-year base), `yoy_available` (`0/1`).

### `fact_category_inflows` (Source: `05_category_inflows_clean.csv`, 144 rows)
- `month` (`TEXT PK`), `category` (`TEXT PK` — sub-category label), `month_date` (`YYYY-MM-01`), `date_key` (`FK -> dim_date`), `net_inflow_crore` (`REAL` — monthly net category inflows in INR crores).

### `fact_industry_folios` (Source: `06_industry_folio_count_clean.csv`, 21 rows)
- `month` (`TEXT PK`), `month_date` (`YYYY-MM-01`), `date_key` (`FK -> dim_date`), `total_folios_crore`, `equity_folios_crore`, `debt_folios_crore`, `hybrid_folios_crore`, `others_folios_crore`, `component_sum_crore`, `rounding_diff_crore` (`REAL`). *Note: minor rounding drift vs `total_folios_crore` (flagged at around ±0.01 crore in Day 1 preview).*

### `fact_portfolio_holdings` (Source: `09_portfolio_holdings_clean.csv`, 322 raw rows — 34 Equity schemes only)
- `amfi_code` (`PK`, `FK -> dim_fund`), `stock_symbol` (`PK`), `date_key` (`PK`, `FK -> dim_date`), `stock_name`, `sector`, `weight_pct` (`REAL > 0`), `market_value_cr` (`REAL > 0`), `current_price_inr` (`REAL > 0`), `portfolio_date` (`YYYY-MM-DD`), `weight_over_10pct_flag` (`0/1` for weights above 10%). *Note: 6 Debt schemes are absent as expected; synthetic anomalies include `POWERGRID` price listed at `6011.08`.*

### `fact_benchmarks` (Source: `10_benchmark_indices_clean.csv`, 8,050 raw rows)
- `date_key` (`PK`, `FK -> dim_date`), `index_name` (`PK`), `date` (`YYYY-MM-DD`), `close_value` (`REAL > 0`).