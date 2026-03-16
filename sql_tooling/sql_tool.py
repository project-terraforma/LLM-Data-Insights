import duckdb
import re
from pathlib import Path
from typing import Any, Dict

DB_PATH = Path("./metrics.duckdb").resolve()

_SELECT_ONLY = re.compile(r"^\s*(select|with)\b", re.IGNORECASE)
_HAS_LIMIT = re.compile(r"\blimit\b", re.IGNORECASE)

class SQLTool:
    def __init__(self, db_path: Path = DB_PATH, default_limit: int = 200):
        self.con = duckdb.connect(str(db_path), read_only=True)
        self.default_limit = default_limit

    def run_sql(self, query: str) -> Dict[str, Any]:
        q = query
        if not _SELECT_ONLY.match(query):
            return {
                "query_executed": q,
                "error": "Only SELECT/CTE queries are allowed.",
                "columns": [],
                "rows": [],
                "row_count_returned": 0,
            }

        q = query.strip().rstrip(";")
        if not _HAS_LIMIT.search(q):
            q = f"{q}\nLIMIT {self.default_limit}"

        try:
            df = self.con.execute(q).fetchdf()
            return {
                "query_executed": q,
                "columns": list(df.columns),
                "rows": df.to_dict(orient="records"),
                "row_count_returned": len(df),
            }
        except Exception as e:
            return {
                "query_executed": q,
                "error": str(e),
                "columns": [],
                "rows": [],
                "row_count_returned": 0,
            }


    def close(self):
        self.con.close()

if __name__ == "__main__":
    tool = SQLTool()
    print(tool.run_sql("""
        SELECT release_id, theme, type, SUM(total_count) AS total
        FROM row_counts_accurate
        WHERE release_id IN ('2025-09-24.0','2025-07-23.0')
          AND theme='base' AND type='land_cover'
        GROUP BY 1,2,3
        ORDER BY release_id DESC
    """))
    tool.close()