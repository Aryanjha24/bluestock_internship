import glob
import os
import re
import pandas as pd

pd.set_option("display.max_columns", None)
pd.set_option("display.width", 160)
pd.set_option("display.max_colwidth", 60)

RAW_DIR = "data/raw"
os.makedirs("reports", exist_ok=True)

all_csvs = sorted(glob.glob(os.path.join(RAW_DIR, "*.csv")))
provided_csvs = []
live_csvs = []

for path in all_csvs:
    base = os.path.basename(path)
    if base.startswith("live_nav_"):
        live_csvs.append(path)
    else:
        provided_csvs.append(path)

def get_label(path):
    base = os.path.basename(path)
    match = re.search(r"-(\d{2}_.+)\.csv$", base)
    return match.group(1) if match else os.path.splitext(base)[0]

provided_csvs.sort(key=get_label)

datasets = {}
print(f"Loaded {len(provided_csvs)} provided CSV dataset(s) from {RAW_DIR}\n")

for path in provided_csvs:
    label = get_label(path)
    df = pd.read_csv(path, low_memory=False)
    datasets[label] = df

    print("=" * 80)
    print(f"DATASET: {label} | FILE: {os.path.basename(path)} | SHAPE: {df.shape}")
    print("\nDTYPES:")
    print(df.dtypes)
    print("\nHEAD:")
    print(df.head())

    nulls = df.isna().sum()
    nulls = nulls[nulls > 0]
    print("\nMISSING VALUES:")
    print(nulls if not nulls.empty else "None")
    print(f"DUPLICATE ROWS: {int(df.duplicated().sum())}\n")

fm = datasets["01_fund_master"]
nh = datasets["02_nav_history"]
aum = datasets["03_aum_by_fund_house"]
sip = datasets["04_monthly_sip_inflows"]
perf = datasets["07_scheme_performance"]
tx = datasets["08_investor_transactions"]
ph = datasets["09_portfolio_holdings"]

lines = []

lines.append("=" * 80)
lines.append("STEP 6: FUND MASTER EXPLORATION")

for col in ["fund_house", "category", "sub_category", "plan", "risk_category", "sebi_category_code"]:
    vals = sorted(fm[col].dropna().astype(str).unique())
    lines.append(f"\nUnique {col} ({len(vals)}):")
    for v in vals:
        lines.append(f"- {v}")

perf_risk = sorted(perf["risk_grade"].dropna().astype(str).unique())
lines.append(f"\nUnique risk_grade in 07_scheme_performance ({len(perf_risk)}):")
for v in perf_risk:
    lines.append(f"- {v}")

aum_houses = sorted(aum["fund_house"].dropna().astype(str).unique())
lines.append(f"\nUnique fund_house in 03_aum_by_fund_house ({len(aum_houses)}):")
for v in aum_houses:
    lines.append(f"- {v}")

codes = fm["amfi_code"].dropna().astype(int)
code_str = codes.astype(str)
lines.append("\nAMFI CODE STRUCTURE (01_fund_master):")
lines.append(f"- Total rows: {len(fm)} | Unique amfi_code: {codes.nunique()}")
lines.append(f"- Min: {codes.min()} | Max: {codes.max()}")
lines.append(f"- Digit lengths: {code_str.str.len().value_counts().sort_index().to_dict()}")
lines.append(f"- 3-digit prefixes: {code_str.str[:3].value_counts().sort_index().to_dict()}")
lines.append(f"- Plan counts: {fm['plan'].value_counts().to_dict()}")

lines.append("\nAll schemes in 01_fund_master:")
lines.append(
    fm[["amfi_code", "fund_house", "scheme_name", "plan", "category", "sub_category", "risk_category", "sebi_category_code"]]
    .sort_values("amfi_code")
    .to_string(index=False)
)

lines.append("\n" + "=" * 80)
lines.append("STEP 7: AMFI CODE VALIDATION & DATA QUALITY CHECKS")

fm_codes = set(fm["amfi_code"].dropna().astype(int))
nh_codes = set(nh["amfi_code"].dropna().astype(int))
missing_in_nav = sorted(fm_codes - nh_codes)
extra_in_nav = sorted(nh_codes - fm_codes)

lines.append(f"01_fund_master unique amfi_code: {len(fm_codes)}")
lines.append(f"02_nav_history unique amfi_code: {len(nh_codes)}")
lines.append(f"In fund_master but missing from nav_history ({len(missing_in_nav)}): {missing_in_nav}")
lines.append(f"In nav_history but missing from fund_master ({len(extra_in_nav)}): {extra_in_nav}")

row_counts = nh.groupby("amfi_code")["date"].count()
lines.append(f"\n02_nav_history date range: {nh['date'].min()} to {nh['date'].max()}")
lines.append(f"Rows per scheme: min={row_counts.min()}, max={row_counts.max()}, distinct_counts={row_counts.nunique()}")
lines.append(f"Duplicate (amfi_code, date) rows: {int(nh.duplicated(subset=['amfi_code', 'date']).sum())}")
lines.append(f"Non-positive NAV rows: {int((nh['nav'] <= 0).sum())}")
lines.append(f"Missing NAV rows: {int(nh['nav'].isna().sum())}")

null_yoy_months = sip.loc[sip["yoy_growth_pct"].isna(), "month"].tolist()
lines.append(f"\n04_monthly_sip_inflows null yoy_growth_pct ({len(null_yoy_months)}): {null_yoy_months}")

lines.append("\nCross-table AMFI code check vs 01_fund_master:")
for label, df_t in [
    ("07_scheme_performance", perf),
    ("08_investor_transactions", tx),
    ("09_portfolio_holdings", ph),
]:
    t_codes = set(df_t["amfi_code"].dropna().astype(int))
    only_fm = sorted(fm_codes - t_codes)
    only_t = sorted(t_codes - fm_codes)
    lines.append(f"- {label}: unique={len(t_codes)}, missing_from_table={len(only_fm)}, extra_not_in_master={len(only_t)}")
    if only_fm:
        lines.append(f"  Missing: {only_fm}")
    if only_t:
        lines.append(f"  Extra: {only_t}")

if live_csvs:
    lines.append("\nLive NAV CSV cross-check vs 01_fund_master:")
    fm_map = fm.set_index("amfi_code")["scheme_name"].to_dict()
    for path in live_csvs:
        ldf = pd.read_csv(path, nrows=1)
        code = int(ldf.loc[0, "scheme_code"])
        live_name = str(ldf.loc[0, "scheme_name"])
        csv_name = fm_map.get(code, "NOT IN FUND_MASTER")
        lines.append(f"- {code} | live={live_name} | csv={csv_name}")

report_text = "\n".join(lines) + "\n"
print(report_text)

with open("reports/step6_7_output.txt", "w", encoding="utf-8") as f:
    f.write(report_text)