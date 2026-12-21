import argparse
import json
from pathlib import Path
import numpy as np
import re
import pandas as pd
from config import THRESHOLD, TOLERANCE
from labor_audit.labor import labor_specs
from labor_audit.formulas import apply_formulae, compare_columns, convert_floats_to_int
from utils.utils import clean_headers, ensure_columns, ensure_compare_columns, normalize_inclusions


# string_based_json Path
_DUMMY_JSON_PATH = Path(__file__).resolve().parent / "dummylist.json"

# list_based_json Path
# _DUMMY_JSON_PATH = Path(__file__).resolve().parent / "dummylist.json"



def convert_all_floats_with_two_decimal(df: pd.DataFrame) -> pd.DataFrame:
    for col in df.select_dtypes(include=["float"]).columns:
        # 1. Fill NaN with 0
        df[col] = df[col].fillna(0)
        df[col] = df[col].round(2)
    
    return df


# Cost-only checks: the input columns each one needs, and the output columns it adds.
COST_CHECK_REQUIRED = {
    "local_erp_variance": {"projected_cost_erp", "current_estimated_cost", "erp_variance"},
    "local_projected_cost_jsf": {
        "projected_cost_jsf", "current_estimated_cost", "jtd_actual_cost", "committed_cost_excluded",
        "estimated_hours", "jtd_hours", "cost_type", "labor_percent_complete", "tc_hours_excluded",
    },
    "local_percent_of_estimated_cost": {
        "percent_of_estimated_cost", "current_estimated_cost", "jtd_actual_cost",
        "committed_cost_excluded", "tc_cost_excluded",
    },
    "local_project_cost_over_under": {
        "projected_cost_over_(under)", "projected_cost_jsf", "current_estimated_cost",
    },
}
COST_CHECK_REQUIRED["local_tc_cost_excluded"] = {
    "tc_cost_excluded", "tc_hours_excluded", "jtd_hours", "jtd_actual_cost",
    "estimated_hours", "current_estimated_cost",
}
# Over/under is built on local_projected_cost_jsf, so it also needs that check's inputs
COST_CHECK_REQUIRED["local_project_cost_over_under"] |= COST_CHECK_REQUIRED["local_projected_cost_jsf"]
COST_CHECK_COLS = {
    "local_tc_cost_excluded": [
        "local_tc_cost_excluded", "local_tc_cost_excluded__diff", "local_tc_cost_excluded__match",
    ],
    "local_erp_variance": [
        "local_erp_variance", "local_erp_variance__diff", "local_erp_variance__match",
    ],
    "local_projected_cost_jsf": [
        "local_over_threshold", "local_effective_rate",
        "local_projected_cost_jsf", "local_projected_cost_jsf__diff", "local_projected_cost_jsf__match",
    ],
    "local_percent_of_estimated_cost": [
        "local_percent_of_estimated_cost", "local_percent_of_estimated_cost__diff",
        "local_percent_of_estimated_cost__match",
    ],
    "local_project_cost_over_under": [
        "local_project_cost_over_under", "local_project_cost_over_under__diff",
        "local_project_cost_over_under__match",
    ],
}


def _total_row_index(df: pd.DataFrame) -> pd.Index:
    """Index of the last row if it is the totals row (no job number and no cost type)."""
    last = df.tail(1)
    id_cols = [c for c in ["job_number", "cost_type"] if c in df.columns]
    if not id_cols:
        return last.index[:0]
    return last.index[last[id_cols].isna().all(axis=1)]


def _apply_company_config(df: pd.DataFrame, company_config) -> pd.DataFrame:
    """Fill company_id / project_threshold from the selected company's config."""
    if company_config is not None:
        df["company_id"] = company_config.company_id
        df["project_threshold"] = company_config.project_threshold
    return df


