"""Run Q1–Q10 and record results, timings and plans.

    python bench/run_workload.py                 # all queries -> report/workload/
    python bench/run_workload.py q02 q08         # a subset
    python bench/run_workload.py --tag indexed   # write to report/workload/indexed/

For each query: 3 warm-up runs (so the buffer pool holds the pages), then 3
timed runs (median reported), then one EXPLAIN ANALYZE.  Writes
    <out>/qNN_result.csv     the query's output
    <out>/qNN_explain.txt    the EXPLAIN ANALYZE tree
    <out>/summary.csv        one row per query
    <out>/summary.md         the same, as a table for the report
and records which secondary indexes existed at the time, since every
number here depends on them.
"""
import argparse
import statistics
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config  # noqa: E402
import workload  # noqa: E402

WARM, TIMED = 3, 3


def secondary_indexes(conn):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT table_name, index_name,
                   GROUP_CONCAT(column_name ORDER BY seq_in_index)
            FROM information_schema.statistics
            WHERE table_schema = 'statcast' AND index_name <> 'PRIMARY'
            GROUP BY table_name, index_name
            ORDER BY table_name, index_name""")
        return [f"{t}.{i}({c})" for t, i, c in cur.fetchall()]


def bench(conn, q):
    for _ in range(WARM):
        workload.run(conn, q)
    times = []
    for _ in range(TIMED):
        t = time.perf_counter()
        result = workload.run(conn, q)
        times.append((time.perf_counter() - t) * 1000)
    tree = workload.explain_analyze(conn, q)
    return result, statistics.median(times), tree


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("queries", nargs="*", help="e.g. q02 q08 (default: all)")
    ap.add_argument("--tag", default="", help="subfolder under report/workload/")
    args = ap.parse_args()

    out = config.ROOT / "report" / "workload" / args.tag
    out.mkdir(parents=True, exist_ok=True)
    queries = [workload.load(k) for k in args.queries] if args.queries else workload.load_all()

    conn = workload.connect()
    indexes = secondary_indexes(conn)
    print("Secondary indexes:", ", ".join(indexes) or "none")

    rows = []
    for q in queries:
        result, ms, tree = bench(conn, q)
        result.to_csv(out / f"{q.key}_result.csv", index=False)
        (out / f"{q.key}_explain.txt").write_text(
            f"-- {q.key.upper()}  {q.title}\n{q.bind()}\n\n{tree}\n", encoding="utf-8")
        f = workload.plan_features(tree)
        rows.append({
            "query": q.key.upper(), "title": q.title, "rows_returned": len(result),
            "median_ms": round(ms, 1), "explain_ms": f["total_ms"],
            "table_scans": " ".join(f["table_scans"]) or "-",
            "indexes_used": " ".join(f["index_access"]) or "-",
            "filesort": f["filesort"], "hash_join": f["hash_join"],
            "temp_table": f["temp_table"],
        })
        print(f"{q.key.upper():<4} {ms:9.1f} ms  {len(result):>4} rows  "
              f"scans={rows[-1]['table_scans']:<10} sort={f['filesort']!s:<5} "
              f"hash={f['hash_join']!s:<5}  {q.title}")

    summary = pd.DataFrame(rows)
    summary.to_csv(out / "summary.csv", index=False)
    with open(out / "summary.md", "w", encoding="utf-8") as fh:
        fh.write(f"Secondary indexes: {', '.join(indexes) or 'none'}\n\n")
        fh.write(f"{WARM} warm-up runs, median of {TIMED} timed runs (client side, "
                 "includes fetch); explain_ms is the root 'actual time' from EXPLAIN ANALYZE.\n\n")
        fh.write(summary.to_markdown(index=False))
        fh.write("\n")
    print(f"\nWrote {out}")


if __name__ == "__main__":
    main()
