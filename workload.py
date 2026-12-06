"""The Q1–Q10 workload: load, parameterize, run and EXPLAIN the queries.

Shared by bench/run_workload.py, the experiment runner and the Streamlit app.

Each sql/queries/qNN.sql starts with a comment header:

    -- Q2  A pitcher's fastest pitches in a date range
    -- question:    For one pitcher over a given date range, ...
    -- exercises:   Range filter on two columns, sort on a measure, LIMIT
    -- selectivity: ...
    -- params:      pitcher_id=694819; start=2026-04-01; end=2026-06-30; limit=20

Parameters appear in the SQL as %(name)s.  pymysql substitutes them as
literals on the client, so the optimizer sees real constants (which the
selectivity experiments depend on).  Because of that substitution the SQL
body must not contain a literal percent sign.
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
import pymysql
from pymysql.converters import escape_item

import config

QUERY_DIR = config.ROOT / "sql" / "queries"


@dataclass
class Query:
    key: str                     # "q02"
    title: str                   # "A pitcher's fastest pitches in a date range"
    question: str = ""
    exercises: str = ""
    selectivity: str = ""
    params: dict = field(default_factory=dict)
    sql: str = ""                # comments stripped, ready to execute

    def bind(self, **overrides):
        """SQL with parameters substituted, for display (EXPLAIN text, the UI)."""
        args = {**self.params, **overrides}
        return self.sql % {k: escape_item(v, "utf8mb4") for k, v in args.items()}


def connect():
    return pymysql.connect(**config.MYSQL, autocommit=True)


def _value(text):
    text = text.strip()
    return int(text) if re.fullmatch(r"-?\d+", text) else text


def load(key):
    """Load sql/queries/<key>.sql, e.g. load("q02")."""
    path = QUERY_DIR / f"{key}.sql"
    q = Query(key=key, title="")
    body = []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"--\s*(\w+):\s*(.*)", line)
        if m and m[1] in ("question", "exercises", "selectivity"):
            setattr(q, m[1], m[2].strip())
        elif m and m[1] == "params":
            q.params = {k.strip(): _value(v) for k, v in
                        (p.split("=", 1) for p in m[2].split(";") if p.strip())}
        elif not q.title and (m := re.match(r"--\s*Q\d+\s+(.*)", line)):
            q.title = m[1].strip()
        code = line.split("--", 1)[0].rstrip()
        if code:
            body.append(code)
    q.sql = "\n".join(body).rstrip().rstrip(";")
    return q


def load_all():
    return [load(p.stem) for p in sorted(QUERY_DIR.glob("q*.sql"))]


def run(conn, q, **overrides):
    """Execute and return a DataFrame."""
    with conn.cursor() as cur:
        cur.execute(q.sql, {**q.params, **overrides})
        cols = [d[0] for d in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)


def explain_analyze(conn, q, **overrides):
    """EXPLAIN ANALYZE tree as text (the query is actually executed)."""
    with conn.cursor() as cur:
        cur.execute("EXPLAIN ANALYZE " + q.sql, {**q.params, **overrides})
        return cur.fetchone()[0]


def plan_features(tree):
    """Summarize an EXPLAIN ANALYZE tree into a few comparable facts."""
    first = re.search(r"actual time=[\d.]+\.\.([\d.]+)", tree)
    return {
        "total_ms": float(first[1]) if first else None,
        "table_scans": re.findall(r"Table scan on (\w+)", tree),
        "index_access": sorted(set(re.findall(r"using (\w+)", tree))),
        "filesort": bool(re.search(r"-> Sort", tree)),
        "hash_join": "Inner hash join" in tree,
        "nested_loop": "Nested loop" in tree,
        "temp_table": "temporary table" in tree,
    }