def _apply_json_field_mapping(df: pd.DataFrame, path: Path = _DUMMY_JSON_PATH, company_config=None) -> pd.DataFrame:
    """
    Enrich DataFrame fields based on JSON mappings.

    When `company_config` (the selected company's settings) is given, the
    company_id and project_threshold columns are filled from it for every row,
    replacing whatever the static dummylist.json lookup produced.
    """
    try:
        raw = json.loads(path.read_text())
    except FileNotFoundError:
        print(f"[WARN] JSON config missing at {path}; skipping enrichment.")
        return _apply_company_config(df, company_config)
    except json.JSONDecodeError as exc:
        print(f"[WARN] Could not parse JSON config {path}: {exc}")
        return _apply_company_config(df, company_config)

    data = raw.get("data", [])

    # Prepare target columns
    for col in ["company_id", "project_threshold", "jtd_actual_dollars", "jtd_cost"]:
        if col not in df.columns:
            df[col] = 0
        else:
            df[col] = df[col].fillna(0)

    def normalize_to_list(value):
        """Normalize JSON field into a list of uppercase strings."""
        if value is None:
            return []
        if isinstance(value, list):
            return [str(v).strip().upper() for v in value]
        if isinstance(value, str):
            return [v.strip().upper() for v in re.split(r"[,\s]+", value) if v.strip()]
        return [str(value).strip().upper()]

    # Apply row-by-row enrichment
    for i, row in df.iterrows():
        comp = str(row.get("company_code", "")).strip().upper()
        ctype = str(row.get("cost_type", "")).strip().upper()

        matched = False
        for entry in data:
            # Match by company_code
            company_codes = normalize_to_list(entry.get("company_code"))
            if comp and comp in company_codes:
                df.at[i, "company_id"] = entry.get("company_id", 0)
                df.at[i, "project_threshold"] = entry.get("project_threshold", 0)
                matched = True

            # Match by cost_type
            cost_types = normalize_to_list(entry.get("cost_type"))
            if ctype and ctype in cost_types:
                df.at[i, "jtd_actual_dollars"] = entry.get("jtd_actual_dollars", 0)
                df.at[i, "jtd_cost"] = entry.get("jtd_cost", 0)
                matched = True

        # If nothing matched, keep row defaults as 0
        if not matched:
            df.at[i, "company_id"] = df.at[i, "company_id"] or 0
            df.at[i, "project_threshold"] = df.at[i, "project_threshold"] or 0
            df.at[i, "jtd_actual_dollars"] = df.at[i, "jtd_actual_dollars"] or 0
            df.at[i, "jtd_cost"] = df.at[i, "jtd_cost"] or 0

    return _apply_company_config(df, company_config)

