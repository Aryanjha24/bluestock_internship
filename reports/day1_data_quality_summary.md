# Day 1 Data Quality Summary

**Date:** 2026-12-18  
**Project:** Bluestock Fintech / Data Analytics Internship (`Aryanjha24/bluestock_internship`)  
**Scope:** 10 provided raw CSV datasets (`data/raw/`) and 6 live NAV CSV extracts fetched from `https://api.mfapi.in/mf/{code}`.

## 1. Fund Master Overview (`01_fund_master`)
- **Rows / Unique Schemes:** 40 rows, 40 unique 6-digit `amfi_code` values (`100016` to `149324`) across 9 three-digit prefixes (`100`: 3, `101`: 3, `102`: 3, `118`: 5, `119`: 9, `120`: 9, `125`: 2, `148`: 3, `149`: 3).
- **Fund Houses (10):** Matches `03_aum_by_fund_house` exactly (mixed `"MF"` / `"Mutual Fund"` naming is consistent across both tables).
- **Categories (2):** `Equity` (34 schemes) and `Debt` (6 schemes).
- **Sub-Categories (12):** `ELSS`, `Flexi Cap`, `Gilt`, `Index`, `Index/ETF`, `Large & Mid Cap`, `Large Cap`, `Liquid`, `Mid Cap`, `Short Duration`, `Small Cap`, `Value`.
- **Plans (2):** `Regular` (32 schemes), `Direct` (8 schemes).
- **Risk Grades (5):** `Low`, `Moderate`, `Moderately High`, `High`, `Very High` (`risk_category` in `01_fund_master` matches `risk_grade` in `07_scheme_performance`).
- **Dataset Category Codes (9):** `DC01`, `DC02`, `EC01`, `EC02`, `EC03`, `EC04`, `EC05`, `EC06`, `EI01`. Three codes map to two sub-categories (`DC02`: Short Duration / Gilt; `EC04`: Flexi Cap / Large & Mid Cap; `EI01`: Index / Index/ETF).

## 2. AMFI Code Validation Results
| Dataset | Unique `amfi_code` | Missing vs Master | Extra vs Master | Notes |
| --- | ---: | ---: | ---: | --- |
| `01_fund_master` | 40 | — | — | Master reference table (`40 × 15`) |
| `02_nav_history` | 40 | 0 | 0 | `46,000` rows; `2022-01-03` to `2026-05-29`; exact `1,150` rows per scheme; `0` duplicate `(amfi_code, date)`, `0` missing NAVs, `0` non-positive NAVs |
| `07_scheme_performance` | 40 | 0 | 0 | Complete coverage (`40 × 19`) |
| `08_investor_transactions` | 40 | 0 | 0 | Complete coverage (`32,778 × 13`) |
| `09_portfolio_holdings` | 34 | 6 | 0 | Missing codes `[100025, 101208, 118636, 119120, 120507, 120844]` are the 6 `Debt` schemes; all 34 `Equity` schemes are covered |

## 3. Live API Fetch (`mfapi.in`) vs `01_fund_master`
Fetched 6 CSV files (**20,619 rows total**). None of the 6 codes match `01_fund_master.scheme_name` verbatim—confirming that the provided CSVs use placeholder/synthetic scheme-code mappings rather than live AMFI assignments:

| Code | Rows Fetched | Live `mfapi.in` Scheme Name | Provided CSV (`01_fund_master`) Scheme Name | Match Status |
| --- | ---: | --- | --- | --- |
| `118632` | 3,435 | Nippon India Large Cap Fund - Direct Plan - Growth Option | Nippon India Large Cap Fund - Regular - Growth | Plan mismatch (Direct vs Regular) |
| `119092` | 3,701 | HDFC Money Market Fund - Direct Plan - Growth Option | Axis Bluechip Fund - Regular - Growth | Scheme/AMC mismatch |
| `119551` | 3,372 | Aditya Birla Sun Life Banking & PSU Debt Fund - Direct Plan - IDCW-Re-investment | SBI Bluechip Fund - Regular Plan - Growth | Scheme/AMC mismatch |
| `120503` | 3,444 | Axis ELSS- Tax Saver Fund - Direct Plan - Growth Option | ICICI Pru Bluechip Fund - Regular - Growth | Scheme/AMC mismatch |
| `120841` | 3,438 | Quant Mid Cap Fund - Direct Plan - Growth Option | Kotak Bluechip Fund - Regular - Growth | Scheme/AMC mismatch |
| `125497` | 3,229 | SBI SMALL CAP FUND - Direct Plan - Growth | HDFC Top 100 Fund - Direct Plan - Growth | Scheme/AMC mismatch |

**Important:** Keep live `mfapi.in` CSVs isolated from the provided historical tables unless joining deliberately by verified scheme name/plan rather than `amfi_code`.

## 4. Additional Data Quality Flags (for Cleaning / Day 2)
- **Date columns stored as text:** `launch_date`, `date`, `month`, `transaction_date`, and `portfolio_date` load as `str` and must be converted to `datetime`.
- **Expected first-year nulls:** All 12 missing values in `04_monthly_sip_inflows.yoy_growth_pct` are `2022-01` through `2022-12` (no prior-year base).
- **Schema naming differences:** `01_fund_master` uses `sub_category` and `risk_category`, while `07_scheme_performance` uses `category` (sub-category values) and `risk_grade`, and `05_category_inflows` uses `category` for sub-category values.
- **Cadence & rounding:** `06_industry_folio_count` uses column name `month` for preview rows on a quarterly cadence (`2022-01`, `2022-04`, `2022-07`, `2022-10`, `2023-01`) with `±0.01` crore rounding drift vs `total_folios_crore`.
- **Synthetic anomalies flagged in preview rows:**
  - `07_scheme_performance`: Direct vs Regular pairs (`119551`/`119552`, `119598`/`119599`) show lower 3Y/5Y returns for Direct than Regular (or differing `benchmark_3yr_pct`) despite lower expense ratios.
  - `08_investor_transactions`: Positive `amount_inr` on `Redemption` rows (negate when calculating net flows), `Pending` KYC rows with active SIP/Lumpsum transactions, and `state = Delhi` paired with `city = Noida`.
  - `09_portfolio_holdings`: Constant `portfolio_date` (`2025-12-31` in head), `weight_pct` entries above 10% (`13.85%`, `11.19%`, `10.25%`), `POWERGRID` price listed as `6011.08`, and inconsistent implied scheme AUMs across preview rows (`795.08` Cr to `7,081.95` Cr vs `14,288` Cr in `07_scheme_performance`).
- **Constant column:** `01_fund_master.min_sip_amount` has a single constant value (`500` in head).

## 5. Readiness Verdict
Referential integrity across the 10 provided CSVs is intact (`40/40` in `02_nav_history`, `07_scheme_performance`, and `08_investor_transactions`; `34/34` Equity schemes in `09_portfolio_holdings`). Datasets are ready for Day 2 cleaning/normalization, keeping the synthetic data caveats and live-API code mismatches documented above.