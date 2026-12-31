import argparse
import sqlite3
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "bluestock_mf.db"
SCORECARD_PATH = ROOT / "reports" / "fund_scorecard.csv"
RF_ANNUAL = 0.065
TRADING_DAYS = 252
RF_DAILY = RF_ANNUAL / TRADING_DAYS

RISK_MAP = {
    "low": ["Low"],
    "moderate": ["Moderate", "Moderately High"],
    "high": ["High", "Very High"],
    "moderately high": ["Moderately High"],
    "very high": ["Very High"],
}


def compute_fallback_metrics(conn: sqlite3.Connection) -> pd.DataFrame:
    nav_raw = pd.read_sql_query(
        "SELECT amfi_code, date, nav FROM fact_nav WHERE is_ffilled = 0 ORDER BY amfi_code, date",
        conn,
    )
    nav_raw["date"] = pd.to_datetime(nav_raw["date"])
    nav_wide = nav_raw.pivot(index="date", columns="amfi_code", values="nav").sort_index()
    daily_returns = nav_wide / nav_wide.shift(1) - 1.0

    rows = []
    for code in nav_wide.columns:
        r = daily_returns[code].dropna()
        s = nav_wide[code].dropna()
        std_r = r.std(ddof=1)
        sharpe = ((r.mean() - RF_DAILY) / std_r) * np.sqrt(TRADING_DAYS) if std_r > 0 else np.nan

        end_dt = s.index.max()
        target = end_dt - pd.DateOffset(years=3)
        eligible = s.loc[:target]
        if not eligible.empty:
            start_dt = eligible.index[-1]
            n_years = (end_dt - start_dt).days / 365.25
            cagr_3yr = ((s.loc[end_dt] / s.loc[start_dt]) ** (1.0 / n_years) - 1.0) * 100.0
        else:
            cagr_3yr = np.nan

        running_max = s.cummax()
        max_dd = (s / running_max - 1.0).min() * 100.0

        rows.append({
            "amfi_code": int(code),
            "sharpe_ratio": float(sharpe),
            "cagr_3yr_pct": float(cagr_3yr),
            "max_drawdown_pct": float(max_dd),
        })

    return pd.DataFrame(rows)


def load_fund_universe() -> pd.DataFrame:
    with sqlite3.connect(DB_PATH) as conn:
        perf = pd.read_sql_query(
            """
            SELECT d.amfi_code, d.scheme_name, d.fund_house, d.category,
                   d.sub_category, d.plan, d.expense_ratio_pct,
                   p.risk_grade, p.morningstar_rating, p.aum_crore,
                   p.sharpe_ratio AS reported_sharpe, p.anomaly_flags
            FROM dim_fund d
            JOIN fact_performance p ON d.amfi_code = p.amfi_code
            ORDER BY d.amfi_code
            """,
            conn,
        )
        if SCORECARD_PATH.exists():
            sc_df = pd.read_csv(SCORECARD_PATH)[
                ["amfi_code", "sharpe_ratio", "cagr_3yr_pct", "max_drawdown_pct"]
            ]
        else:
            sc_df = compute_fallback_metrics(conn)

    return perf.merge(sc_df, on="amfi_code", how="inner")


def recommend_funds(risk_appetite: str, top_n: int = 3) -> tuple[pd.DataFrame, list[str], int]:
    key = risk_appetite.strip().lower()
    if key not in RISK_MAP:
        raise ValueError(
            f"Unsupported risk appetite '{risk_appetite}'. "
            "Choose from: Low, Moderate, High (or Moderately High, Very High)."
        )

    matched_grades = RISK_MAP[key]
    universe = load_fund_universe()
    pool = universe[universe["risk_grade"].isin(matched_grades)].copy()
    top = (
        pool.sort_values(["sharpe_ratio", "cagr_3yr_pct"], ascending=[False, False])
        .head(top_n)
        .reset_index(drop=True)
    )
    top.insert(0, "rank", np.arange(1, len(top) + 1))

    cols = [
        "rank",
        "amfi_code",
        "scheme_name",
        "sub_category",
        "plan",
        "risk_grade",
        "sharpe_ratio",
        "reported_sharpe",
        "cagr_3yr_pct",
        "max_drawdown_pct",
        "expense_ratio_pct",
        "morningstar_rating",
        "anomaly_flags",
    ]
    return top[cols], matched_grades, len(pool)


def print_recommendation_table(risk_appetite: str, top_n: int = 3) -> None:
    top, grades, pool_size = recommend_funds(risk_appetite, top_n=top_n)
    display_df = top.copy()
    for col in ["sharpe_ratio", "reported_sharpe", "cagr_3yr_pct", "max_drawdown_pct", "expense_ratio_pct"]:
        display_df[col] = display_df[col].round(2)

    print(
        f"\nTop {len(top)} Funds | Risk Appetite: {risk_appetite.title()} "
        f"(risk_grade: {', '.join(grades)} | pool: {pool_size} funds)"
    )
    print(display_df.to_string(index=False))


def main() -> None:
    parser = argparse.ArgumentParser(description="Recommend top 3 mutual funds by Sharpe ratio.")
    parser.add_argument("--risk", type=str, default=None)
    parser.add_argument("--top", type=int, default=3)
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()

    try:
        if args.all:
            for level in ["Low", "Moderate", "High"]:
                print_recommendation_table(level, top_n=args.top)
            return

        risk_input = args.risk
        if risk_input is None:
            risk_input = input("Enter risk appetite (Low / Moderate / High): ").strip()
        print_recommendation_table(risk_input, top_n=args.top)
    except ValueError as exc:
        print(f"Error: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()