def main(args):
    df = pd.read_excel(args.input)
    df.columns = clean_headers(df.columns)
    extra_cols = [c.strip() for c in args.add_columns.split(",") if c.strip()]
    df = ensure_columns(df, strict=not args.allow_missing, extra_columns=extra_cols)
  
  
    df = normalize_inclusions(
        df,
        tc_mode=args.tc_mode,
        qty_mode=args.qty_mode,
        tc_subtract_col=args.tc_subtract_col,
        unposted_subtract_col=args.unposted_subtract_col,
        strict=not args.allow_missing
    )

    # 🔄 Apply JSON-based enrichment for company_code & cost_type matches
    company_config = getattr(args, "company_config", None)
    df = _apply_json_field_mapping(df, company_config=company_config)
 

    possible_pairs = [
        ("local_percent_of_quantity",        "percent_of_quantity"),
        ("local_earned_hours",               "earned_hours"),
        ("local_actual_over_earned",         "actual_/_earned"),
        ("local_earned_hours_over_under",    "earned_hours_over_(under)"),
        ("local_projected_hours_at_complete","projected_at_complete"),
        
        ("local_projected_hours_over_under", "projected_hours_over_(under)"),
        ("local_percent_of_estimate",        "percent_of_estimate"),
        ("local_estimated_production",       "estimated_production"),
        ("local_jtd_production",             "jtd_production"),
        ("local_estimated_hours_remaining",  "estimated_hours_remaining"),
        
        ("local_projected_hours_to_complete","projected_to_complete"),

        # ----------- new Changes [29th May2026]-----------------------
        ("local_projected_h_to_complete","projected_to_complete"),
        ("local_jtd_production_new",             "jtd_production"),
        
        # ------- Rules for the cost audit formulas------------------
        
        ("local_estimated_cost_per_hour", "estimated_cost/hour"),        
        ("local_erp_variance", "erp_variance"),
        ("local_projected_cost_jsf", "projected_cost_jsf"),
        ("local_percent_of_estimated_cost", "percent_of_estimated_cost"),
        ("local_project_cost_over_under", "projected_cost_over_(under)"),
        ("local_tc_cost_excluded", "tc_cost_excluded"),
    ]

    # Per-run project threshold: the selected company's, else the config.py default
    threshold = company_config.project_threshold if company_config is not None else THRESHOLD
    # Default labor rate = the selected company's cost_per_hour (0 when not supplied)
    default_rate = (company_config.cost_per_hour if company_config is not None else None) or 0
    print(f"Threshold used: {threshold:g}, default cost per hour: {default_rate:g}")
    specs = labor_specs(threshold, default_rate)
    # Cost-only checks: skip each one when the input lacks the columns it needs
    active_checks = {name for name, req in COST_CHECK_REQUIRED.items() if req <= set(df.columns)}
    for name, cols in COST_CHECK_COLS.items():
        if name not in active_checks:
            for col in cols:
                specs.pop(col, None)
    if "local_projected_cost_jsf" in active_checks and not default_rate:
        print("[WARN] No cost_per_hour in company config: labor rows without a derivable rate project to 0.")
    df_calc = apply_formulae(df, specs)

    COMPARE_PAIRS = []
    for local_col, remote_col in possible_pairs:
        if local_col in df_calc.columns and remote_col in df_calc.columns:
            COMPARE_PAIRS.append((local_col, remote_col))

    print("[DEBUG] Final COMPARE_PAIRS:", COMPARE_PAIRS)

    

    ensure_compare_columns(df, COMPARE_PAIRS, strict=not args.allow_missing)
    df_cmp  = compare_columns(df_calc, COMPARE_PAIRS, tolerance=TOLERANCE)

    print("\n\n[DEBUG] After Compared columns:", list(df_cmp.columns))

    # The totals row is not a real record: leave it out of the cost-only checks
    # Footer (totals) row: no differences are calculated -> blank __diff, neutral __match
    total_idx = _total_row_index(df)
    for local_col, _ in COMPARE_PAIRS:
        if f"{local_col}__diff" in df_cmp.columns:
            df_cmp[f"{local_col}__diff"] = df_cmp[f"{local_col}__diff"].astype(object)
            df_cmp.loc[total_idx, f"{local_col}__diff"] = None
            df_cmp.loc[total_idx, f"{local_col}__match"] = True

    # Identify mismatch rows across all match columns
    match_cols = [f"{a}__match" for a, _ in COMPARE_PAIRS if f"{a}__match" in df_cmp.columns]

    print("\n[DEBUG] Match columns:", match_cols)

    if not match_cols:
        print("\n[RAISE] No match columns found.")
        print("[DEBUG] COMPARE_PAIRS tested:", COMPARE_PAIRS)
        print("[DEBUG] Available df_cmp columns:", list(df_cmp.columns))
        raise ValueError("No match columns found — check COMPARE_PAIRS and your remote column names.")


    # Consider any NaN in match columns as NOT a match
    row_all_match = df_cmp[match_cols].fillna(False).all(axis=1)
    mismatches = df_cmp.loc[~row_all_match].copy()

    print("\n[SUMMARY]")
    for col in match_cols:
        values = df_cmp[col].drop(index=total_idx)
        vc = values.value_counts(dropna=False)
        print(f"{col}: {vc.to_dict()}")
    print(f"Rows total: {len(df_cmp)}, mismatches: {len(mismatches)}")
    
    mismatches = convert_all_floats_with_two_decimal(mismatches)
    # Blank the cost-check cells on the totals row if it is listed because of other checks
    blank_idx = mismatches.index.intersection(total_idx)
    blank_cols = [c for name in active_checks for c in COST_CHECK_COLS[name] if c in mismatches.columns]
    if len(blank_idx) and blank_cols:
        mismatches[blank_cols] = mismatches[blank_cols].astype(object)
        mismatches.loc[blank_idx, blank_cols] = None
    if mismatches.empty:
        print("✅ Labor audit complete. All rows matched — no files generated.")
        return
    mismatches.to_excel(args.output, index=False)
    print(f"✅ Labor audit complete. {len(mismatches)} mismatches saved to {args.output}")

    # Export each focused sheet safely
    for sheet_name, col_list in FOCUSED_SHEETS.items():
        if sheet_name in COST_CHECK_REQUIRED and sheet_name not in active_checks:
            continue

        available_cols = [c for c in col_list if c in df_cmp.columns]
        if not available_cols:
            print(f"[WARN] Columns for '{sheet_name}' not found — skipped.")
            continue

        focused_df = df_cmp[available_cols].copy()

        # Fill missing columns (so Excel always shows all expected ones)
        for col in col_list:
            if col not in focused_df.columns:
                focused_df[col] = pd.NA

        # Reorder to preserve your defined order
        focused_df = focused_df[col_list]

        if sheet_name in active_checks:
            focused_df = focused_df.drop(index=total_idx)

        # Only write a sheet that has its own mismatch (non-footer row with False/NaN match)
        match_col = f"{sheet_name}__match"
        if match_col in df_cmp.columns:
            if df_cmp[match_col].drop(index=total_idx).fillna(False).all():
                print(f"[INFO] '{sheet_name}': all rows matched — file not generated.")
                continue

        focused_path = args.output.replace(".xlsx", f"_{sheet_name}.xlsx")
        focused_df.to_excel(focused_path, index=False)
        print(f"📊 Focused sheet '{sheet_name}' saved to {focused_path}")

    
