"""
verify_stage1.py
=================
Comprehensive Stage 1 verification script.
Checks record count, columns, nulls, duplicates, value ranges,
file presence, and prints sample rows.

Run:
    python verify_stage1.py
"""

import sys
import os
import json
import pathlib

import pandas as pd
import numpy as np

# Force UTF-8 output on Windows
sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = pathlib.Path(__file__).resolve().parent
CSV_PATH  = BASE_DIR / "data" / "simulated" / "manganese_simulated_dataset.csv"
META_PATH = BASE_DIR / "data" / "simulated" / "dataset_metadata.json"

REQUIRED_COLUMNS = [
    "location_id", "geological_zone", "latitude", "longitude",
    "rock_type", "exploration_stage", "depth_to_ore_m",
    "iron_content_pct", "manganese_grade_pct", "magnetic_intensity_nT",
    "prospectivity_score", "estimated_tonnage_Mt", "resource_uncertainty_pct",
    "predicted_production_kt_yr", "expected_demand_kt_yr",
    "supply_risk_flag", "data_source", "generated_at", "simulation_seed",
]

RANGE_RULES = {
    "manganese_grade_pct":        (5.0,  55.0),
    "iron_content_pct":           (2.0,  45.0),
    "prospectivity_score":        (0.0, 100.0),
    "resource_uncertainty_pct":   (0.0, 100.0),
    "estimated_tonnage_Mt":       (0.0, 500.0),
    "predicted_production_kt_yr": (0.0, 5100.0),
    "expected_demand_kt_yr":      (0.0, 3100.0),
    "magnetic_intensity_nT":      (0.0, 710.0),
    "depth_to_ore_m":             (0.0, 260.0),
    "latitude":                   (8.0,  36.0),
    "longitude":                 (68.0,  98.0),
}

PASS = "[PASS]"
FAIL = "[FAIL]"

results = {}

separator = "=" * 68

def section(title):
    print(f"\n{separator}")
    print(f"  {title}")
    print(separator)

# ─────────────────────────────────────────────────────────────────────────────
# CHECK 5 — FILE PRESENCE FIRST
# ─────────────────────────────────────────────────────────────────────────────
section("CHECK 5: FILE AND FOLDER PRESENCE")

files_to_check = {
    "CSV dataset":       CSV_PATH,
    "Metadata JSON":     META_PATH,
    "simulate_dataset":  BASE_DIR / "data_generation" / "simulate_dataset.py",
    "test_stage1_data":  BASE_DIR / "tests" / "test_stage1_data.py",
    "input_schema":      BASE_DIR / "schemas" / "input_schema.json",
    "integration_schema":BASE_DIR / "schemas" / "integration_schema.json",
    "requirements.txt":  BASE_DIR / "requirements.txt",
    "README.md":         BASE_DIR / "README.md",
}

file_check_pass = True
for label, path in files_to_check.items():
    exists = path.exists()
    size   = f"{path.stat().st_size:,} bytes" if exists else "N/A"
    status = PASS if exists else FAIL
    print(f"  {status}  {label:<25}  {str(path.relative_to(BASE_DIR)):<50}  ({size})")
    if not exists:
        file_check_pass = False

results["file_presence"] = file_check_pass

# ─────────────────────────────────────────────────────────────────────────────
# LOAD CSV
# ─────────────────────────────────────────────────────────────────────────────
if not CSV_PATH.exists():
    print("\n  CRITICAL: CSV not found. Cannot continue verification.")
    sys.exit(1)

df = pd.read_csv(CSV_PATH)

# ─────────────────────────────────────────────────────────────────────────────
# CHECK 1 — RECORD COUNT
# ─────────────────────────────────────────────────────────────────────────────
section("CHECK 1: RECORD COUNT")
n_rows = len(df)
n_cols = len(df.columns)
count_ok = (n_rows == 500)
print(f"  Rows    : {n_rows}  {'(expected 500)' if count_ok else '(UNEXPECTED COUNT)'}")
print(f"  Columns : {n_cols}  (expected 19)")
print(f"  Status  : {PASS if count_ok else FAIL}")
results["record_count"] = count_ok

# ─────────────────────────────────────────────────────────────────────────────
# CHECK 2 — REQUIRED COLUMNS
# ─────────────────────────────────────────────────────────────────────────────
section("CHECK 2: REQUIRED COLUMNS (19 expected)")
missing_cols  = [c for c in REQUIRED_COLUMNS if c not in df.columns]
extra_cols    = [c for c in df.columns if c not in REQUIRED_COLUMNS]

for i, col in enumerate(REQUIRED_COLUMNS, 1):
    present = col in df.columns
    dtype   = str(df[col].dtype) if present else "MISSING"
    status  = PASS if present else FAIL
    print(f"  {status}  {i:02d}. {col:<35}  dtype={dtype}")

if extra_cols:
    print(f"\n  Extra columns (not in schema): {extra_cols}")

