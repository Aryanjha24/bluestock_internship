import glob
import os
import re
import numpy as np
import pandas as pd

RAW_DIR = "data/raw"
OUT_DIR = "data/processed"
REPORT_PATH = "reports/day2_cleaning_report.txt"

os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs("reports", exist_ok=True)

log_lines: list[str] = []


def log(msg: str = "") -> None:
    print(msg)
    log_lines.append(msg)


def find_raw_files() -> dict[str, str]:
    mapping: dict[str, str] = {}
    for path in sorted(glob.glob(os.path.join(RAW_DIR, "*.csv"))):
        base = os.path.basename(path)
        if base.startswith("live_nav_"):
            continue
        match = re.search(r"-(\d{2}_.+)\.csv$", base)
        if match:
            mapping[match.group(1)] = path
    expected = {
        "01_fund_master",
        "02_nav_history",
        "03_aum_by_fund_house",
        "04_monthly_sip_inflows",
        "05_category_inflows",
        "06_industry_folio_count",
        "07_scheme_performance",
        "08_investor_transactions",
        "09_portfolio_holdings",
        "10_benchmark_indices",
    }
    missing = sorted(expected - set(mapping))
    if missing:
        raise FileNotFoundError(f"Missing raw CSV(s) in {RAW_DIR}: {missing}")
    return mapping


def strip_strings(df: pd.DataFrame) -> pd.DataFrame:
    for col in df.select_dtypes(include=["object", "string"]).columns:
        df[col] = df[col].astype("string").str.strip()
    return df


def base_scheme_name(name: str) -> str:
    cleaned = str(name).strip()
    for suffix in (
        " - Regular Plan - Growth",
        " - Direct Plan - Growth",
        " - Regular - Growth",
        " - Direct - Growth",
    ):
        cleaned = cleaned.replace(suffix, "")
    return cleaned.strip()