# Define sets of focused exports
FOCUSED_SHEETS = {

        "local_percent_of_quantity":[
            "job_num_&_name",
            "job_number",
            "estimated_quantity",
            "jtd_quantity",
            "unposted_quantity_excluded",
            "local_percent_of_quantity",
            "local_percent_of_quantity__match",
            "local_percent_of_quantity__diff"
        ],

        
        "local_earned_hours": [
            "job_num_&_name",
            "job_number",
            "cost_type",
            "estimated_hours",
            "labor_percent_complete",
            "earned_hours",
            "local_earned_hours",
            "local_earned_hours__diff",
            "local_earned_hours__match",
        ],

        "local_actual_over_earned": [
            "job_num_&_name",
            "job_number",
            "cost_type",
            "jtd_hours",
            "jtd_hours_eff",
            "local_earned_hours",
            "actual_/_earned",
            "local_actual_over_earned",
            "local_actual_over_earned__diff",
            "local_actual_over_earned__match",
        ],

        

        "local_projected_hours_at_complete":[
            "job_num_&_name",
            "job_number",
            "cost_type",
            "labor_percent_complete",
            "estimated_hours",
            "jtd_hours",
            "projected_at_complete",
            "local_projected_hours_at_complete",
            "local_projected_hours_at_complete__diff",
            "local_projected_hours_at_complete__match"
        ],
        
        "local_earned_hours_over_under" : [
            "job_num_&_name",
            "job_number",
            "cost_type",
            "labor_percent_complete",
            "jtd_hours",
            "earned_hours",
            "earned_hours_over_(under)",
            "local_earned_hours_over_under",
            "local_earned_hours_over_under__diff",
            "local_earned_hours_over_under__match"
        ],

        "local_projected_hours_over_under" :  [
            "job_num_&_name",
            "job_number",
            "cost_type",
            "earned_hours",
            "jtd_hours",
            "projected_hours_over_(under)",
            "local_projected_hours_over_under",
            "local_projected_hours_over_under__diff",
            "local_projected_hours_over_under__match"
        ],

        "local_percent_of_estimate": [
            "job_num_&_name",
            "job_number",
            "cost_type",
            "estimated_hours",
            "jtd_hours",
            "tc_hours_excluded",
            "percent_of_estimate",
            "local_percent_of_estimate",
            "local_percent_of_estimate__diff",
            "local_percent_of_estimate__match",
        ],

        "local_jtd_production": [
            "job_num_&_name",
            "job_number",
            "cost_type",
            "estimated_quantity",
            "estimated_hours",
            "jtd_quantity",
            "unposted_quantity_excluded",
            "jtd_hours",
            "tc_hours_excluded",
            "jtd_production",
            "local_jtd_production",
            "local_estimated_production__diff",
            "local_estimated_production__match",
        ],

        "local_estimated_hours_remaining": [
            "job_num_&_name",
            "job_number",
            "cost_type",
            "estimated_hours",
            "tc_hours_excluded",
            "jtd_hours",
            "estimated_hours_remaining",
            "local_estimated_hours_remaining",
            "local_estimated_hours_remaining__diff",
            "local_estimated_hours_remaining__match",
        ],

        "local_estimated_production": [
            "job_num_&_name",
            "job_number",
            "cost_type",
            "estimated_hours",
            "estimated_quantity",
            "estimated_production",
            "local_estimated_production",
            "local_estimated_production__diff",
            "local_estimated_production__match"
        ],


        "local_projected_hours_to_complete": [
            "job_num_&_name",
            "job_number",
            "cost_type",
            "tc_hours_excluded",
            "jtd_hours",
            "local_projected_hours_at_complete",
            "projected_to_complete",
            "local_projected_hours_to_complete",
            "local_projected_hours_to_complete__diff",
            "local_projected_hours_to_complete__match"
        ],


        # ------- Rules for the cost audit formulas------------------
        
        "local_estimated_cost_per_hour": [
            "phase_description",
            "chart",
            "cost_type",
            "estimated_hours",
            "current_estimated_cost",
            "estimated_cost/hour",
            "local_estimated_cost_per_hour",
            "local_estimated_cost_per_hour__diff",
            "local_estimated_cost_per_hour__match"
        ],

        "local_variance_cost_per_hour": [
            "phase_description",
            "chart",
            "cost_type",
            "projected_cost_jsf",
            "current_estimated_cost",
            "variance_cost_per_hour"
        ],

        "local_erp_variance": [
            "job_num_&_name",
            "job_number",
            "phase_description",
            "cost_type",
            "projected_cost_erp",
            "current_estimated_cost",
            "erp_variance",
            "local_erp_variance",
            "local_erp_variance__diff",
            "local_erp_variance__match"
        ],

        "local_projected_cost_jsf": [
            "job_num_&_name",
            "job_number",
            "phase_description",
            "cost_type",
            "estimated_hours",
            "jtd_hours",
            "current_estimated_cost",
            "jtd_actual_cost",
            "committed_cost_excluded",
            "local_projected_hours_at_complete",
            "local_over_threshold",
            "local_effective_rate",
            "projected_cost_jsf",
            "local_projected_cost_jsf",
            "local_projected_cost_jsf__diff",
            "local_projected_cost_jsf__match"
        ],

        "local_percent_of_estimated_cost": [
            "job_num_&_name",
            "job_number",
            "phase_description",
            "cost_type",
            "current_estimated_cost",
            "jtd_actual_cost",
            "committed_cost_excluded",
            "tc_cost_excluded",
            "percent_of_estimated_cost",
            "local_percent_of_estimated_cost",
            "local_percent_of_estimated_cost__diff",
            "local_percent_of_estimated_cost__match"
        ],

        "local_project_cost_over_under": [
            "job_num_&_name",
            "job_number",
            "phase_description",
            "cost_type",
            "local_projected_cost_jsf",
            "current_estimated_cost",
            "projected_cost_over_(under)",
            "local_project_cost_over_under",
            "local_project_cost_over_under__diff",
            "local_project_cost_over_under__match"
        ],

        "local_tc_cost_excluded": [
            "job_num_&_name",
            "job_number",
            "phase_description",
            "cost_type",
            "tc_hours_excluded",
            "jtd_hours",
            "jtd_actual_cost",
            "estimated_hours",
            "current_estimated_cost",
            "tc_cost_excluded",
            "local_tc_cost_excluded",
            "local_tc_cost_excluded__diff",
            "local_tc_cost_excluded__match"
        ],

        "local_percent_of_cost":[
            "phase_description",
            "chart",
            "jtd_actual_cost",
            "current_estimated_cost",
            "local_percent_of_cost"
        ],

        "local_actual_cost_per_hour":[
            "phase_description",
            "chart",
            "jtd_hours",
            "jtd_actual_dollars",
            "estimated_hours",
            "local_actual_cost_per_hour"
        ]
    }

    

