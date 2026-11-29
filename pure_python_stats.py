#!/usr/bin/env python3
"""
Pure Python Descriptive Statistics
Task 3: generalized data summarization system, standard library only.

This script accepts any well formed CSV and produces descriptive statistics
without dataset specific hardcoding. The input file is a command line
argument, column types are detected dynamically, and grouping keys are
detected from the schema (or given explicitly). Nothing about the Facebook
ads, Facebook posts, or Twitter posts datasets is hardcoded.

Usage:
    python pure_python_stats.py <csv_file> [--groups key1,key2] [--label NAME]
                                           [--json-out summary.json]

Conventions shared by all three implementations in this project:
  * Every column is read as text. A value counts as missing when it is
    empty, whitespace only, or one of: N/A, NULL, NA, NONE, -, NAN
    (case insensitive).
  * Numeric parsing strips $, commas and %, and treats (123) as -123.
  * Column types are inferred over the full column, in this order:
    empty, list, integer, float, date, boolean, string.
    A column is integer only when every parsed value is whole.
  * Numeric columns: count, mean, min, max, population standard
    deviation, median. Missing here means total rows minus parseable
    values.
  * Other columns: count, unique values, mode, mode frequency, top 5
    values by frequency. Ties break by value ascending so results are
    deterministic.
  * Grouped analysis skips rows with a missing group key and strips
    key values before grouping.
"""

import argparse
import csv
import json
import math
import os
import re
import sys
import time
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Tuple


MISSING_TOKENS = {"N/A", "NULL", "NA", "NONE", "-", "NAN"}
ENCODINGS = ["utf-8-sig", "utf-8", "latin-1", "cp1252"]

LIST_RE = re.compile(r"^\[.*\]$|^\{.*\}$")
DATE_RES = [
    re.compile(r"^\d{4}-\d{2}-\d{2}([ T].*)?$"),
    re.compile(r"^\d{2}/\d{2}/\d{4}([ T].*)?$"),
    re.compile(r"^\d{2}-\d{2}-\d{4}([ T].*)?$"),
]
BOOL_SET = {"true", "false", "yes", "no"}


def is_missing(value: Optional[str]) -> bool:
    """True when a raw CSV field counts as missing."""
    if value is None:
        return True
    stripped = value.strip()
    return stripped == "" or stripped.upper() in MISSING_TOKENS


def clean_number(value: str) -> Optional[float]:
    """Parse a raw field to float, or return None when not numeric."""
    if is_missing(value):
        return None
    cleaned = value.strip().replace("$", "").replace(",", "").replace("%", "")
    if cleaned.startswith("(") and cleaned.endswith(")") and len(cleaned) > 2:
        cleaned = "-" + cleaned[1:-1]
    try:
        return float(cleaned)
    except ValueError:
        return None


def infer_type(values: List[str]) -> str:
    """Infer a column type from all of its non missing values."""
    non_missing = [v.strip() for v in values if not is_missing(v)]
    if not non_missing:
        return "empty"
    if all(LIST_RE.match(v) for v in non_missing):
        return "list"
    numbers = [clean_number(v) for v in non_missing]
    if all(n is not None for n in numbers):
        if all(n.is_integer() for n in numbers):
            return "integer"
        return "float"
    if all(any(p.match(v) for p in DATE_RES) for v in non_missing):
        return "date"
    if all(v.lower() in BOOL_SET for v in non_missing):
        return "boolean"
    return "string"


