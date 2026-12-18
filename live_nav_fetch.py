import os
import re
import time
import requests
import pandas as pd

OUTPUT_DIR = "data/raw"
os.makedirs(OUTPUT_DIR, exist_ok=True)

SCHEME_CODES = [
    "125497",
    "119551",
    "120503",
    "118632",
    "119092",
    "120841",
]

for code in SCHEME_CODES:
    url = f"https://api.mfapi.in/mf/{code}"
    try:
        response = requests.get(url, timeout=20)
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as exc:
        print(f"[ERROR] {code}: {exc}")
        time.sleep(0.5)
        continue

    meta = payload.get("meta", {})
    data = payload.get("data", [])

    if not data:
        print(f"[WARN] {code}: no NAV records returned")
        time.sleep(0.5)
        continue

    df = pd.DataFrame(data)
    df["scheme_code"] = meta.get("scheme_code", code)
    df["scheme_name"] = meta.get("scheme_name", "")
    df["fund_house"] = meta.get("fund_house", "")
    df["scheme_type"] = meta.get("scheme_type", "")
    df["scheme_category"] = meta.get("scheme_category", "")

    slug = re.sub(r"[^a-z0-9]+", "_", meta.get("scheme_name", "unknown").lower()).strip("_")[:50]
    out_path = os.path.join(OUTPUT_DIR, f"live_nav_{code}_{slug}.csv")
    df.to_csv(out_path, index=False)
    print(f"[OK] {code} | {meta.get('scheme_name')} | {len(df)} rows -> {out_path}")
    time.sleep(0.5)