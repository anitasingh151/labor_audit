import argparse
import glob
import os
import sys
from pathlib import Path
import pandas as pd

import config
import config_loader

from labor_audit import run_labor_audit
from utils.utils import print_column_types


INPUT_DIR = "data/input"
OUTPUT_DIR = "data"

def convert_floats_to_int(df: pd.DataFrame) -> pd.DataFrame:
    """
    Convert all float columns to Int64 safely (including newly created columns).
    Keeps NaN values intact.
    """
    float_cols = df.select_dtypes(include=["float"]).columns
    for col in float_cols:
        df[col] = df[col].round(0).astype("Int64", errors="ignore")
    return df

def generate_output_dir(df: pd.DataFrame) -> str:
    """
    Generate an output directory name from the first row's company identity
    alone (no timestamp) so re-running against the same company reuses the
    same folder and overwrites its files, instead of accumulating a new
    timestamped folder on every run.
    Priority:
        1. company_code (if exists)
        2. cost_type (if exists)
    """
    prefix = None
    if "Company Code" in df.columns and pd.notna(df.iloc[1]["Company Code"]):
        prefix = str(df.iloc[1]["Company Code"]).strip()
    elif "Cost Type" in df.columns and pd.notna(df.iloc[1]["Cost Type"]):
        prefix = str(df.iloc[1]["Cost Type"]).strip()

    folder_name = prefix if prefix else "output"

    output_dir = os.path.join(OUTPUT_DIR, folder_name)
    os.makedirs(output_dir, exist_ok=True)
    return output_dir

def resolve_input_path(filename: str, company: str = None) -> str:
    """
    Locate the input Excel file.

    With a company: search only data/input/<company>/ and its subfolders, so
    another company's file with the same name is never picked up.
    Without a company: use data/input/<filename> exactly as typed
    (e.g. "KLE/CostOnAllActiveJobs.xlsx").

    Raises FileNotFoundError if nothing matches, and ValueError if the match
    is ambiguous or belongs to a different company folder.
    """
    direct = os.path.join(INPUT_DIR, filename)
    root = Path(INPUT_DIR)
    company_dirs = sorted(d for d in root.iterdir() if d.is_dir()) if root.is_dir() else []

    if not company:
        if os.path.isfile(direct):
            return direct
        found = sorted(
            str(f.relative_to(root))
            for d in company_dirs
            for f in d.rglob("*")
            if f.is_file() and f.name == filename
        )
        hint = ""
        if found:
            hint = (" Found: " + ", ".join(found) +
                    ". Pass --company <folder>, set COMPANY_CODE, or type the subfolder path.")
        raise FileNotFoundError(f"Input file not found: {direct}.{hint}")

    matching = [d for d in company_dirs if d.name.lower() == company.lower()]
    if not matching:
        available = ", ".join(d.name for d in company_dirs) or "none"
        raise FileNotFoundError(
            f"No folder for company {company!r} in {INPUT_DIR}. Available: {available}"
        )
    company_dir = matching[0]

    # A typed subfolder path is honoured, but only inside this company's folder
    if os.path.dirname(filename) and os.path.isfile(direct):
        if company_dir.resolve() not in Path(direct).resolve().parents:
            raise ValueError(f"{direct} is not inside the company folder {company_dir}")
        return direct

    matches = sorted(
        str(f) for f in company_dir.rglob("*") if f.is_file() and f.name == filename
    )
    if not matches:
        raise FileNotFoundError(f"{filename!r} not found in {company_dir} or its subfolders")
    if len(matches) > 1:
        raise ValueError(
            f"{filename!r} found more than once: {', '.join(matches)}. Type the subfolder path."
        )
    return matches[0]