def analyze_numeric(values: List[str]) -> Dict[str, Any]:
    """Numeric statistics over raw fields."""
    parsed = [clean_number(v) for v in values]
    valid = [v for v in parsed if v is not None]
    total = len(values)
    n = len(valid)
    stats: Dict[str, Any] = {
        "count": n, "missing": total - n,
        "mean": None, "median": None, "min": None,
        "max": None, "std": None,
    }
    if n == 0:
        return stats
    ordered = sorted(valid)
    mean = sum(ordered) / n
    if n % 2 == 0:
        median = (ordered[n // 2 - 1] + ordered[n // 2]) / 2
    else:
        median = ordered[n // 2]
    variance = sum((x - mean) ** 2 for x in ordered) / n
    stats.update({
        "mean": mean, "median": median,
        "min": ordered[0], "max": ordered[-1],
        "std": math.sqrt(variance),
    })
    return stats


def analyze_categorical(values: List[str]) -> Dict[str, Any]:
    """Frequency statistics over non missing stripped values."""
    valid = [v.strip() for v in values if not is_missing(v)]
    total = len(values)
    n = len(valid)
    stats: Dict[str, Any] = {
        "count": n, "unique": 0, "mode": None, "mode_freq": 0,
        "top_5": [], "missing": total - n,
    }
    if n == 0:
        return stats
    counter = Counter(valid)
    ranked = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))
    stats.update({
        "unique": len(counter),
        "mode": ranked[0][0], "mode_freq": ranked[0][1],
        "top_5": [[v, f] for v, f in ranked[:5]],
    })
    return stats


def detect_group_keys(headers: List[str],
                       column_types: Dict[str, str]) -> List[List[str]]:
    """Pick sensible default grouping keys from the schema."""
    cols = set(headers)
    if "page_id" in cols and "ad_id" in cols:
        return [["page_id"], ["page_id", "ad_id"]]
    if "Facebook_Id" in cols and "post_id" in cols:
        return [["Facebook_Id"], ["Facebook_Id", "post_id"]]
    if "source" in cols and "month_year" in cols:
        return [["source"], ["month_year"]]
    if "source" in cols:
        return [["source"]]
    if "page_id" in cols:
        return [["page_id"]]
    return []


class DataAnalyzer:
    """Dataset agnostic descriptive statistics with the standard library."""

    def __init__(self, filename: str, label: Optional[str] = None):
        self.filename = filename
        self.label = label or os.path.splitext(os.path.basename(filename))[0]
        self.data: List[Dict[str, str]] = []
        self.headers: List[str] = []
        self.column_types: Dict[str, str] = {}
        self.dataset_stats: Dict[str, Dict[str, Any]] = {}
        self.group_stats: List[Dict[str, Any]] = []

    def load_data(self) -> None:
        """Load CSV with a small encoding fallback chain."""
        for encoding in ENCODINGS:
            try:
                with open(self.filename, "r", encoding=encoding,
                          newline="") as handle:
                    reader = csv.DictReader(handle)
                    self.headers = list(reader.fieldnames or [])
                    self.data = [dict(row) for row in reader]
                print(f"Loaded with encoding {encoding}: "
                      f"{len(self.data):,} rows x {len(self.headers)} columns")
                return
            except UnicodeDecodeError:
                continue
        raise ValueError(f"Could not read {self.filename} with any known encoding")

    def column_values(self, header: str,
                      rows: Optional[List[Dict[str, str]]] = None) -> List[str]:
        rows = self.data if rows is None else rows
        return [(row.get(header) or "") for row in rows]

    def analyze_column(self, header: str,
                       values: List[str]) -> Dict[str, Any]:
        col_type = infer_type(values)
        stats: Dict[str, Any] = {
            "name": header, "type": col_type, "total": len(values),
            "missing": sum(1 for v in values if is_missing(v)),
        }
        if col_type in ("integer", "float"):
            stats["analysis"] = analyze_numeric(values)
        else:
            stats["analysis"] = analyze_categorical(values)
        return stats

    def group_row_indices(self, keys: List[str]) -> Tuple[Dict[Tuple, List[int]], int]:
        """Map group key tuples to row indices, skipping missing keys."""
        groups: Dict[Tuple, List[int]] = defaultdict(list)
        skipped = 0
        for idx, row in enumerate(self.data):
            raw = [(row.get(k) or "") for k in keys]
            if any(is_missing(v) for v in raw):
                skipped += 1
                continue
            groups[tuple(v.strip() for v in raw)].append(idx)
        return dict(groups), skipped

    def analyze_grouped(self, group_keys: List[str]) -> Dict[str, Any]:
        """Summarize one grouping: sizes plus the largest groups."""
        groups, skipped = self.group_row_indices(group_keys)
        ranked = sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        numeric_cols = [h for h in self.headers
                        if h not in group_keys
                        and self.column_types.get(h) in ("integer", "float")][:2]
        cat_cols = [h for h in self.headers
                    if h not in group_keys
                    and self.column_types.get(h)
                    not in ("integer", "float", "empty")][:1]
        top_groups = []
        for key, indices in ranked[:10]:
            rows = [self.data[i] for i in indices]
            summary: Dict[str, Any] = {"key": list(key), "size": len(indices),
                                       "columns": {}}
            for header in numeric_cols:
                analysis = analyze_numeric(self.column_values(header, rows))
                if analysis["count"]:
                    summary["columns"][header] = {
                        "mean": analysis["mean"], "count": analysis["count"]}
            for header in cat_cols:
                analysis = analyze_categorical(self.column_values(header, rows))
                if analysis["count"]:
                    summary["columns"][header] = {
                        "unique": analysis["unique"], "mode": analysis["mode"]}
            top_groups.append(summary)
        return {"keys": group_keys, "n_groups": len(groups),
                "skipped": skipped, "top_groups": top_groups}

    def analyze_all(self,
                    group_keys: Optional[List[List[str]]] = None) -> None:
        keys_list = group_keys if group_keys is not None \
            else detect_group_keys(self.headers, self.column_types)

        print("=" * 70)
        print(f"DATASET (pure Python): {self.label}")
        print(f"File: {self.filename}")
        print("=" * 70)
        print(f"\nRows: {len(self.data):,}  Columns: {len(self.headers)}")

        self.dataset_stats = {}
        for header in self.headers:
            values = self.column_values(header)
            stats = self.analyze_column(header, values)
            self.column_types[header] = stats["type"]
            self.dataset_stats[header] = stats
            self._print_column_stats(header, stats)

        self.group_stats = []
        print("\n" + "=" * 70)
        print("GROUPED ANALYSIS")
        print("=" * 70)
        if not keys_list:
            print("No suitable grouping keys found; skipping grouped analysis.")
        for keys in keys_list:
            if not all(k in self.headers for k in keys):
                print(f"\nSkipping group {keys}: keys not in schema")
                continue
            print(f"\nGroup by {', '.join(keys)}")
            summary = self.analyze_grouped(keys)
            self.group_stats.append(summary)
            print(f"  Groups: {summary['n_groups']:,}")
            if summary["skipped"]:
                print(f"  Rows skipped (missing group key): "
                      f"{summary['skipped']:,}")
            for rank, grp in enumerate(summary["top_groups"][:5], 1):
                detail = ", ".join(
                    f"{col}: mean={info['mean']:,.2f}"
                    if "mean" in info
                    else f"{col}: mode={info['mode']!r}"
                    for col, info in grp["columns"].items())
                print(f"  {rank}. {grp['key']}: {grp['size']:,} rows"
                      + (f" | {detail}" if detail else ""))

    def _print_column_stats(self, header: str, stats: Dict[str, Any]) -> None:
        total = stats["total"]
        missing = stats["missing"]
        pct = (missing / total * 100) if total else 0
        print(f"\n{header}:")
        print(f"  Type: {stats['type'].upper()}  "
              f"Missing: {missing:,} ({pct:.1f}%)")
        analysis = stats["analysis"]
        if stats["type"] in ("integer", "float"):
            if analysis["count"]:
                print(f"  Count: {analysis['count']:,}  "
                      f"Mean: {analysis['mean']:,.4f}  "
                      f"Median: {analysis['median']:,.4f}")
                print(f"  Min: {analysis['min']:,.4f}  "
                      f"Max: {analysis['max']:,.4f}  "
                      f"Std (population): {analysis['std']:,.4f}")
            else:
                print("  No valid numeric values")
        else:
            if analysis["count"]:
                print(f"  Unique: {analysis['unique']:,}  "
                      f"Mode: {analysis['mode']!r} ({analysis['mode_freq']:,}x)")
                for val, freq in analysis["top_5"]:
                    pct5 = freq / analysis["count"] * 100
                    print(f"    {val!r}: {freq:,} ({pct5:.1f}%)")
            else:
                print("  No valid values")

    def build_summary(self) -> Dict[str, Any]:
        """Machine readable summary for cross dataset comparison."""
        columns = {}
        for header, stats in self.dataset_stats.items():
            analysis = stats["analysis"]
            entry: Dict[str, Any] = {
                "type": stats["type"], "total": stats["total"],
                "missing": stats["missing"],
                "missing_pct": (stats["missing"] / stats["total"] * 100
                                if stats["total"] else 0.0),
            }
            if stats["type"] in ("integer", "float"):
                entry.update({
                    "count": analysis["count"], "mean": analysis["mean"],
                    "median": analysis["median"], "min": analysis["min"],
                    "max": analysis["max"], "std": analysis["std"]})
            else:
                entry.update({
                    "count": analysis["count"], "unique": analysis["unique"],
                    "mode": analysis["mode"], "mode_freq": analysis["mode_freq"],
                    "top_5": analysis["top_5"]})
            columns[header] = entry
        return {
            "dataset": self.label, "file": self.filename,
            "rows": len(self.data), "n_columns": len(self.headers),
            "schema": [{"name": h, "type": self.column_types.get(h)}
                       for h in self.headers],
            "columns": columns,
            "groups": [{"keys": g["keys"], "n_groups": g["n_groups"],
                        "skipped": g["skipped"],
                        "top_groups": g["top_groups"]} for g in self.group_stats],
        }


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Dataset agnostic descriptive statistics, "
                    "standard library only.")
    parser.add_argument("csv_file", help="Input CSV file")
    parser.add_argument("--label", default=None,
                        help="Dataset name used in reports")
    parser.add_argument("--groups", action="append", default=[],
                        help="Grouping keys as a comma separated list, "
                             "repeatable. Example: --groups page_id "
                             "--groups page_id,ad_id. Use --groups none to "
                             "skip grouped analysis.")
    parser.add_argument("--json-out", default=None,
                        help="Write machine readable summary JSON for cross "
                             "dataset comparison")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    started = time.time()
    analyzer = DataAnalyzer(args.csv_file, label=args.label)
    try:
        analyzer.load_data()
    except Exception as exc:
        print(f"Error loading data: {exc}")
        sys.exit(1)

    group_keys = None
    if args.groups:
        if args.groups == ["none"]:
            group_keys = []
        else:
            group_keys = [g.split(",") for g in args.groups]

    analyzer.analyze_all(group_keys=group_keys)
    print(f"\nFinished in {time.time() - started:.1f} seconds.")

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(analyzer.build_summary(), handle, indent=2, default=str)
        print(f"Summary written to {args.json_out}")


if __name__ == "__main__":
    main()