cols_ok = (len(missing_cols) == 0)
print(f"\n  Missing columns : {missing_cols if missing_cols else 'None'}")
print(f"  Status          : {PASS if cols_ok else FAIL}")
results["required_columns"] = cols_ok

# ─────────────────────────────────────────────────────────────────────────────
# CHECK 3a — MISSING VALUES
# ─────────────────────────────────────────────────────────────────────────────
section("CHECK 3a: MISSING VALUES")
nulls = df.isnull().sum()
total_nulls = int(nulls.sum())
nulls_ok = (total_nulls == 0)
print(f"  Total null cells across all columns: {total_nulls}")
if total_nulls > 0:
    print("  Columns with nulls:")
    print(nulls[nulls > 0].to_string())
else:
    print("  Zero missing values in any column.")
print(f"  Status: {PASS if nulls_ok else FAIL}")
results["no_missing_values"] = nulls_ok

# ─────────────────────────────────────────────────────────────────────────────
# CHECK 3b — DUPLICATE RECORDS
# ─────────────────────────────────────────────────────────────────────────────
section("CHECK 3b: DUPLICATE RECORDS")
dup_full = int(df.duplicated().sum())
dup_id   = int(df["location_id"].duplicated().sum())
dups_ok  = (dup_full == 0 and dup_id == 0)
print(f"  Fully duplicate rows        : {dup_full}")
print(f"  Duplicate location_id values: {dup_id}")
print(f"  Status: {PASS if dups_ok else FAIL}")
results["no_duplicates"] = dups_ok

# ─────────────────────────────────────────────────────────────────────────────
# CHECK 4 — DATA VALIDATION (value ranges + logical rules)
# ─────────────────────────────────────────────────────────────────────────────
section("CHECK 4: DATA VALIDATION — VALUE RANGES")
range_results = {}
for col, (lo, hi) in RANGE_RULES.items():
    if col not in df.columns:
        print(f"  {FAIL}  {col:<35} COLUMN MISSING")
        range_results[col] = False
        continue
    in_range = df[col].between(lo, hi).all()
    vmin, vmax = df[col].min(), df[col].max()
    status = PASS if in_range else FAIL
    print(f"  {status}  {col:<35}  range=[{lo}, {hi}]  actual=[{vmin:.3f}, {vmax:.3f}]")
    range_results[col] = in_range

ranges_ok = all(range_results.values())
results["value_ranges"] = ranges_ok

section("CHECK 4b: LOGICAL CONSISTENCY RULES")

# Rule 1: supply_risk_flag binary
flag_vals = set(df["supply_risk_flag"].unique())
r1 = flag_vals.issubset({0, 1})
print(f"  {PASS if r1 else FAIL}  supply_risk_flag is binary (0/1)   values={sorted(flag_vals)}")

# Rule 2: supply_risk_flag matches demand > production
expected_flag = (df["expected_demand_kt_yr"] > df["predicted_production_kt_yr"]).astype(int)
mismatch = int((df["supply_risk_flag"] != expected_flag).sum())
r2 = (mismatch == 0)
print(f"  {PASS if r2 else FAIL}  supply_risk_flag matches demand>production rule  mismatches={mismatch}")

# Rule 3: data_source == SIMULATED
all_simulated = (df["data_source"] == "SIMULATED").all()
r3 = all_simulated
pct_simulated = (df["data_source"] == "SIMULATED").mean() * 100
print(f"  {PASS if r3 else FAIL}  All records labelled SIMULATED  ({pct_simulated:.1f}%)")

# Rule 4: location_id format
import re
valid_id = df["location_id"].str.match(r"^MN-LOC-\d{4}$").all()
r4 = valid_id
print(f"  {PASS if r4 else FAIL}  location_id follows MN-LOC-XXXX format")

# Rule 5: Mn grade negatively correlated with Fe (Pearson < 0)
corr = df["manganese_grade_pct"].corr(df["iron_content_pct"])
r5 = (corr < 0)
print(f"  {PASS if r5 else FAIL}  Mn grade vs Fe content negative correlation  r={corr:.4f}")

# Rule 6: Bastar Craton median Mn > Vizag Shelf median Mn
bastar_med = df.loc[df["geological_zone"]=="Bastar_Craton", "manganese_grade_pct"].median()
vizag_med  = df.loc[df["geological_zone"]=="Vizag_Shelf",  "manganese_grade_pct"].median()
r6 = (bastar_med > vizag_med)
print(f"  {PASS if r6 else FAIL}  Bastar Mn median ({bastar_med:.2f}%) > Vizag Mn median ({vizag_med:.2f}%)")

# Rule 7: simulation_seed == 42 for all rows
seed_ok = (df["simulation_seed"] == 42).all()
r7 = seed_ok
print(f"  {PASS if r7 else FAIL}  simulation_seed == 42 for all rows")

