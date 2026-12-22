import os
import sqlite3
import pandas as pd
from sqlalchemy import create_engine, event, text

PROCESSED_DIR = "data/processed"
SCHEMA_PATH = "sql/schema.sql"
QUERIES_PATH = "sql/queries.sql"
DB_PATH = "bluestock_mf.db"
QUERY_REPORT_PATH = "reports/day2_sql_query_results.txt"


def to_date_key(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series, format="mixed").dt.strftime("%Y%m%d").astype(int)


def build_dim_date(date_series_list: list[pd.Series]) -> pd.DataFrame:
    min_year = min(pd.to_datetime(s, format="mixed").dt.year.min() for s in date_series_list)
    max_year = max(pd.to_datetime(s, format="mixed").dt.year.max() for s in date_series_list)
    dates = pd.date_range(f"{min_year}-01-01", f"{max_year}-12-31", freq="D")

    month = dates.month
    year = dates.year
    fy_start = year.where(month >= 4, year - 1)
    fy_end_short = ((fy_start + 1) % 100).astype(str).str.zfill(2)
    fiscal_year = "FY" + fy_start.astype(str) + "-" + fy_end_short

    fq_map = {
        1: "Q4", 2: "Q4", 3: "Q4",
        4: "Q1", 5: "Q1", 6: "Q1",
        7: "Q2", 8: "Q2", 9: "Q2",
        10: "Q3", 11: "Q3", 12: "Q3",
    }

    return pd.DataFrame({
        "date_key": dates.strftime("%Y%m%d").astype(int),
        "full_date": dates.strftime("%Y-%m-%d"),
        "year": year,
        "quarter": dates.quarter,
        "month": month,
        "month_name": dates.strftime("%B"),
        "year_month": dates.strftime("%Y-%m"),
        "day": dates.day,
        "day_of_week": dates.dayofweek,
        "day_name": dates.strftime("%A"),
        "is_weekend": (dates.dayofweek >= 5).astype(int),
        "fiscal_year": fiscal_year,
        "fiscal_quarter": [fq_map[m] for m in month],
    })


def split_sql_statements(sql_text: str) -> list[str]:
    statements: list[str] = []
    buffer: list[str] = []
    for line in sql_text.splitlines():
        buffer.append(line)
        candidate = "\n".join(buffer)
        if sqlite3.complete_statement(candidate):
            cleaned = candidate.strip()
            if cleaned and any(
                not ln.strip().startswith("--") and ln.strip() != ""
                for ln in cleaned.splitlines()
            ):
                statements.append(cleaned)
            buffer = []
    return statements


