# Mutual Fund Analytics — Capstone Project I

**Author:** Aryan Jha (`aryanjha4791@gmail.com`)  
**Intern ID:** `BFDA180850`  
**Track:** Bluestock Fintech Data Analytics Internship  
**Repository:** `https://github.com/Aryanjha24/bluestock_internship` (`main`)

## Project Overview

End-to-end mutual fund analytics workflow covering 40 schemes across 10 AMCs (`2022-01-03` to `2026-05-29`), 32,778 investor transactions, industry AUM/SIP/folio trends (`2022–2025`), equity portfolio holdings, and 7 benchmark indices.

## Tech Stack

- **Language & Libraries:** Python 3.12 (`pandas`, `numpy`, `requests`, `sqlalchemy`, `scipy`, `matplotlib`, `seaborn`, `plotly`, `jupyter`)
- **Database:** SQLite 3 (`bluestock_mf.db`, star schema with `PRAGMA foreign_keys = ON`)

## Repository Structure

```text
bluestock_internship/
├── data/
│   ├── raw/                  # 10 provided CSVs + isolated live mfapi.in extracts
│   └── processed/            # 10 cleaned, validated CSVs (*_clean.csv)
├── notebooks/
│   ├── EDA_Analysis.ipynb            # Exploratory analysis & 10 findings
│   ├── Performance_Analytics.ipynb   # Returns, CAGR, Sharpe/Sortino, Alpha/Beta, Scorecard
│   └── Advanced_Analytics.ipynb      # VaR/CVaR, Rolling Sharpe, Cohorts, SIP Continuity, HHI
├── sql/
│   ├── schema.sql            # 11-table star schema DDL (PKs, FKs, CHECKs, indexes)
│   └── queries.sql           # 10 analytical SQL queries
├── reports/
│   ├── eda_charts/           # Exported static PNGs and interactive HTML Plotly charts
│   ├── fund_scorecard.csv    # 40-scheme composite scorecard (0-100)
│   ├── alpha_beta.csv        # OLS Beta, Alpha, R², 3Y tracking errors
│   ├── var_cvar_report.csv   # Historical 95% VaR & CVaR report
│   ├── benchmark_comparison_3yr.png
│   ├── rolling_sharpe_chart.png
│   ├── day1_data_quality_summary.md
│   ├── day2_cleaning_report.txt
│   └── day2_sql_query_results.txt
├── data_ingestion.py         # Raw CSV ingestion check
├── live_nav_fetch.py         # Live mfapi.in fetch (isolated in data/raw/)
├── data_cleaning.py          # Cleaning, validation, calendar ffill, anomaly flags
├── load_sqlite.py            # Builds bluestock_mf.db via SQLAlchemy
├── recommender.py            # CLI fund recommender by risk appetite
├── data_dictionary.md        # Table, column, type, and constraint definitions
├── requirements.txt
└── .gitignore                # Excludes venv/, __pycache__/, *.db, *.sqlite3
```

> **SQLite Database:** `bluestock_mf.db` is excluded from Git via `.gitignore`. Recreate it locally from `data/processed/` and `sql/schema.sql` using `python load_sqlite.py` (or download the pre-built copy from the submission Google Drive folder under `Datasets/`).

## Setup & Reproduction

```powershell
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt

# Optional Day 1 ingestion / live API cross-check
python data_ingestion.py
python live_nav_fetch.py

# Clean raw CSVs and build/load bluestock_mf.db
python data_cleaning.py
python load_sqlite.py

# Run CLI fund recommender
python recommender.py --all
```

Run the notebooks using the `venv` kernel:
1. `notebooks/Performance_Analytics.ipynb`
2. `notebooks/EDA_Analysis.ipynb`
3. `notebooks/Advanced_Analytics.ipynb`

## Key Data & Methodology Notes

- **Calendar continuity:** `02_nav_history` (`46,000` trading-day rows; `1,150` per scheme) is reindexed across calendar days and forward-filled (`64,320` rows; `18,320` marked `is_ffilled = 1`). Return, volatility, Sharpe, Sortino, VaR, CVaR, and OLS calculations filter to `is_ffilled = 0`.
- **Risk-free rate proxy:** `6.5%` p.a. (`rf_daily = 0.065 / 252`).
- **5-Year CAGR:** Raw NAV history spans `4.40` years, so 5Y CAGR is left as `NaN`.
- **Units:** AMC-level AUM separates `aum_lakh_crore` and `aum_crore`; scheme-level AUM uses `aum_crore`.
- **Documented synthetic-data caveats:**
  - `mfapi.in` check: 5 of 6 scheme codes map to different AMCs/schemes (`118632` differs by plan type); live extracts remain isolated in `data/raw/`.
  - `07_scheme_performance`: 10/40 rows flagged (3 Liquid high-Sharpe outliers; 7 Direct/Regular pairs with benchmark mismatches).
  - `08_investor_transactions`: 2,632 `Pending` KYC rows with active transactions and 1,711 `Delhi`/NCR geo-mismatch rows (`geo_anomaly_flag = 1`).
  - `09_portfolio_holdings`: 149/322 Equity holding rows exceed 10% single-stock weight.
  - `04_monthly_sip_inflows`: `Apr 2025` contains a 46.0 lakh new-SIP spike.

## Database Schema (11 Tables)

- **Dimensions:** `dim_fund` (40), `dim_date` (1,826)
- **Core Facts:** `fact_nav` (64,320), `fact_transactions` (32,778), `fact_performance` (40), `fact_aum` (90)
- **Supporting Facts:** `fact_sip_inflows` (48), `fact_category_inflows` (144), `fact_industry_folios` (21), `fact_portfolio_holdings` (322), `fact_benchmarks` (8,050)