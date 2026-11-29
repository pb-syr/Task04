#!/usr/bin/env python3
"""
Pandas Descriptive Statistics
Task 3: generalized data summarization system.

Same analysis as pure_python_stats.py, implemented with Pandas. Accepts any
well formed CSV, detects column types dynamically and grouping keys from
the schema, and can export a machine readable summary JSON for cross
dataset comparison.

Usage:
    python pandas_stats.py <csv_file> [--groups key1,key2] [--label NAME]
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
import json
import os
import re
import sys
import time
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

MISSING_TOKENS = {"N/A", "NULL", "NA", "NONE", "-", "NAN"}

LIST_RE = r"^\[.*\]$|^\{.*\}$"
DATE_RES = [r"^\d{4}-\d{2}-\d{2}([ T].*)?$",
            r"^\d{2}/\d{2}/\d{4}([ T].*)?$",
            r"^\d{2}-\d{2}-\d{4}([ T].*)?$"]
BOOL_SET = {"true", "false", "yes", "no"}


def is_missing_value(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and np.isnan(value):
        return True
    stripped = str(value).strip()
    return stripped == "" or stripped.upper() in MISSING_TOKENS


def missing_mask(series: pd.Series) -> pd.Series:
    stripped = series.astype(str).str.strip()
    return (stripped == "") | stripped.str.upper().isin(MISSING_TOKENS)


def clean_numeric_series(series: pd.Series) -> pd.Series:
    """Apply the shared numeric cleaning, then coerce to float."""
    s = series.astype(str).str.strip()
    s = s.str.replace(r"[$,%]", "", regex=True)
    paren = s.str.startswith("(") & s.str.endswith(")")
    s = s.where(~paren, "-" + s.str.slice(1, -1))
    return pd.to_numeric(s, errors="coerce")


def infer_type(series: pd.Series) -> str:
    """Infer a column type from all of its non missing values."""
    valid = series[~missing_mask(series)].astype(str).str.strip()
    if len(valid) == 0:
        return "empty"
    if valid.str.match(LIST_RE).all():
        return "list"
    numbers = clean_numeric_series(valid)
    if numbers.notna().all():
        if ((numbers % 1) == 0).all():
            return "integer"
        return "float"
    date_pattern = "|".join(f"({p})" for p in DATE_RES)
    if valid.str.match(date_pattern).all():
        return "date"
    if valid.str.lower().isin(BOOL_SET).all():
        return "boolean"
    return "string"


def analyze_numeric(series: pd.Series) -> Dict[str, Any]:
    """Numeric statistics over raw fields."""
    numbers = clean_numeric_series(series)
    valid = numbers.dropna()
    total = len(series)
    n = len(valid)
    stats: Dict[str, Any] = {
        "count": n, "missing": total - n,
        "mean": None, "median": None, "min": None,
        "max": None, "std": None,
    }
    if n == 0:
        return stats
    stats.update({
        "mean": float(valid.mean()),
        "median": float(valid.median()),
        "min": float(valid.min()),
        "max": float(valid.max()),
        "std": float(valid.std(ddof=0)),
    })
    return stats


def analyze_categorical(series: pd.Series) -> Dict[str, Any]:
    """Frequency statistics over non missing stripped values."""
    valid = series[~missing_mask(series)].astype(str).str.strip()
    total = len(series)
    n = len(valid)
    stats: Dict[str, Any] = {
        "count": n, "unique": 0, "mode": None, "mode_freq": 0,
        "top_5": [], "missing": total - n,
    }
    if n == 0:
        return stats
    counts = valid.value_counts().rename_axis("value").reset_index(name="count")
    counts = counts.sort_values(["count", "value"], ascending=[False, True])
    stats.update({
        "unique": int(valid.nunique()),
        "mode": str(counts.iloc[0]["value"]),
        "mode_freq": int(counts.iloc[0]["count"]),
        "top_5": [[str(v), int(c)]
                  for v, c in zip(counts["value"].head(5),
                                  counts["count"].head(5))],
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


class PandasAnalyzer:
    """Dataset agnostic descriptive statistics with Pandas."""

    def __init__(self, filename: str, label: Optional[str] = None):
        self.filename = filename
        self.label = label or os.path.splitext(os.path.basename(filename))[0]
        self.df: Optional[pd.DataFrame] = None
        self.column_types: Dict[str, str] = {}
        self.dataset_stats: Dict[str, Dict[str, Any]] = {}
        self.group_stats: List[Dict[str, Any]] = []

    def load_data(self) -> None:
        """Load CSV as text so missing value handling stays explicit."""
        encodings = ["utf-8-sig", "utf-8", "latin-1", "cp1252"]
        for encoding in encodings:
            try:
                self.df = pd.read_csv(self.filename, encoding=encoding,
                                      dtype=str, keep_default_na=False,
                                      low_memory=False)
                print(f"Loaded with encoding {encoding}: "
                      f"{self.df.shape[0]:,} rows x {self.df.shape[1]} columns")
                return
            except UnicodeDecodeError:
                continue
        raise ValueError(f"Could not read {self.filename} with any known encoding")

    def analyze_column(self, column: str) -> Dict[str, Any]:
        assert self.df is not None
        series = self.df[column]
        col_type = infer_type(series)
        stats: Dict[str, Any] = {
            "name": column, "type": col_type, "total": len(series),
            "missing": int(missing_mask(series).sum()),
        }
        if col_type in ("integer", "float"):
            stats["analysis"] = analyze_numeric(series)
        else:
            stats["analysis"] = analyze_categorical(series)
        return stats

    def analyze_grouped(self, group_keys: List[str]) -> Dict[str, Any]:
        """Summarize one grouping: sizes plus the largest groups."""
        assert self.df is not None
        key_mask = pd.Series(True, index=self.df.index)
        for key in group_keys:
            key_mask &= ~missing_mask(self.df[key])
        skipped = int((~key_mask).sum())
        grouped_df = self.df[key_mask].copy()
        for key in group_keys:
            grouped_df[key] = grouped_df[key].astype(str).str.strip()
        sizes = grouped_df.groupby(group_keys, observed=True).size()
        sizes = sizes.sort_values(ascending=False)
        # Deterministic tie break by key for equal sizes.
        sizes = sizes.reset_index(name="size")
        sort_cols = ["size"] + group_keys
        sizes = sizes.sort_values(sort_cols, ascending=[False] + [True] * len(group_keys))

        numeric_cols = [c for c in self.df.columns
                        if c not in group_keys
                        and self.column_types.get(c) in ("integer", "float")][:2]
        cat_cols = [c for c in self.df.columns
                    if c not in group_keys
                    and self.column_types.get(c)
                    not in ("integer", "float", "empty")][:1]
        top_groups = []
        for _, row in sizes.head(10).iterrows():
            key = tuple(str(row[k]) for k in group_keys)
            mask = pd.Series(True, index=grouped_df.index)
            for k, v in zip(group_keys, key):
                mask &= grouped_df[k] == v
            sub = grouped_df[mask]
            summary: Dict[str, Any] = {"key": list(key),
                                       "size": int(row["size"]),
                                       "columns": {}}
            for col in numeric_cols:
                analysis = analyze_numeric(sub[col])
                if analysis["count"]:
                    summary["columns"][col] = {
                        "mean": analysis["mean"], "count": analysis["count"]}
            for col in cat_cols:
                analysis = analyze_categorical(sub[col])
                if analysis["count"]:
                    summary["columns"][col] = {
                        "unique": analysis["unique"], "mode": analysis["mode"]}
            top_groups.append(summary)
        return {"keys": group_keys, "n_groups": int(len(sizes)),
                "skipped": skipped, "top_groups": top_groups}

    def analyze_all(self,
                    group_keys: Optional[List[List[str]]] = None) -> None:
        assert self.df is not None
        keys_list = group_keys if group_keys is not None \
            else detect_group_keys(list(self.df.columns), self.column_types)

        print("=" * 70)
        print(f"DATASET (Pandas): {self.label}")
        print(f"File: {self.filename}")
        print("=" * 70)
        print(f"\nRows: {self.df.shape[0]:,}  Columns: {self.df.shape[1]}")
        print(f"Memory: {self.df.memory_usage(deep=True).sum() / 1024 ** 2:.2f} MB")

        self.dataset_stats = {}
        for column in self.df.columns:
            stats = self.analyze_column(column)
            self.column_types[column] = stats["type"]
            self.dataset_stats[column] = stats
            self._print_column_stats(column, stats)

        self.group_stats = []
        print("\n" + "=" * 70)
        print("GROUPED ANALYSIS")
        print("=" * 70)
        if not keys_list:
            print("No suitable grouping keys found; skipping grouped analysis.")
        for keys in keys_list:
            if not all(k in self.df.columns for k in keys):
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

    def _print_column_stats(self, column: str, stats: Dict[str, Any]) -> None:
        total = stats["total"]
        missing = stats["missing"]
        pct = (missing / total * 100) if total else 0
        print(f"\n{column}:")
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
        assert self.df is not None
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
            "rows": int(self.df.shape[0]), "n_columns": int(self.df.shape[1]),
            "schema": [{"name": c, "type": self.column_types.get(c)}
                       for c in self.df.columns],
            "columns": columns,
            "groups": [{"keys": g["keys"], "n_groups": g["n_groups"],
                        "skipped": g["skipped"],
                        "top_groups": g["top_groups"]} for g in self.group_stats],
        }


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Dataset agnostic descriptive statistics with Pandas.")
    parser.add_argument("csv_file", help="Input CSV file")
    parser.add_argument("--label", default=None,
                        help="Dataset name used in reports")
    parser.add_argument("--groups", action="append", default=[],
                        help="Grouping keys as a comma separated list, "
                             "repeatable. Use --groups none to skip grouped "
                             "analysis.")
    parser.add_argument("--json-out", default=None,
                        help="Write machine readable summary JSON for cross "
                             "dataset comparison")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    started = time.time()
    analyzer = PandasAnalyzer(args.csv_file, label=args.label)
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
