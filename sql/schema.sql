PRAGMA foreign_keys = ON;

-- ============================================================================
-- DIMENSION TABLES
-- ============================================================================

CREATE TABLE dim_fund (
    amfi_code           INTEGER PRIMARY KEY,
    fund_house          TEXT    NOT NULL,
    scheme_name         TEXT    NOT NULL,
    category            TEXT    NOT NULL CHECK (category IN ('Equity', 'Debt')),
    sub_category        TEXT    NOT NULL,
    plan                TEXT    NOT NULL CHECK (plan IN ('Regular', 'Direct')),
    launch_date         TEXT    NOT NULL,
    benchmark           TEXT    NOT NULL,
    expense_ratio_pct   REAL    NOT NULL CHECK (expense_ratio_pct >= 0.0),
    exit_load_pct       REAL    NOT NULL CHECK (exit_load_pct >= 0.0),
    min_sip_amount      INTEGER NOT NULL CHECK (min_sip_amount > 0),
    min_lumpsum_amount  INTEGER NOT NULL CHECK (min_lumpsum_amount > 0),
    fund_manager        TEXT    NOT NULL,
    risk_category       TEXT    NOT NULL,
    sebi_category_code  TEXT    NOT NULL
);

CREATE TABLE dim_date (
    date_key        INTEGER PRIMARY KEY,              -- YYYYMMDD
    full_date       TEXT    NOT NULL UNIQUE,          -- YYYY-MM-DD
    year            INTEGER NOT NULL,
    quarter         INTEGER NOT NULL CHECK (quarter BETWEEN 1 AND 4),
    month           INTEGER NOT NULL CHECK (month BETWEEN 1 AND 12),
    month_name      TEXT    NOT NULL,
    year_month      TEXT    NOT NULL,                 -- YYYY-MM
    day             INTEGER NOT NULL CHECK (day BETWEEN 1 AND 31),
    day_of_week     INTEGER NOT NULL CHECK (day_of_week BETWEEN 0 AND 6), -- 0=Mon..6=Sun
    day_name        TEXT    NOT NULL,
    is_weekend      INTEGER NOT NULL CHECK (is_weekend IN (0, 1)),
    fiscal_year     TEXT    NOT NULL,                 -- Indian FY (Apr-Mar), e.g. FY2025-26
    fiscal_quarter  TEXT    NOT NULL                  -- Q1=Apr-Jun .. Q4=Jan-Mar
);

-- ============================================================================
-- CORE STAR-SCHEMA FACT TABLES (required)
-- ============================================================================

CREATE TABLE fact_nav (
    amfi_code   INTEGER NOT NULL,
    date_key    INTEGER NOT NULL,
    date        TEXT    NOT NULL,
    nav         REAL    NOT NULL CHECK (nav > 0),
    is_ffilled  INTEGER NOT NULL DEFAULT 0 CHECK (is_ffilled IN (0, 1)),
    PRIMARY KEY (amfi_code, date_key),
    FOREIGN KEY (amfi_code) REFERENCES dim_fund (amfi_code),
    FOREIGN KEY (date_key)  REFERENCES dim_date (date_key)
);

CREATE TABLE fact_transactions (
    transaction_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    investor_id         TEXT    NOT NULL,
    transaction_date    TEXT    NOT NULL,
    date_key            INTEGER NOT NULL,
    amfi_code           INTEGER NOT NULL,
    transaction_type    TEXT    NOT NULL CHECK (transaction_type IN ('SIP', 'Lumpsum', 'Redemption')),
    amount_inr          INTEGER NOT NULL CHECK (amount_inr > 0),
    signed_amount_inr   INTEGER NOT NULL,
    state               TEXT    NOT NULL,
    city                TEXT    NOT NULL,
    city_tier           TEXT    NOT NULL CHECK (city_tier IN ('T30', 'B30')),
    age_group           TEXT    NOT NULL,
    gender              TEXT    NOT NULL,
    annual_income_lakh  REAL    NOT NULL CHECK (annual_income_lakh >= 0),
    payment_mode        TEXT    NOT NULL,
    kyc_status          TEXT    NOT NULL,
    geo_anomaly_flag    INTEGER NOT NULL DEFAULT 0 CHECK (geo_anomaly_flag IN (0, 1)),
    FOREIGN KEY (amfi_code) REFERENCES dim_fund (amfi_code),
    FOREIGN KEY (date_key)  REFERENCES dim_date (date_key)
);

CREATE TABLE fact_performance (
    amfi_code            INTEGER PRIMARY KEY,
    scheme_name          TEXT    NOT NULL,
    fund_house           TEXT    NOT NULL,
    category             TEXT    NOT NULL,            -- sub-category label from source CSV
    plan                 TEXT    NOT NULL CHECK (plan IN ('Regular', 'Direct')),
    return_1yr_pct       REAL,
    return_3yr_pct       REAL,
    return_5yr_pct       REAL,
    benchmark_3yr_pct    REAL,
    alpha                REAL,
    beta                 REAL,
    sharpe_ratio         REAL,
    sortino_ratio        REAL,
    std_dev_ann_pct      REAL,
    max_drawdown_pct     REAL,
    aum_crore            INTEGER CHECK (aum_crore >= 0),
    expense_ratio_pct    REAL    NOT NULL,
    morningstar_rating   INTEGER CHECK (morningstar_rating BETWEEN 1 AND 5),
    risk_grade           TEXT    NOT NULL,
    expense_ratio_valid  INTEGER NOT NULL CHECK (expense_ratio_valid IN (0, 1)),
    anomaly_flags        TEXT    NOT NULL,
    FOREIGN KEY (amfi_code) REFERENCES dim_fund (amfi_code)
);

