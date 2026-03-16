#!/usr/bin/env python3
from __future__ import annotations

import duckdb
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CLEANED_DIR = ROOT / "data" / "cleaned"
DB_PATH = HERE / "metrics.duckdb"

def main() -> int:
    if not CLEANED_DIR.exists():
        raise SystemExit(f"Cleaned directory not found: {CLEANED_DIR}")

    con = duckdb.connect(str(DB_PATH))
    con.execute("PRAGMA threads=4;")

    # row counts
    con.execute(f"""
    CREATE OR REPLACE VIEW row_counts AS
    SELECT *
    FROM read_parquet('{CLEANED_DIR}/metrics/*/row_counts/theme=*/type=*/part-*.parquet', union_by_name=TRUE);
    """)

    # Exclude removed for accurate counts
    con.execute("""
    CREATE OR REPLACE VIEW row_counts_accurate AS
    SELECT *
    FROM row_counts
    WHERE change_type IS NULL OR lower(change_type) <> 'removed';
    """)

    # Changelog stats
    con.execute(f"""
    CREATE OR REPLACE VIEW changelog_stats AS
    SELECT *
    FROM read_parquet('{CLEANED_DIR}/metrics/*/changelog_stats/*.parquet');
    """)

    # Per-release theme class summary stats
    con.execute(f"""
    CREATE OR REPLACE VIEW theme_class_summary_stats AS
    SELECT *
    FROM read_parquet('{CLEANED_DIR}/theme_class_summary_stats/*.parquet', union_by_name=true);
    """)

    # Per-release theme summary stats
    con.execute(f"""
    CREATE OR REPLACE VIEW theme_column_summary_stats AS
    SELECT *
    FROM read_parquet('{CLEANED_DIR}/theme_column_summary_stats/*.parquet', union_by_name=true);
    """)

    # Release to release comparison tables 
    con.execute(f"""
    CREATE OR REPLACE VIEW theme_column_release_to_release_comparisons AS
    SELECT *
    FROM read_parquet('{CLEANED_DIR}/theme_column_summary_stats/release_to_release_comparisons/*.parquet', union_by_name=true);
    """)

    # Debug
    print("DuckDB created:", DB_PATH)
    print("\nViews:")
    for (name,) in con.execute("SHOW TABLES").fetchall():
        print(" -", name)

    # check to see top releases/themes by total_count
    try:
        sample = con.execute("""
        SELECT release_id, theme, type, SUM(total_count) AS total
        FROM row_counts_accurate
        GROUP BY 1,2,3
        ORDER BY release_id DESC, total DESC
        LIMIT 10
        """).fetchdf()
        print("\nSample row_counts_accurate aggregate:")
        print(sample.to_string(index=False))
    except Exception as e:
        print("\n(Warning) sample aggregate query failed:", e)

    con.close()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())


# import duckdb
# from pathlib import Path

# CLEANED_DIR = Path("./cleaned").resolve()
# DB_PATH = Path("./metrics.duckdb").resolve()

# con = duckdb.connect(str(DB_PATH))
# con.execute("PRAGMA threads=4;")

# # Cleaned row_counts (raw grouped metrics)
# con.execute(f"""
# CREATE OR REPLACE VIEW row_counts AS
# SELECT *
# FROM read_parquet('{CLEANED_DIR}/metrics/*/row_counts/theme=*/type=*/part-*.parquet');
# """)

# con.execute("""
# CREATE OR REPLACE VIEW row_counts_accurate AS
# SELECT *
# FROM row_counts
# WHERE change_type IS NULL OR lower(change_type) <> 'removed';
# """)

# # Changelog stats
# con.execute(f"""
# CREATE OR REPLACE VIEW changelog_stats AS
# SELECT *
# FROM read_parquet('{CLEANED_DIR}/metrics/*/changelog_stats/part-*.parquet');
# """)

# # theme summary stats
# con.execute(f"""
# CREATE OR REPLACE VIEW theme_column_summary_stats AS
# SELECT *
# FROM read_parquet('{CLEANED_DIR}/theme_column_summary_stats/*.parquet');
# """)

# con.execute(f"""
# CREATE OR REPLACE VIEW theme_class_summary_stats AS
# SELECT *
# FROM read_parquet('{CLEANED_DIR}/theme_class_summary_stats/*.parquet');
# """)

# print("DuckDB initialized:", DB_PATH)
# print("Views:", con.execute("SHOW TABLES").fetchall())
# con.close()