"""Run the named queries in sql/queries.sql against the SQLite database and save results to outputs/sql_results."""
import re
import sqlite3

import pandas as pd

import config as C


def load_queries(path=C.ROOT / "sql" / "queries.sql"):
    text = path.read_text(encoding="utf-8")
    blocks = re.split(r"^-- name: ", text, flags=re.M)[1:]
    queries = {}
    for block in blocks:
        name, body = block.split("\n", 1)
        sql = "\n".join(l for l in body.splitlines() if not l.strip().startswith("--")).strip()
        queries[name.strip()] = sql
    return queries


def main(show=True):
    print("Running SQL queries")
    out_dir = C.OUTPUTS / "sql_results"
    out_dir.mkdir(exist_ok=True)
    with sqlite3.connect(C.DB_PATH) as con:
        for name, sql in load_queries().items():
            df = pd.read_sql_query(sql, con)
            df.to_csv(out_dir / f"{name}.csv", index=False)
            if show:
                print(f"\n-- {name} ({len(df)} rows)\n{df.head(10).to_string(index=False)}")


if __name__ == "__main__":
    main()