def main() -> None:
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    engine = create_engine(f"sqlite:///{DB_PATH}", future=True)

    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    # Read cleaned CSVs
    fm = pd.read_csv(os.path.join(PROCESSED_DIR, "01_fund_master_clean.csv"))
    nav = pd.read_csv(os.path.join(PROCESSED_DIR, "02_nav_history_clean.csv"))
    aum = pd.read_csv(os.path.join(PROCESSED_DIR, "03_aum_by_fund_house_clean.csv"))
    sip = pd.read_csv(os.path.join(PROCESSED_DIR, "04_monthly_sip_inflows_clean.csv"))
    cat = pd.read_csv(os.path.join(PROCESSED_DIR, "05_category_inflows_clean.csv"))
    fol = pd.read_csv(os.path.join(PROCESSED_DIR, "06_industry_folio_count_clean.csv"))
    perf = pd.read_csv(os.path.join(PROCESSED_DIR, "07_scheme_performance_clean.csv"))
    tx = pd.read_csv(os.path.join(PROCESSED_DIR, "08_investor_transactions_clean.csv"))
    ph = pd.read_csv(os.path.join(PROCESSED_DIR, "09_portfolio_holdings_clean.csv"))
    bench = pd.read_csv(os.path.join(PROCESSED_DIR, "10_benchmark_indices_clean.csv"))

    # Add integer surrogate date_key for FK joins to dim_date
    nav["date_key"] = to_date_key(nav["date"])
    aum["date_key"] = to_date_key(aum["date"])
    sip["date_key"] = to_date_key(sip["month_date"])
    cat["date_key"] = to_date_key(cat["month_date"])
    fol["date_key"] = to_date_key(fol["month_date"])
    tx["date_key"] = to_date_key(tx["transaction_date"])
    ph["date_key"] = to_date_key(ph["portfolio_date"])
    bench["date_key"] = to_date_key(bench["date"])

    dim_date = build_dim_date([
        nav["date"], aum["date"], sip["month_date"], cat["month_date"],
        fol["month_date"], tx["transaction_date"], ph["portfolio_date"], bench["date"],
    ])

    # Apply star schema DDL first so PK/FK/CHECK constraints and indexes are preserved
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        schema_sql = f.read()

    raw_conn = engine.raw_connection()
    try:
        raw_conn.executescript(schema_sql)
        raw_conn.commit()
    finally:
        raw_conn.close()

    # Load tables in dependency order (dimensions first, then facts)
    load_plan = [
        ("dim_fund", fm),
        ("dim_date", dim_date),
        ("fact_nav", nav[["amfi_code", "date_key", "date", "nav", "is_ffilled"]]),
        ("fact_transactions", tx),
        ("fact_performance", perf),
        ("fact_aum", aum[["date_key", "date", "fund_house", "aum_lakh_crore", "aum_crore", "num_schemes"]]),
        ("fact_sip_inflows", sip),
        ("fact_category_inflows", cat),
        ("fact_industry_folios", fol),
        ("fact_portfolio_holdings", ph),
        ("fact_benchmarks", bench),
    ]

    print(f"Loading tables into {DB_PATH} via SQLAlchemy...")
    for table_name, df in load_plan:
        df.to_sql(table_name, con=engine, if_exists="append", index=False, chunksize=5000)

    # Verify exact row counts and FK integrity
    print("\nROW COUNT VERIFICATION:")
    print(f"{'Table':<26} {'Source CSV Rows':>15} {'SQLite Rows':>12} {'Status':>10}")
    print("-" * 68)
    with engine.connect() as conn:
        for table_name, df in load_plan:
            sql_count = conn.execute(text(f"SELECT COUNT(*) FROM {table_name}")).scalar_one()
            status = "MATCH" if sql_count == len(df) else "MISMATCH"
            print(f"{table_name:<26} {len(df):>15,} {sql_count:>12,} {status:>10}")
            assert sql_count == len(df), f"Row count mismatch on {table_name}: csv={len(df)}, db={sql_count}"

        fk_violations = conn.execute(text("PRAGMA foreign_key_check")).fetchall()
        print(f"\nForeign key violations: {len(fk_violations)}")
        assert len(fk_violations) == 0, f"Foreign key check failed: {fk_violations}"

    db_size_mb = os.path.getsize(DB_PATH) / (1024 * 1024)
    print(f"Database ready: {DB_PATH} ({db_size_mb:.2f} MB)")

    # Execute and verify all analytical SQL queries from sql/queries.sql
    with open(QUERIES_PATH, "r", encoding="utf-8") as f:
        queries = split_sql_statements(f.read())

    report_lines = [f"=== DAY 2 SQL QUERY VERIFICATION ({len(queries)} queries) ===\n"]
    with engine.connect() as conn:
        for idx, query in enumerate(queries, start=1):
            result_df = pd.read_sql_query(text(query), conn)
            report_lines.append("-" * 80)
            report_lines.append(f"QUERY {idx} | ROWS RETURNED: {len(result_df)}")
            report_lines.append(result_df.head(10).to_string(index=False))
            report_lines.append("")
            print(f"[SQL OK] Q{idx}: {len(result_df)} rows returned")

    os.makedirs("reports", exist_ok=True)
    with open(QUERY_REPORT_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(report_lines) + "\n")
    print(f"Query preview report saved to {QUERY_REPORT_PATH}")


if __name__ == "__main__":
    main()