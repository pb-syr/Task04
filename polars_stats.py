#!/usr/bin/env python3
"""
Polars Descriptive Statistics
Task 3: generalized data summarization system.

Same analysis as pure_python_stats.py, implemented with Polars. Accepts any
well formed CSV, detects column types dynamically and grouping keys from
the schema, and can export a machine readable summary JSON for cross
dataset comparison.

Polars notes: the CSV is read with infer_schema_length=0 so every column
arrives as text, empty fields are normalized to "", and summaries use
Polars expressions (str namespace, group_by, value_counts, n_unique)
instead of index based operations.

Usage:
    python polars_stats.py <csv_file> [--groups key1,key2] [--label NAME]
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
from typing import Any, Dict, List, Optional, Tuple

import polars as pl

MISSING_TOKENS = {"N/A", "NULL", "NA", "NONE", "-", "NAN"}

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


def not_missing_expr(column: str) -> pl.Expr:
    """Expression that is True for non missing values of a text column."""
    stripped = pl.col(column).str.strip_chars()
    return (stripped != "") & (
        ~stripped.str.to_uppercase().is_in(list(MISSING_TOKENS)))


def clean_number_expr(column: str) -> pl.Expr:
    """Expression applying the shared numeric cleaning, cast to Float64."""
    s = pl.col(column).str.strip_chars()
    s = s.str.replace_all(r"[$,%]", "")
    paren = (s.str.starts_with("(") & s.str.ends_with(")")
             & (s.str.len_chars() > 2))
    s = (pl.when(paren)
           .then(pl.concat_str([pl.lit("-"),
                                s.str.slice(1, s.str.len_chars() - 2)]))
           .otherwise(s))
    return s.cast(pl.Float64, strict=False)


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


class PolarsAnalyzer:
    """Dataset agnostic descriptive statistics with Polars."""

    def __init__(self, filename: str, label: Optional[str] = None):
        self.filename = filename
        self.label = label or os.path.splitext(os.path.basename(filename))[0]
        self.df: Optional[pl.DataFrame] = None
        self.column_types: Dict[str, str] = {}
        self.dataset_stats: Dict[str, Dict[str, Any]] = {}
        self.group_stats: List[Dict[str, Any]] = []

    def load_data(self) -> None:
        """Load CSV with every column as text."""
        for encoding in ("utf8", "utf8-lossy"):
            try:
                df = pl.read_csv(self.filename, infer_schema_length=0,
                                 encoding=encoding, null_values=[])
                self.df = df.with_columns(pl.all().fill_null(""))
                print(f"Loaded with encoding {encoding}: "
                      f"{self.df.shape[0]:,} rows x {self.df.shape[1]} columns")
                return
            except Exception:
                continue
        raise ValueError(f"Could not read {self.filename} with any known encoding")

    def raw_values(self, column: str, df: Optional[pl.DataFrame] = None) -> List[str]:
        frame = self.df if df is None else df
        assert frame is not None
        return [v if v is not None else "" for v in frame[column].to_list()]

    def analyze_numeric(self, column: str,
                        df: Optional[pl.DataFrame] = None) -> Dict[str, Any]:
        """Numeric statistics over raw fields, via Polars expressions."""
        frame = self.df if df is None else df
        assert frame is not None
        total = frame.shape[0]
        tmp = frame.select(clean_number_expr(column).alias("__num"))
        row = tmp.select(
            pl.col("__num").count().alias("count"),
            pl.col("__num").mean().alias("mean"),
            pl.col("__num").median().alias("median"),
            pl.col("__num").min().alias("min"),
            pl.col("__num").max().alias("max"),
            pl.col("__num").std(ddof=0).alias("std"),
        ).row(0, named=True)
        n = int(row["count"])
        stats: Dict[str, Any] = {
            "count": n, "missing": total - n,
            "mean": None, "median": None, "min": None,
            "max": None, "std": None,
        }
        if n == 0:
            return stats
        stats.update({
            "mean": float(row["mean"]),
            "median": float(row["median"]),
            "min": float(row["min"]),
            "max": float(row["max"]),
            "std": float(row["std"]) if row["std"] is not None else 0.0,
        })
        return stats

    def analyze_categorical(self, column: str,
                            df: Optional[pl.DataFrame] = None) -> Dict[str, Any]:
        """Frequency statistics over non missing stripped values."""
        frame = self.df if df is None else df
        assert frame is not None
        total = frame.shape[0]
        tmp = frame.select(pl.col(column).str.strip_chars().alias("v"))
        valid = tmp.filter(not_missing_expr("v")).get_column("v")
        n = len(valid)
        stats: Dict[str, Any] = {
            "count": n, "unique": 0, "mode": None, "mode_freq": 0,
            "top_5": [], "missing": total - n,
        }
        if n == 0:
            return stats
        vc = valid.value_counts().sort(["count", "v"],
                                       descending=[True, False])
        top = vc.head(5)
        stats.update({
            "unique": int(valid.n_unique()),
            "mode": str(top["v"][0]),
            "mode_freq": int(top["count"][0]),
            "top_5": [[str(v), int(c)]
                      for v, c in zip(top["v"].to_list(),
                                      top["count"].to_list())],
        })
        return stats

    def analyze_column(self, column: str) -> Dict[str, Any]:
        assert self.df is not None
        values = self.raw_values(column)
        col_type = infer_type(values)
        stats: Dict[str, Any] = {
            "name": column, "type": col_type, "total": len(values),
            "missing": sum(1 for v in values if is_missing(v)),
        }
        if col_type in ("integer", "float"):
            stats["analysis"] = self.analyze_numeric(column)
        else:
            stats["analysis"] = self.analyze_categorical(column)
        return stats

    def analyze_grouped(self, group_keys: List[str]) -> Dict[str, Any]:
        """Summarize one grouping: sizes plus the largest groups."""
        assert self.df is not None
        key_ok = pl.all_horizontal(*[not_missing_expr(k) for k in group_keys])
        gdf = (self.df.filter(key_ok)
                       .with_columns([pl.col(k).str.strip_chars().alias(k)
                                      for k in group_keys]))
        skipped = self.df.shape[0] - gdf.shape[0]
        sizes = (gdf.group_by(group_keys)
                    .agg(pl.len().alias("size"))
                    .sort(["size"] + group_keys,
                          descending=[True] + [False] * len(group_keys)))

        numeric_cols = [c for c in self.df.columns
                        if c not in group_keys
                        and self.column_types.get(c) in ("integer", "float")][:2]
        cat_cols = [c for c in self.df.columns
                    if c not in group_keys
                    and self.column_types.get(c)
                    not in ("integer", "float", "empty")][:1]

        top_groups = []
        for row in sizes.head(10).iter_rows(named=True):
            key = tuple(str(row[k]) for k in group_keys)
            mask = pl.all_horizontal(*[pl.col(k) == v
                                       for k, v in zip(group_keys, key)])
            sub = gdf.filter(mask)
            summary: Dict[str, Any] = {"key": list(key),
                                       "size": int(row["size"]),
                                       "columns": {}}
            for col in numeric_cols:
                analysis = self.analyze_numeric(col, df=sub)
                if analysis["count"]:
                    summary["columns"][col] = {
                        "mean": analysis["mean"],
                        "count": analysis["count"]}
            for col in cat_cols:
                analysis = self.analyze_categorical(col, df=sub)
                if analysis["count"]:
                    summary["columns"][col] = {
                        "unique": analysis["unique"],
                        "mode": analysis["mode"]}
            top_groups.append(summary)
        return {"keys": group_keys, "n_groups": sizes.shape[0],
                "skipped": skipped, "top_groups": top_groups}

    def analyze_all(self,
                    group_keys: Optional[List[List[str]]] = None) -> None:
        assert self.df is not None
        keys_list = group_keys if group_keys is not None \
            else detect_group_keys(self.df.columns, self.column_types)

        print("=" * 70)
        print(f"DATASET (Polars): {self.label}")
        print(f"File: {self.filename}")
        print("=" * 70)
        print(f"\nRows: {self.df.shape[0]:,}  Columns: {self.df.shape[1]}")
        print(f"Memory: {self.df.estimated_size() / 1024 ** 2:.2f} MB")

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
            "rows": int(self.df.shape[0]),
            "n_columns": int(self.df.shape[1]),
            "schema": [{"name": c, "type": self.column_types.get(c)}
                       for c in self.df.columns],
            "columns": columns,
            "groups": [{"keys": g["keys"], "n_groups": g["n_groups"],
                        "skipped": g["skipped"],
                        "top_groups": g["top_groups"]} for g in self.group_stats],
        }


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Dataset agnostic descriptive statistics with Polars.")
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
    analyzer = PolarsAnalyzer(args.csv_file, label=args.label)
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