if __name__ == "__main__":

    p = argparse.ArgumentParser(description="Run Labor or Cost audit on an Excel file.")
    p.add_argument("input", help="Input Excel (.xlsx): filename, or path relative to data/input")
    p.add_argument(
        "--company",
        default=os.getenv("COMPANY_CODE"),
        help="Company folder in data/input to search. Defaults to the COMPANY_CODE environment variable",
    )
    p.add_argument(
        "output",
        nargs="?",
        default=None,
        help="Path to output Excel (.xlsx). Defaults to labor_mismatches.xlsx or cost_mismatches.xlsx",
    )
    p.add_argument(
        "--company-config",
        dest="company_config_path",
        default=None,
        help="JSON file with the selected company's settings (company id/code, project threshold, "
        "cost per hour), written by the Playwright automation",
    )
    p.add_argument("--tc", dest="tc_mode", choices=["included", "excluded"])
    p.add_argument("--unposted", dest="qty_mode", choices=["included", "excluded"])
    p.add_argument("--tc-subtract-col", dest="tc_subtract_col")
    p.add_argument("--unposted-subtract-col", dest="unposted_subtract_col")
    p.add_argument("--allow-missing", action="store_true")
    p.add_argument("--list-columns", action="store_true")
    p.add_argument("--add-columns", type=str, default="")
    p.add_argument("--column-types", action="store_true", help="Show data types of final output columns")

    args = p.parse_args()

    print("Python Labor Audit Started")

    # Per-run company settings. Held on `args` and passed down explicitly (never in
    # module globals) so one company's settings cannot leak into another run.
    args.company_config = None
    if args.company_config_path:
        try:
            args.company_config = config_loader.load_company_config(args.company_config_path)
            if args.company:
                config_loader.verify_codes_match(
                    args.company_config, [args.company], f"--company/COMPANY_CODE '{args.company}'"
                )
        except config_loader.CompanyConfigError as e:
            p.error(str(e))
        company_config = args.company_config
        print(f"Company config loaded: {company_config.summary()}")
        print(f"Project Threshold Loaded: {company_config.project_threshold:g}")
        print("Using the selected company's project threshold for labor calculations...")
        # Search only this company's input folder
        args.company = args.company or company_config.company_code
    else:
        _from_env = os.getenv("PROJECT_THRESHOLD") not in (None, "")
        print(f"Project Threshold Loaded: {config.THRESHOLD:g}")
        if _from_env:
            print("Using dynamic project threshold for labor calculations...")
        else:
            print(f"PROJECT_THRESHOLD not supplied; using default threshold {config.DEFAULT_THRESHOLD}")
            print("[WARN] No --company-config given: running without company-specific settings.")

    try:
        args.input = resolve_input_path(args.input, (args.company or "").strip())
    except (FileNotFoundError, ValueError) as e:
        p.error(str(e))
    print(f"Input file: {args.input}")
    df = pd.read_excel(args.input)
    if args.company_config and "Company Code" in df.columns:
        try:
            config_loader.verify_codes_match(
                args.company_config, df["Company Code"].dropna().unique(), "the input file's Company Code column"
            )
        except config_loader.CompanyConfigError as e:
            p.error(str(e))
    # print("==========================================")
    # print("df",df.dtypes)

    if args.column_types:
        print_column_types(df)
        sys.exit(0)


    # Generate output directory based on first row
    output_dir = generate_output_dir(df)

    # Separate labor and cost outputs into subfolders (e.g. data/KLE/labor, data/KLE/cost)
    report_type = "cost" if "cost" in os.path.basename(args.input).lower() else "labor"
    output_dir = os.path.join(output_dir, report_type)
    os.makedirs(output_dir, exist_ok=True)

    # Start clean: remove previous result files of this report type from this folder only
    for old_file in glob.glob(os.path.join(output_dir, f"{report_type}_mismatches333*.xlsx")):
        try:
            os.remove(old_file)
        except OSError as e:
            print(f"[WARN] Could not remove {old_file}: {e}")


    # Default output filename: labor_mismatches333.xlsx or cost_mismatches333.xlsx
    output_filename = f"{report_type}_mismatches333.xlsx"
    args.output = os.path.join(output_dir, output_filename)

    print(f"🔎 Running Labor Audit for file: {args.input}")
    print(f"📁 Output directory created: {output_dir}")
    print(f"Company Code: {os.path.basename(os.path.dirname(output_dir))} ({report_type})")

    audit_func = run_labor_audit.main
    print("argsargs",args)
    print("=======================")
    audit_func(args)