CREATE TABLE fact_aum (
    date_key        INTEGER NOT NULL,
    date            TEXT    NOT NULL,
    fund_house      TEXT    NOT NULL,
    aum_lakh_crore  REAL    NOT NULL CHECK (aum_lakh_crore > 0),
    aum_crore       INTEGER NOT NULL CHECK (aum_crore > 0),
    num_schemes     INTEGER NOT NULL CHECK (num_schemes > 0),
    PRIMARY KEY (date_key, fund_house),
    FOREIGN KEY (date_key) REFERENCES dim_date (date_key)
);

-- ============================================================================
-- SUPPORTING FACT TABLES (remaining 4 cleaned CSVs)
-- ============================================================================

CREATE TABLE fact_sip_inflows (
    month                      TEXT    PRIMARY KEY,
    date_key                   INTEGER NOT NULL,
    month_date                 TEXT    NOT NULL,
    sip_inflow_crore           INTEGER NOT NULL CHECK (sip_inflow_crore > 0),
    active_sip_accounts_crore  REAL    NOT NULL,
    new_sip_accounts_lakh      REAL    NOT NULL,
    sip_aum_lakh_crore         REAL    NOT NULL,
    yoy_growth_pct             REAL,
    yoy_available              INTEGER NOT NULL CHECK (yoy_available IN (0, 1)),
    FOREIGN KEY (date_key) REFERENCES dim_date (date_key)
);

CREATE TABLE fact_category_inflows (
    month             TEXT    NOT NULL,
    month_date        TEXT    NOT NULL,
    date_key          INTEGER NOT NULL,
    category          TEXT    NOT NULL,
    net_inflow_crore  REAL    NOT NULL,
    PRIMARY KEY (month, category),
    FOREIGN KEY (date_key) REFERENCES dim_date (date_key)
);

CREATE TABLE fact_industry_folios (
    month                TEXT    PRIMARY KEY,
    month_date           TEXT    NOT NULL,
    date_key             INTEGER NOT NULL,
    total_folios_crore   REAL    NOT NULL,
    equity_folios_crore  REAL    NOT NULL,
    debt_folios_crore    REAL    NOT NULL,
    hybrid_folios_crore  REAL    NOT NULL,
    others_folios_crore  REAL    NOT NULL,
    component_sum_crore  REAL    NOT NULL,
    rounding_diff_crore  REAL    NOT NULL,
    FOREIGN KEY (date_key) REFERENCES dim_date (date_key)
);

CREATE TABLE fact_portfolio_holdings (
    amfi_code               INTEGER NOT NULL,
    stock_symbol            TEXT    NOT NULL,
    stock_name              TEXT    NOT NULL,
    sector                  TEXT    NOT NULL,
    weight_pct              REAL    NOT NULL CHECK (weight_pct > 0),
    market_value_cr         REAL    NOT NULL CHECK (market_value_cr > 0),
    current_price_inr       REAL    NOT NULL CHECK (current_price_inr > 0),
    portfolio_date          TEXT    NOT NULL,
    date_key                INTEGER NOT NULL,
    weight_over_10pct_flag  INTEGER NOT NULL DEFAULT 0 CHECK (weight_over_10pct_flag IN (0, 1)),
    PRIMARY KEY (amfi_code, stock_symbol, date_key),
    FOREIGN KEY (amfi_code) REFERENCES dim_fund (amfi_code),
    FOREIGN KEY (date_key)  REFERENCES dim_date (date_key)
);

CREATE TABLE fact_benchmarks (
    date_key     INTEGER NOT NULL,
    date         TEXT    NOT NULL,
    index_name   TEXT    NOT NULL,
    close_value  REAL    NOT NULL CHECK (close_value > 0),
    PRIMARY KEY (date_key, index_name),
    FOREIGN KEY (date_key) REFERENCES dim_date (date_key)
);

-- ============================================================================
-- INDEXES FOR ANALYTICAL QUERIES
-- ============================================================================

CREATE INDEX idx_nav_date            ON fact_nav (date);
CREATE INDEX idx_nav_is_ffilled      ON fact_nav (is_ffilled);
CREATE INDEX idx_tx_state            ON fact_transactions (state);
CREATE INDEX idx_tx_type             ON fact_transactions (transaction_type);
CREATE INDEX idx_tx_amfi_code        ON fact_transactions (amfi_code);
CREATE INDEX idx_tx_kyc_status       ON fact_transactions (kyc_status);
CREATE INDEX idx_perf_aum            ON fact_performance (aum_crore);
CREATE INDEX idx_aum_fund_house      ON fact_aum (fund_house);
CREATE INDEX idx_holdings_sector     ON fact_portfolio_holdings (sector);
CREATE INDEX idx_bench_index_name    ON fact_benchmarks (index_name);