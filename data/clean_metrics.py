"""
Clean CSV metrics folders into a stable, query-friendly format (Parquet), plus produce manifests/reports.

Usage:
  python clean_metrics.py --input ./data --output ./cleaned
  python clean_metrics.py --input ./metrics ./theme_stats --output ./cleaned --write-csv

"""

from __future__ import annotations

import argparse
import csv
import hashlib
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd


# filename and path metadata parsing

RE_RELEASE_FILE = re.compile(r"(?P<release>\d{4}-\d{2}-\d{2}(?:\.\d+)?)")
RE_THEME_FILE = re.compile(r"(?:^|[._-])theme=(?P<theme>[^._-]+)")
RE_TYPE_FILE = re.compile(r"(?:^|[._-])type=(?P<type>[^._-]+)")

# path patterns for Metrics/metrics/<release>/row_counts/theme=<theme>/type=<type>/part-*.csv
RE_RELEASE_DIR = re.compile(r"/metrics/(?P<release>\d{4}-\d{2}-\d{2}(?:\.\d+)?)/")
RE_THEME_DIR = re.compile(r"/row_counts/theme=(?P<theme>[^/]+)/")
RE_TYPE_DIR = re.compile(r"/row_counts/theme=[^/]+/type=(?P<type>[^/]+)/")

def parse_metadata_from_path(path: Path) -> Dict[str, Optional[str]]:
    """
    Extract release/theme/type from files
    """
    s = str(path).replace("\\", "/")

    # Folder-based extraction 
    release = None
    theme = None
    tp = None

    m = RE_RELEASE_DIR.search(s)
    if m:
        release = m.group("release")

    m = RE_THEME_DIR.search(s)
    if m:
        theme = m.group("theme")

    m = RE_TYPE_DIR.search(s)
    if m:
        tp = m.group("type")

    # Use filename-based extraction if anything is missing
    name = path.name

    if release is None:
        m = RE_RELEASE_FILE.search(name)
        if m:
            release = m.group("release")

    if theme is None:
        m = RE_THEME_FILE.search(name)
        if m:
            theme = m.group("theme")

    if tp is None:
        m = RE_TYPE_FILE.search(name)
        if m:
            tp = m.group("type")

    return {"release_id": release, "theme": theme, "type": tp}

# cleaning rules

CHANGE_TYPE_MAP = {
    "remove": "removed",
    "removed": "removed",
    "delete": "removed",
    "deleted": "removed",
    "add": "added",
    "added": "added",
    "insert": "added",
    "inserted": "added",
    "update": "updated",
    "updated": "updated",
    "modify": "updated",
    "modified": "updated",
}

NUMERIC_NAME_HINTS = {
    # common numeric columns
    "total_count",
    "average_geometry_length_km",
    "total_geometry_length_km",
    "average_geometry_area_km2",
    "total_geometry_area_km2",
}

def normalize_colname(c: str) -> str:
    c = c.strip().lower()
    c = re.sub(r"\s+", "_", c)
    c = re.sub(r"[^a-z0-9_]+", "_", c)
    c = re.sub(r"_+", "_", c).strip("_")
    return c

def is_numericish_col(col: str) -> bool:
    return col.endswith("_count") or col in NUMERIC_NAME_HINTS

def clean_dataframe(df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, int]]:
    """Return cleaned df plus basic stats (e.g. null conversions)."""
    stats = {"empty_to_null_cells": 0, "trimmed_string_cells": 0, "change_type_normalized": 0}

    # Normalize column names
    df = df.copy()
    df.columns = [normalize_colname(c) for c in df.columns]

    # Trim strings + empty to NA
    for col in df.columns:
        if pd.api.types.is_object_dtype(df[col]) or pd.api.types.is_string_dtype(df[col]):
            s = df[col].astype("string")

            # trim whitespace
            trimmed = s.str.strip()
            stats["trimmed_string_cells"] += int((trimmed != s).sum(skipna=True))

            # empty to NA
            empty_mask = trimmed.eq("")
            stats["empty_to_null_cells"] += int(empty_mask.sum(skipna=True))
            trimmed = trimmed.mask(empty_mask)

            df[col] = trimmed

    # Normalize change_type
    if "change_type" in df.columns:
        ct = df["change_type"].astype("string").str.strip().str.lower()
        mapped = ct.map(lambda x: CHANGE_TYPE_MAP.get(x, x) if pd.notna(x) else x)
        stats["change_type_normalized"] = int((mapped != ct).sum(skipna=True))
        df["change_type"] = mapped

    # Coerce numeric columns
    for col in df.columns:
        if is_numericish_col(col):
            df[col] = pd.to_numeric(df[col], errors="coerce")

    return df, stats


# CSV reading

@dataclass
class ReadResult:
    df: Optional[pd.DataFrame]
    mode: str
    error: Optional[str]

def read_csv_robust(path: Path) -> ReadResult:
    """
    Try fast read first; if it fails, fall back to python engine skipping bad lines.
    """
    try:
        df = pd.read_csv(path)
        return ReadResult(df=df, mode="pandas_default", error=None)
    except Exception as e1:
        try:
            df = pd.read_csv(path, engine="python", on_bad_lines="skip")
            return ReadResult(df=df, mode="python_skip_bad_lines", error=str(e1))
        except Exception as e2:
            return ReadResult(df=None, mode="failed", error=f"default_error={e1} | fallback_error={e2}")