logical_ok = all([r1, r2, r3, r4, r5, r6, r7])
results["logical_consistency"] = logical_ok

# ─────────────────────────────────────────────────────────────────────────────
# CHECK 6 — SAMPLE ROWS
# ─────────────────────────────────────────────────────────────────────────────
section("CHECK 6a: FIRST 5 ROWS (identifier + geological columns)")
cols_id = ["location_id","geological_zone","latitude","longitude","rock_type","exploration_stage"]
print(df[cols_id].head(5).to_string(index=False))

section("CHECK 6b: FIRST 5 ROWS (numerical features)")
cols_num = ["manganese_grade_pct","iron_content_pct","magnetic_intensity_nT",
            "depth_to_ore_m","prospectivity_score"]
print(df[cols_num].head(5).to_string(index=False))

section("CHECK 6c: FIRST 5 ROWS (resource + production columns)")
cols_res = ["estimated_tonnage_Mt","resource_uncertainty_pct",
            "predicted_production_kt_yr","expected_demand_kt_yr","supply_risk_flag","data_source"]
print(df[cols_res].head(5).to_string(index=False))

# ─────────────────────────────────────────────────────────────────────────────
# DESCRIPTIVE STATISTICS
# ─────────────────────────────────────────────────────────────────────────────
section("CHECK 6d: DESCRIPTIVE STATISTICS (numeric columns)")
numeric_cols = [
    "manganese_grade_pct","iron_content_pct","prospectivity_score",
    "estimated_tonnage_Mt","resource_uncertainty_pct",
    "predicted_production_kt_yr","expected_demand_kt_yr",
    "magnetic_intensity_nT","depth_to_ore_m",
]
print(df[numeric_cols].describe().round(3).to_string())

section("CHECK 6e: CATEGORICAL DISTRIBUTIONS")
for cat_col in ["geological_zone","exploration_stage","rock_type","supply_risk_flag"]:
    print(f"\n  -- {cat_col} --")
    vc = df[cat_col].value_counts()
    for val, cnt in vc.items():
        pct = cnt / len(df) * 100
        print(f"     {str(val):<35}  {cnt:>4} records  ({pct:.1f}%)")

# ─────────────────────────────────────────────────────────────────────────────
# METADATA FILE VALIDATION
# ─────────────────────────────────────────────────────────────────────────────
section("CHECK 5b: METADATA JSON CONTENT")
with open(META_PATH, encoding="utf-8") as f:
    meta = json.load(f)
print(f"  Project        : {meta.get('project','N/A')}")
print(f"  Stage          : {meta.get('stage','N/A')}")
print(f"  Total records  : {meta.get('total_records','N/A')}")
print(f"  Random seed    : {meta.get('random_seed','N/A')}")
print(f"  Timestamp      : {meta.get('generation_timestamp','N/A')}")
print(f"  Quality checks stored in JSON:")
for k, v in meta.get("quality_checks", {}).items():
    print(f"    {v}  {k}")

# ─────────────────────────────────────────────────────────────────────────────
# FINAL SUMMARY
# ─────────────────────────────────────────────────────────────────────────────
section("FINAL VERIFICATION SUMMARY")
all_pass = all(results.values())
for check, passed in results.items():
    print(f"  {PASS if passed else FAIL}  {check}")

print()
print(f"  Overall result: {'ALL CHECKS PASSED' if all_pass else 'SOME CHECKS FAILED'}")
print()

# Known limitations
section("KNOWN LIMITATIONS")
print("""  1. SIMULATED DATA: All 500 records are synthetically generated.
     No real geological field measurements were used. Results are
     not geologically authoritative.

  2. ZONE BOUNDING BOXES: Five zones are approximated by rectangular
     lat/lon bounding boxes. Real Indian manganese belts have complex,
     non-rectangular boundaries.

  3. DISTRIBUTION ASSUMPTIONS: Mn grade follows a mixture model biased
     by zone, but real deposits have highly irregular grade profiles
     (skewed, multimodal). Our truncated-normal approximation is a
     reasonable but simplified proxy.

  4. PROSPECTIVITY FORMULA: The 50/30/20 weighting (Mn grade /
     magnetic intensity / zone richness) is academically motivated but
     not calibrated against real survey outcomes.

  5. MINE-LIFE and RECOVERY RATES are sampled from uniform ranges
     (10-25 years, 65-92%). Real projects require detailed engineering
     studies for these parameters.

  6. SUPPLY RISK FLAG is a simple binary rule (demand > production).
     Real supply risk models incorporate price, logistics, geopolitics,
     and regulatory factors.

  7. COORDINATE PRECISION: Lat/lon are sampled uniformly within zone
     bounding boxes. No terrain, accessibility, or infrastructure data
     is included at this stage.

  8. SEED DEPENDENCY: Changing RANDOM_SEED = 42 will produce a
     different but equally valid dataset. The dataset is reproducible
     but not unique.""")
