#!/usr/bin/env python3
"""Batch-run clean_parcels.py on every *_candidates.json file in data/."""
import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run clean_parcels.py on all *_candidates.json files in data/."
    )
    parser.add_argument(
        "--data-dir",
        default="data",
        help="Directory containing *_candidates.json files (default: data)",
    )
    parser.add_argument(
        "--exclude",
        nargs="*",
        default=[],
        help="Substrings to skip in filenames (e.g. --exclude bailey shelby)",
    )
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    cleaner = Path(__file__).resolve().parent / "clean_parcels.py"
    if not cleaner.exists():
        sys.exit(f"Error: {cleaner} not found.")

    files = sorted(data_dir.glob("*_candidates.json"))
    if args.exclude:
        excludes = [e.lower() for e in args.exclude]
        files = [f for f in files if not any(e in f.name.lower() for e in excludes)]

    if not files:
        print(f"No matching *_candidates.json files found in {data_dir}/")
        return

    combined = {
        "files_processed": 0,
        "total_records": 0,
        "total_missing_phone": 0,
        "total_improvement_value": 0.0,
        "flagged_owner_improvement_value": 0.0,
        "tier_counts": Counter(),
        "owner_flag_counts": Counter(),
        "validation_issues": Counter(),
    }

    for src in files:
        dst = src.with_name(src.name.replace("_candidates.json", "_cleaned.json"))
        print(f"Cleaning {src.name} -> {dst.name} ...")
        res = subprocess.run(
            [sys.executable, str(cleaner), str(src), str(dst)],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            print(f"  FAILED ({src.name}): {res.stderr.strip() or res.stdout.strip()}")
            continue

        try:
            summary = json.loads(res.stdout)
        except json.JSONDecodeError:
            print(f"  WARNING: could not parse JSON summary for {src.name}")
            print(res.stdout.strip())
            continue

        combined["files_processed"] += 1
        combined["total_records"] += summary.get("record_count", 0)
        combined["total_missing_phone"] += summary.get("missing_phone_count", 0)
        combined["total_improvement_value"] += summary.get("total_improvement_value", 0.0)
        combined["flagged_owner_improvement_value"] += summary.get(
            "flagged_owner_improvement_value", 0.0
        )
        combined["tier_counts"].update(summary.get("tier_counts", {}))
        combined["owner_flag_counts"].update(summary.get("owner_flag_counts", {}))
        combined["validation_issues"].update(summary.get("validation_issues", {}))

        print(
            f"  OK: {summary.get('record_count', 0):,} records | "
            f"${summary.get('total_improvement_value', 0.0):,.0f} improvval | "
            f"flags={summary.get('owner_flag_counts', {})}"
        )

    output = {
        "files_processed": combined["files_processed"],
        "total_records": combined["total_records"],
        "total_missing_phone": combined["total_missing_phone"],
        "total_improvement_value": round(combined["total_improvement_value"], 2),
        "flagged_owner_improvement_value": round(
            combined["flagged_owner_improvement_value"], 2
        ),
        "tier_counts": dict(combined["tier_counts"]),
        "owner_flag_counts": dict(combined["owner_flag_counts"]),
        "validation_issues": dict(combined["validation_issues"]),
    }
    print("\n=== Combined Summary ===")
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