# schema family grouping for later SQL queries
def schema_fingerprint(columns: List[str]) -> str:
    joined = "|".join(columns)
    return hashlib.sha1(joined.encode("utf-8")).hexdigest()[:12]


def iter_csv_files(inputs: List[Path]) -> List[Path]:
    out: List[Path] = []
    for inp in inputs:
        if inp.is_file() and inp.suffix.lower() == ".csv":
            out.append(inp)
        elif inp.is_dir():
            out.extend([p for p in inp.rglob("*.csv") if p.is_file()])
    return sorted(set(out))

def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

def write_dataframe(df: pd.DataFrame, out_path: Path, write_csv: bool) -> None:
    ensure_parent(out_path)
    if write_csv:
        df.to_csv(out_path.with_suffix(".clean.csv"), index=False)
    df.to_parquet(out_path.with_suffix(".parquet"), index=False)

def rel_under_inputs(p: Path, inputs: List[Path]) -> Path:
    """
    Compute a stable relative path: prefer the longest matching input dir.
    """
    best_base = None
    best_len = -1
    for base in inputs:
        try:
            if base.is_dir():
                rel = p.relative_to(base)
                if len(str(base)) > best_len:
                    best_base = base
                    best_len = len(str(base))
        except Exception:
            continue
    if best_base is not None:
        return p.relative_to(best_base)
    return Path(p.name)

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", nargs="+", required=True, help="Input file(s) or folder(s) containing CSVs")
    ap.add_argument("--output", required=True, help="Output folder for cleaned parquet/csv + reports")
    ap.add_argument("--write-csv", action="store_true", help="Also write cleaned CSV alongside parquet")
    ap.add_argument("--max-files", type=int, default=0, help="Optional limit for quick runs (0 = no limit)")
    args = ap.parse_args()

    inputs = [Path(x).expanduser().resolve() for x in args.input]
    out_root = Path(args.output).expanduser().resolve()
    out_root.mkdir(parents=True, exist_ok=True)

    csv_files = iter_csv_files(inputs)
    if args.max_files and args.max_files > 0:
        csv_files = csv_files[: args.max_files]

    manifest_rows = []
    ingest_rows = []
    schema_rows = []

    for path in csv_files:
        meta = parse_metadata_from_path(path)
        rr = read_csv_robust(path)

        if rr.df is None:
            ingest_rows.append({
                "source_file": str(path),
                "read_mode": rr.mode,
                "rows": None,
                "cols": None,
                "read_error": rr.error,
            })
            continue

        raw_df = rr.df
        cleaned_df, cstats = clean_dataframe(raw_df)

        # add provenance columns
        cleaned_df.insert(0, "source_file", str(path))
        if meta["release_id"] is not None and "release_id" not in cleaned_df.columns:
            cleaned_df.insert(1, "release_id", meta["release_id"])
        if meta["theme"] is not None and "theme" not in cleaned_df.columns:
            cleaned_df.insert(2, "theme", meta["theme"])
        if meta["type"] is not None and "type" not in cleaned_df.columns:
            cleaned_df.insert(3, "type", meta["type"])

        # schema fingerprint after cleaning/normalization
        cols = list(cleaned_df.columns)
        fp = schema_fingerprint(cols)

        # output path preserving structure
        rel = rel_under_inputs(path, inputs)
        out_path = out_root / rel

        write_dataframe(cleaned_df, out_path, write_csv=args.write_csv)

        manifest_rows.append({
            "source_file": str(path),
            "output_base": str((out_root / rel).with_suffix("")),
            "release_id": meta["release_id"],
            "theme": meta["theme"],
            "type": meta["type"],
            "schema_fp": fp,
        })

        ingest_rows.append({
            "source_file": str(path),
            "read_mode": rr.mode,
            "rows": int(len(cleaned_df)),
            "cols": int(len(cleaned_df.columns)),
            "read_error": rr.error,
            **cstats,
        })

        schema_rows.append({
            "schema_fp": fp,
            "example_source_file": str(path),
            "n_cols": len(cols),
            "columns_pipe": "|".join(cols),
        })

    # write reports
    pd.DataFrame(manifest_rows).to_csv(out_root / "manifest.csv", index=False)
    pd.DataFrame(ingest_rows).to_csv(out_root / "ingest_report.csv", index=False)

    # de-dup schema rows
    if schema_rows:
        sdf = pd.DataFrame(schema_rows).drop_duplicates(subset=["schema_fp"])
        sdf.to_csv(out_root / "schema_families.csv", index=False)

    print(f"Cleaned {len(manifest_rows)} CSV file(s).")
    print(f"Outputs in: {out_root}")
    print("Reports: manifest.csv, ingest_report.csv, schema_families.csv")

    manifest_df = pd.DataFrame(manifest_rows)
    print("Missing release_id:", manifest_df["release_id"].isna().mean())
    print("Missing theme:", manifest_df["theme"].isna().mean())
    print("Missing type:", manifest_df["type"].isna().mean())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())