def clean_01_fund_master(path: str) -> pd.DataFrame:
    df = strip_strings(pd.read_csv(path, low_memory=False))
    raw_rows = len(df)
    df["amfi_code"] = pd.to_numeric(df["amfi_code"], errors="coerce").astype(int)
    df["launch_date"] = pd.to_datetime(df["launch_date"], format="mixed", errors="coerce")
    bad_dates = int(df["launch_date"].isna().sum())
    df["launch_date"] = df["launch_date"].dt.strftime("%Y-%m-%d")

    plan_map = {"regular": "Regular", "direct": "Direct"}
    df["plan"] = df["plan"].str.lower().map(plan_map).fillna(df["plan"])

    for col in ["expense_ratio_pct", "exit_load_pct"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    for col in ["min_sip_amount", "min_lumpsum_amount"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").astype(int)

    dups = int(df.duplicated(subset=["amfi_code"]).sum())
    df = df.drop_duplicates(subset=["amfi_code"], keep="first").sort_values("amfi_code").reset_index(drop=True)
    er_bad = int(((df["expense_ratio_pct"] < 0.1) | (df["expense_ratio_pct"] > 2.5)).sum())

    out_path = os.path.join(OUT_DIR, "01_fund_master_clean.csv")
    df.to_csv(out_path, index=False)
    log(f"[01_fund_master] raw={raw_rows} -> clean={len(df)} | dups_dropped={dups} | bad_launch_dates={bad_dates} | ter_outside_0.1_2.5={er_bad}")
    return df


def clean_02_nav_history(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, low_memory=False)
    raw_rows = len(df)

    df["amfi_code"] = pd.to_numeric(df["amfi_code"], errors="coerce")
    df["date"] = pd.to_datetime(df["date"], format="mixed", errors="coerce")
    df["nav"] = pd.to_numeric(df["nav"], errors="coerce")

    bad_keys = int((df["amfi_code"].isna() | df["date"].isna()).sum())
    df = df.dropna(subset=["amfi_code", "date"]).copy()
    df["amfi_code"] = df["amfi_code"].astype(int)

    non_pos = int((df["nav"].notna() & (df["nav"] <= 0)).sum())
    raw_null_nav = int(df["nav"].isna().sum())
    # Treat non-positive NAVs as missing so forward-fill replaces them cleanly when prior valid NAV exists
    df.loc[df["nav"] <= 0, "nav"] = np.nan

    df = df.sort_values(["amfi_code", "date"])
    dup_count = int(df.duplicated(subset=["amfi_code", "date"]).sum())
    df = df.drop_duplicates(subset=["amfi_code", "date"], keep="last")

    # Reindex to continuous calendar days so weekends/holidays are forward-filled
    all_codes = sorted(df["amfi_code"].unique())
    all_dates = pd.date_range(df["date"].min(), df["date"].max(), freq="D")
    full_index = pd.MultiIndex.from_product([all_codes, all_dates], names=["amfi_code", "date"])

    df_full = df.set_index(["amfi_code", "date"]).reindex(full_index).reset_index()
    df_full["is_ffilled"] = df_full["nav"].isna().astype(int)
    df_full["nav"] = df_full.groupby("amfi_code")["nav"].ffill()

    # Safety fallback if a series started with NaN (should be 0 for clean inputs)
    leading_nulls = int(df_full["nav"].isna().sum())
    if leading_nulls > 0:
        df_full = df_full.dropna(subset=["nav"]).copy()

    df_full["nav"] = df_full["nav"].round(4)
    assert (df_full["nav"] > 0).all(), "Validation failed: found NAV <= 0 after cleaning!"
    assert int(df_full["nav"].isna().sum()) == 0, "Validation failed: found null NAV after cleaning!"
    assert int(df_full.duplicated(subset=["amfi_code", "date"]).sum()) == 0, "Duplicate (amfi_code, date) remain!"

    ffilled_rows = int(df_full["is_ffilled"].sum())
    min_dt = df_full["date"].min().strftime("%Y-%m-%d")
    max_dt = df_full["date"].max().strftime("%Y-%m-%d")
    df_full["date"] = df_full["date"].dt.strftime("%Y-%m-%d")

    out_path = os.path.join(OUT_DIR, "02_nav_history_clean.csv")
    df_full.to_csv(out_path, index=False)
    log(
        f"[02_nav_history] raw={raw_rows} -> clean={len(df_full)} (calendar {min_dt}..{max_dt}) | "
        f"bad_keys={bad_keys} | dups_dropped={dup_count} | raw_null_nav={raw_null_nav} | "
        f"non_pos_nav_replaced={non_pos} | ffilled_weekend_holiday_rows={ffilled_rows} | "
        f"leading_nulls_dropped={leading_nulls} | min_nav={df_full['nav'].min():.4f} | max_nav={df_full['nav'].max():.4f}"
    )
    return df_full


def clean_03_aum(path: str) -> pd.DataFrame:
    df = strip_strings(pd.read_csv(path, low_memory=False))
    raw_rows = len(df)
    df["date"] = pd.to_datetime(df["date"], format="mixed", errors="coerce").dt.strftime("%Y-%m-%d")
    df["aum_lakh_crore"] = pd.to_numeric(df["aum_lakh_crore"], errors="coerce")
    df["aum_crore"] = pd.to_numeric(df["aum_crore"], errors="coerce").astype(int)
    df["num_schemes"] = pd.to_numeric(df["num_schemes"], errors="coerce").astype(int)

    dups = int(df.duplicated(subset=["date", "fund_house"]).sum())
    df = df.drop_duplicates(subset=["date", "fund_house"], keep="last")
    df = df.sort_values(["date", "fund_house"]).reset_index(drop=True)
    unit_mismatch = int((abs(df["aum_lakh_crore"] - df["aum_crore"] / 100000.0) > 0.01).sum())
    assert (df["aum_crore"] > 0).all(), "Validation failed: aum_crore <= 0"

    out_path = os.path.join(OUT_DIR, "03_aum_by_fund_house_clean.csv")
    df.to_csv(out_path, index=False)
    log(f"[03_aum_by_fund_house] raw={raw_rows} -> clean={len(df)} | dups_dropped={dups} | unit_mismatch_gt_0.01={unit_mismatch}")
    return df


def clean_04_sip_inflows(path: str) -> pd.DataFrame:
    df = strip_strings(pd.read_csv(path, low_memory=False))
    raw_rows = len(df)
    parsed = pd.to_datetime(df["month"], format="mixed", errors="coerce")
    df["month"] = parsed.dt.strftime("%Y-%m")
    df["month_date"] = parsed.dt.to_period("M").dt.to_timestamp().dt.strftime("%Y-%m-%d")

    df["sip_inflow_crore"] = pd.to_numeric(df["sip_inflow_crore"], errors="coerce").astype(int)
    for col in ["active_sip_accounts_crore", "new_sip_accounts_lakh", "sip_aum_lakh_crore", "yoy_growth_pct"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df["yoy_available"] = df["yoy_growth_pct"].notna().astype(int)
    dups = int(df.duplicated(subset=["month"]).sum())
    df = df.drop_duplicates(subset=["month"], keep="last").sort_values("month").reset_index(drop=True)
    cols = [
        "month", "month_date", "sip_inflow_crore", "active_sip_accounts_crore",
        "new_sip_accounts_lakh", "sip_aum_lakh_crore", "yoy_growth_pct", "yoy_available",
    ]
    df = df[cols]
    out_path = os.path.join(OUT_DIR, "04_monthly_sip_inflows_clean.csv")
    df.to_csv(out_path, index=False)
    log(f"[04_monthly_sip_inflows] raw={raw_rows} -> clean={len(df)} | dups_dropped={dups} | null_yoy_preserved={int((df['yoy_available'] == 0).sum())}")
    return df


def clean_05_category_inflows(path: str) -> pd.DataFrame:
    df = strip_strings(pd.read_csv(path, low_memory=False))
    raw_rows = len(df)
    parsed = pd.to_datetime(df["month"], format="mixed", errors="coerce")
    df["month"] = parsed.dt.strftime("%Y-%m")
    df["month_date"] = parsed.dt.to_period("M").dt.to_timestamp().dt.strftime("%Y-%m-%d")
    df["net_inflow_crore"] = pd.to_numeric(df["net_inflow_crore"], errors="coerce")

    dups = int(df.duplicated(subset=["month", "category"]).sum())
    df = df.drop_duplicates(subset=["month", "category"], keep="last").sort_values(["month", "category"]).reset_index(drop=True)
    df = df[["month", "month_date", "category", "net_inflow_crore"]]

    out_path = os.path.join(OUT_DIR, "05_category_inflows_clean.csv")
    df.to_csv(out_path, index=False)
    log(f"[05_category_inflows] raw={raw_rows} -> clean={len(df)} | dups_dropped={dups} | unique_categories={df['category'].nunique()}")
    return df


def clean_06_industry_folios(path: str) -> pd.DataFrame:
    df = strip_strings(pd.read_csv(path, low_memory=False))
    raw_rows = len(df)
    parsed = pd.to_datetime(df["month"], format="mixed", errors="coerce")
    df["month"] = parsed.dt.strftime("%Y-%m")
    df["month_date"] = parsed.dt.to_period("M").dt.to_timestamp().dt.strftime("%Y-%m-%d")

    num_cols = ["total_folios_crore", "equity_folios_crore", "debt_folios_crore", "hybrid_folios_crore", "others_folios_crore"]
    for col in num_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df["component_sum_crore"] = df[num_cols[1:]].sum(axis=1).round(2)
    df["rounding_diff_crore"] = (df["component_sum_crore"] - df["total_folios_crore"]).round(2)

    dups = int(df.duplicated(subset=["month"]).sum())
    df = df.drop_duplicates(subset=["month"], keep="last").sort_values("month").reset_index(drop=True)
    df = df[["month", "month_date"] + num_cols + ["component_sum_crore", "rounding_diff_crore"]]

    max_drift = float(df["rounding_diff_crore"].abs().max())
    out_path = os.path.join(OUT_DIR, "06_industry_folio_count_clean.csv")
    df.to_csv(out_path, index=False)
    log(f"[06_industry_folio_count] raw={raw_rows} -> clean={len(df)} | dups_dropped={dups} | max_rounding_drift_cr={max_drift:.2f}")
    return df


def clean_07_scheme_performance(path: str) -> pd.DataFrame:
    df = strip_strings(pd.read_csv(path, low_memory=False))
    raw_rows = len(df)
    df["amfi_code"] = pd.to_numeric(df["amfi_code"], errors="coerce").astype(int)

    numeric_cols = [
        "return_1yr_pct", "return_3yr_pct", "return_5yr_pct", "benchmark_3yr_pct",
        "alpha", "beta", "sharpe_ratio", "sortino_ratio", "std_dev_ann_pct",
        "max_drawdown_pct", "aum_crore", "expense_ratio_pct", "morningstar_rating",
    ]
    non_numeric_issues = {}
    for col in numeric_cols:
        orig_nulls = int(df[col].isna().sum())
        df[col] = pd.to_numeric(df[col], errors="coerce")
        coerced_nulls = int(df[col].isna().sum()) - orig_nulls
        if coerced_nulls > 0:
            non_numeric_issues[col] = coerced_nulls

    df["aum_crore"] = df["aum_crore"].round().astype("Int64")
    df["morningstar_rating"] = df["morningstar_rating"].round().astype("Int64")

    df["expense_ratio_valid"] = ((df["expense_ratio_pct"] >= 0.1) & (df["expense_ratio_pct"] <= 2.5)).astype(int)

    # Identify Direct vs Regular pairs for return/benchmark/TER consistency checks
    df["_base_name"] = df["scheme_name"].apply(base_scheme_name)
    reg_lookup = df[df["plan"].str.lower() == "regular"].set_index("_base_name")

    flags_list: list[str] = []
    for _, row in df.iterrows():
        flags: list[str] = []
        if any(pd.isna(row[c]) for c in numeric_cols):
            flags.append("NON_NUMERIC_OR_NULL_METRIC")
        if row["expense_ratio_valid"] == 0:
            flags.append("EXPENSE_RATIO_OUT_OF_RANGE")
        if pd.notna(row["alpha"]) and pd.notna(row["return_3yr_pct"]) and pd.notna(row["benchmark_3yr_pct"]):
            if abs(row["alpha"] - (row["return_3yr_pct"] - row["benchmark_3yr_pct"])) > 0.05:
                flags.append("ALPHA_MISMATCH")
        if pd.notna(row["sharpe_ratio"]) and row["sharpe_ratio"] > 3.0:
            flags.append("HIGH_SHARPE_OUTLIER")
        if pd.notna(row["max_drawdown_pct"]) and (row["max_drawdown_pct"] > 0 or row["max_drawdown_pct"] < -100):
            flags.append("INVALID_MAX_DRAWDOWN")
        if pd.notna(row["morningstar_rating"]) and int(row["morningstar_rating"]) not in {1, 2, 3, 4, 5}:
            flags.append("INVALID_RATING")

        if str(row["plan"]).lower() == "direct" and row["_base_name"] in reg_lookup.index:
            reg = reg_lookup.loc[row["_base_name"]]
            if isinstance(reg, pd.DataFrame):
                reg = reg.iloc[0]
            if pd.notna(row["return_3yr_pct"]) and pd.notna(reg["return_3yr_pct"]) and row["return_3yr_pct"] < reg["return_3yr_pct"]:
                flags.append("DIRECT_LOWER_3YR_THAN_REGULAR")
            if pd.notna(row["return_5yr_pct"]) and pd.notna(reg["return_5yr_pct"]) and row["return_5yr_pct"] < reg["return_5yr_pct"]:
                flags.append("DIRECT_LOWER_5YR_THAN_REGULAR")
            if pd.notna(row["expense_ratio_pct"]) and pd.notna(reg["expense_ratio_pct"]) and row["expense_ratio_pct"] >= reg["expense_ratio_pct"]:
                flags.append("DIRECT_TER_NOT_LOWER_THAN_REGULAR")
            if pd.notna(row["benchmark_3yr_pct"]) and pd.notna(reg["benchmark_3yr_pct"]) and abs(row["benchmark_3yr_pct"] - reg["benchmark_3yr_pct"]) > 0.05:
                flags.append("BENCHMARK_MISMATCH_VS_PAIR")

        flags_list.append(";".join(flags) if flags else "OK")

    df["anomaly_flags"] = flags_list
    df = df.drop(columns=["_base_name"]).sort_values("amfi_code").reset_index(drop=True)

    flagged_rows = int((df["anomaly_flags"] != "OK").sum())
    ter_out = int((df["expense_ratio_valid"] == 0).sum())
    out_path = os.path.join(OUT_DIR, "07_scheme_performance_clean.csv")
    df.to_csv(out_path, index=False)

    log(
        f"[07_scheme_performance] raw={raw_rows} -> clean={len(df)} | non_numeric_coerced={non_numeric_issues or 'None'} | "
        f"ter_min={df['expense_ratio_pct'].min():.2f}% | ter_max={df['expense_ratio_pct'].max():.2f}% | "
        f"ter_outside_0.1_2.5={ter_out} | rows_flagged={flagged_rows}"
    )
    for _, r in df[df["anomaly_flags"] != "OK"].iterrows():
        log(f"   FLAG {r['amfi_code']} ({r['scheme_name']}): {r['anomaly_flags']}")
    return df


def clean_08_investor_transactions(path: str) -> pd.DataFrame:
    df = strip_strings(pd.read_csv(path, low_memory=False))
    raw_rows = len(df)

    df["transaction_date"] = pd.to_datetime(df["transaction_date"], format="mixed", errors="coerce")
    bad_dates = int(df["transaction_date"].isna().sum())
    df = df.dropna(subset=["transaction_date"]).copy()
    df["transaction_date"] = df["transaction_date"].dt.strftime("%Y-%m-%d")

    df["amfi_code"] = pd.to_numeric(df["amfi_code"], errors="coerce").astype(int)

    raw_tx_types = df["transaction_type"].value_counts(dropna=False).to_dict()
    tx_map = {
        "sip": "SIP",
        "systematic investment plan": "SIP",
        "lumpsum": "Lumpsum",
        "lump sum": "Lumpsum",
        "lump-sum": "Lumpsum",
        "redemption": "Redemption",
        "redeem": "Redemption",
        "redemp": "Redemption",
    }
    df["transaction_type"] = df["transaction_type"].str.lower().map(tx_map).fillna(df["transaction_type"])
    valid_tx_types = {"SIP", "Lumpsum", "Redemption"}
    unexpected_tx = sorted(set(df["transaction_type"].dropna().unique()) - valid_tx_types)

    df["amount_inr"] = pd.to_numeric(df["amount_inr"], errors="coerce")
    invalid_amt = int((df["amount_inr"].isna() | (df["amount_inr"] <= 0)).sum())
    df = df[df["amount_inr"].notna() & (df["amount_inr"] > 0)].copy()
    df["amount_inr"] = df["amount_inr"].round().astype("Int64")

    df["signed_amount_inr"] = np.where(
        df["transaction_type"] == "Redemption",
        -df["amount_inr"].astype(int),
        df["amount_inr"].astype(int),
    )

    df["annual_income_lakh"] = pd.to_numeric(df["annual_income_lakh"], errors="coerce").round(2)

    kyc_map = {
        "verified": "Verified",
        "pending": "Pending",
        "rejected": "Rejected",
        "incomplete": "Incomplete",
    }
    df["kyc_status"] = df["kyc_status"].str.lower().map(kyc_map).fillna(df["kyc_status"])
    kyc_counts = df["kyc_status"].value_counts(dropna=False).to_dict()
    valid_kyc = {"Verified", "Pending", "Rejected", "Incomplete"}
    unexpected_kyc = sorted(set(df["kyc_status"].dropna().unique()) - valid_kyc)

    # Flag Delhi paired with UP/Haryana NCR cities
    ncr_outside_delhi = {"Noida", "Greater Noida", "Gurugram", "Gurgaon", "Faridabad", "Ghaziabad"}
    df["geo_anomaly_flag"] = ((df["state"] == "Delhi") & (df["city"].isin(ncr_outside_delhi))).astype(int)

    exact_dups = int(df.duplicated().sum())
    df = df.drop_duplicates().sort_values(["transaction_date", "investor_id", "amfi_code"]).reset_index(drop=True)

    ordered_cols = [
        "investor_id", "transaction_date", "amfi_code", "transaction_type",
        "amount_inr", "signed_amount_inr", "state", "city", "city_tier",
        "age_group", "gender", "annual_income_lakh", "payment_mode",
        "kyc_status", "geo_anomaly_flag",
    ]
    df = df[ordered_cols]

    out_path = os.path.join(OUT_DIR, "08_investor_transactions_clean.csv")
    df.to_csv(out_path, index=False)
    log(
        f"[08_investor_transactions] raw={raw_rows} -> clean={len(df)} | bad_dates={bad_dates} | "
        f"invalid_amt_dropped={invalid_amt} | exact_dups_dropped={exact_dups} | "
        f"raw_tx_types={raw_tx_types} | unexpected_tx={unexpected_tx or 'None'} | "
        f"kyc_counts={kyc_counts} | unexpected_kyc={unexpected_kyc or 'None'} | "
        f"delhi_ncr_geo_flags={int(df['geo_anomaly_flag'].sum())}"
    )
    return df


def clean_09_portfolio_holdings(path: str) -> pd.DataFrame:
    df = strip_strings(pd.read_csv(path, low_memory=False))
    raw_rows = len(df)
    df["amfi_code"] = pd.to_numeric(df["amfi_code"], errors="coerce").astype(int)
    df["portfolio_date"] = pd.to_datetime(df["portfolio_date"], format="mixed", errors="coerce").dt.strftime("%Y-%m-%d")
    for col in ["weight_pct", "market_value_cr", "current_price_inr"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    invalid_rows = int(((df["weight_pct"] <= 0) | (df["market_value_cr"] <= 0) | (df["current_price_inr"] <= 0)).sum())
    df = df[(df["weight_pct"] > 0) & (df["market_value_cr"] > 0) & (df["current_price_inr"] > 0)].copy()

    dups = int(df.duplicated(subset=["amfi_code", "stock_symbol", "portfolio_date"]).sum())
    df = df.drop_duplicates(subset=["amfi_code", "stock_symbol", "portfolio_date"], keep="last")
    df["weight_over_10pct_flag"] = (df["weight_pct"] > 10.0).astype(int)
    df = df.sort_values(["amfi_code", "weight_pct"], ascending=[True, False]).reset_index(drop=True)

    weight_sums = df.groupby("amfi_code")["weight_pct"].sum()
    out_path = os.path.join(OUT_DIR, "09_portfolio_holdings_clean.csv")
    df.to_csv(out_path, index=False)
    log(
        f"[09_portfolio_holdings] raw={raw_rows} -> clean={len(df)} | invalid_dropped={invalid_rows} | "
        f"dups_dropped={dups} | weight_gt_10pct_rows={int(df['weight_over_10pct_flag'].sum())} | "
        f"scheme_weight_sum_range={weight_sums.min():.2f}%..{weight_sums.max():.2f}%"
    )
    return df


def clean_10_benchmark_indices(path: str) -> pd.DataFrame:
    df = strip_strings(pd.read_csv(path, low_memory=False))
    raw_rows = len(df)
    df["date"] = pd.to_datetime(df["date"], format="mixed", errors="coerce").dt.strftime("%Y-%m-%d")
    df["close_value"] = pd.to_numeric(df["close_value"], errors="coerce")
    invalid = int((df["close_value"].isna() | (df["close_value"] <= 0)).sum())
    df = df[df["close_value"].notna() & (df["close_value"] > 0)].copy()

    dups = int(df.duplicated(subset=["date", "index_name"]).sum())
    df = df.drop_duplicates(subset=["date", "index_name"], keep="last").sort_values(["index_name", "date"]).reset_index(drop=True)

    out_path = os.path.join(OUT_DIR, "10_benchmark_indices_clean.csv")
    df.to_csv(out_path, index=False)
    log(
        f"[10_benchmark_indices] raw={raw_rows} -> clean={len(df)} | invalid_dropped={invalid} | "
        f"dups_dropped={dups} | unique_indices={sorted(df['index_name'].unique().tolist())}"
    )
    return df


def main() -> None:
    files = find_raw_files()
    log("=== DAY 2 DATA CLEANING REPORT ===\n")
    clean_01_fund_master(files["01_fund_master"])
    clean_02_nav_history(files["02_nav_history"])
    clean_03_aum(files["03_aum_by_fund_house"])
    clean_04_sip_inflows(files["04_monthly_sip_inflows"])
    clean_05_category_inflows(files["05_category_inflows"])
    clean_06_industry_folios(files["06_industry_folio_count"])
    clean_07_scheme_performance(files["07_scheme_performance"])
    clean_08_investor_transactions(files["08_investor_transactions"])
    clean_09_portfolio_holdings(files["09_portfolio_holdings"])
    clean_10_benchmark_indices(files["10_benchmark_indices"])
    log(f"\nSaved 10 cleaned CSVs to {OUT_DIR}/")

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(log_lines) + "\n")
    log(f"Cleaning report written to {REPORT_PATH}")


if __name__ == "__main__":
    main()