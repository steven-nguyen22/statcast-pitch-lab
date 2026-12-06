"""Run the physical-design experiments defined in bench/experiments.py.

    python bench/run_experiment.py e1 e2       # selected experiments
    python bench/run_experiment.py --all
    python bench/run_experiment.py --cleanup   # drop leftover x_* indexes/tables

For every Run (one physical design): apply setup -> ANALYZE TABLE -> record
index sizes -> for every Case: 3 warm-up runs, 3 timed runs (median),
one run bracketed by SHOW SESSION STATUS (rows read, sort and temp-table
counters), optionally an optimizer trace, then EXPLAIN ANALYZE -> teardown.

Writes report/experiments/<key>/{results.csv, index_sizes.csv, summary.md,
plans/<run>__<case>.txt}.
"""
import argparse
import hashlib
import json
import statistics
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config  # noqa: E402
import workload  # noqa: E402
from experiments import EXPERIMENTS  # noqa: E402

WARM, TIMED = 3, 3
OUT = config.ROOT / "report" / "experiments"
STATUS = ["Handler_read_first", "Handler_read_key", "Handler_read_last", "Handler_read_next",
          "Handler_read_prev", "Handler_read_rnd", "Handler_read_rnd_next",
          "Sort_merge_passes", "Sort_rows", "Sort_scan", "Sort_range",
          "Created_tmp_tables", "Created_tmp_disk_tables"]


# --------------------------------------------------------------------- db helpers

def execute(conn, sql, args=None):
    with conn.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchall() if cur.description else None


def run_case(conn, case):
    with conn.cursor() as cur:
        cur.execute(case.sql, case.params or None)
        cols = [d[0] for d in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)


def status(conn):
    names = ", ".join(f"'{s}'" for s in STATUS)
    return {k: int(v) for k, v in
            execute(conn, f"SHOW SESSION STATUS WHERE Variable_name IN ({names})")}


def cleanup(conn):
    """Remove anything an interrupted run left behind (x_* indexes and tables)."""
    for (t,) in execute(conn, "SELECT table_name FROM information_schema.tables "
                              "WHERE table_schema='statcast' AND table_name LIKE 'x\\_%%'"):
        execute(conn, f"DROP TABLE {t}")
        print(f"  dropped table {t}")
    for t, i in execute(conn, "SELECT DISTINCT table_name, index_name FROM information_schema.statistics "
                              "WHERE table_schema='statcast' AND index_name LIKE 'x\\_%%'"):
        execute(conn, f"DROP INDEX {i} ON {t}")
        print(f"  dropped index {t}.{i}")


def index_sizes(conn, tables):
    rows = []
    for t in tables:
        n = execute(conn, f"SELECT COUNT(*) FROM {t}")[0][0]
        stats = execute(conn, """
            SELECT index_name, stat_name, stat_value FROM mysql.innodb_index_stats
            WHERE database_name = 'statcast' AND table_name = %s
              AND stat_name IN ('size', 'n_leaf_pages')""", (t,))
        by_index = {}
        for i, s, v in stats:
            by_index.setdefault(i, {})[s] = v
        for i, s in sorted(by_index.items()):
            pages = s.get("size", 0)
            rows.append({"table": t, "index": i, "rows": n, "pages": pages,
                         "leaf_pages": s.get("n_leaf_pages"),
                         "size_mb": round(pages * 16384 / 1048576, 1),
                         "bytes_per_row": round(pages * 16384 / n, 1) if n else None})
    return rows


def filesort_summary(trace_json):
    """Find the filesort_summary block anywhere in an optimizer trace."""
    def walk(node):
        if isinstance(node, dict):
            if "filesort_summary" in node:
                return node["filesort_summary"]
            for v in node.values():
                if (found := walk(v)) is not None:
                    return found
        elif isinstance(node, list):
            for v in node:
                if (found := walk(v)) is not None:
                    return found
        return None
    return walk(json.loads(trace_json)) or {}


# --------------------------------------------------------------------- measurement

def measure(conn, case):
    for k, v in case.session.items():
        execute(conn, f"SET SESSION {k} = {int(v)}")
    try:
        for _ in range(WARM):
            run_case(conn, case)
        times = []
        for _ in range(TIMED):
            t = time.perf_counter()
            result = run_case(conn, case)
            times.append((time.perf_counter() - t) * 1000)

        before = status(conn)
        run_case(conn, case)
        after = status(conn)
        counters = {k: after[k] - before[k] for k in STATUS}

        sort = {}
        if case.trace:
            execute(conn, "SET SESSION optimizer_trace = 'enabled=on', "
                          "optimizer_trace_max_mem_size = 4194304")
            run_case(conn, case)
            trace = execute(conn, "SELECT trace FROM information_schema.optimizer_trace")[0][0]
            execute(conn, "SET SESSION optimizer_trace = 'enabled=off'")
            sort = filesort_summary(trace)

        with conn.cursor() as cur:
            cur.execute("EXPLAIN ANALYZE " + case.sql, case.params or None)
            tree = cur.fetchone()[0]
    finally:
        for k in case.session:
            execute(conn, f"SET SESSION {k} = DEFAULT")

    f = workload.plan_features(tree)
    reads = sum(v for k, v in counters.items() if k.startswith("Handler_read"))
    return {
        "median_ms": round(statistics.median(times), 1),
        "min_ms": round(min(times), 1),
        "explain_ms": f["total_ms"],
        "rows_returned": len(result),
        "rows_read": reads,
        "full_scan_reads": counters["Handler_read_rnd_next"],
        "index_reads": counters["Handler_read_next"] + counters["Handler_read_prev"],
        "key_lookups": counters["Handler_read_key"],
        "table_scans": " ".join(f["table_scans"]) or "-",
        "indexes_used": " ".join(f["index_access"]) or "-",
        "sort": f["filesort"],
        "hash_join": f["hash_join"],
        "sort_merge_passes": counters["Sort_merge_passes"],
        "tmp_disk_tables": counters["Created_tmp_disk_tables"],
        "sort_algorithm": sort.get("sort_algorithm"),
        "sort_peak_memory": sort.get("peak_memory_used"),
        "sort_chunks_spilled": sort.get("num_initial_chunks_spilled_to_disk"),
        "result_hash": hashlib.md5(result.to_csv(index=False).encode()).hexdigest()[:10],
    }, tree


def run_experiment(conn, exp):
    out = OUT / exp.key
    (out / "plans").mkdir(parents=True, exist_ok=True)
    print(f"\n=== {exp.key.upper()}  {exp.title}")
    results, sizes = [], []

    for run in exp.runs:
        t0 = time.perf_counter()
        try:
            for stmt in run.setup:
                execute(conn, stmt)
            for t in run.analyze:
                execute(conn, f"ANALYZE TABLE {t}")
            setup_s = time.perf_counter() - t0
            for row in index_sizes(conn, run.analyze):
                sizes.append({"run": run.label, **row})
            print(f"  [{run.label}]  setup {setup_s:.1f}s  {run.note}")

            for case in run.cases:
                row, tree = measure(conn, case)
                results.append({"run": run.label, "case": case.name, **row})
                (out / "plans" / f"{run.label}__{case.name}.txt").write_text(
                    f"-- {exp.key} / {run.label} / {case.name}\n"
                    f"-- session: {case.session or 'defaults'}\n"
                    f"{case.sql}\n-- params: {case.params}\n\n{tree}\n", encoding="utf-8")
                print(f"    {case.name:<22} {row['median_ms']:>9.1f} ms  read {row['rows_read']:>10,}"
                      f"  scan={row['table_scans']:<8} idx={row['indexes_used']:<22}"
                      f" sort={row['sort']!s:<5} hash={row['hash_join']!s:<5}"
                      + (f" merges={row['sort_merge_passes']} spilled={row['sort_chunks_spilled']}"
                         if case.trace else ""), flush=True)
        finally:
            for stmt in run.teardown:
                execute(conn, stmt)

    df = pd.DataFrame(results)
    # Every design must return the same answer for the same case.
    df["result_ok"] = df.groupby("case").result_hash.transform(lambda h: h.nunique() == 1)
    df.to_csv(out / "results.csv", index=False)
    sizes_df = pd.DataFrame(sizes)
    sizes_df.to_csv(out / "index_sizes.csv", index=False)
    write_summary(out, exp, df, sizes_df)
    bad = df[~df.result_ok]
    if len(bad):
        print(f"  !! results differ between designs for: {sorted(set(bad['case']))}")


def write_summary(out, exp, df, sizes):
    cols = ["run", "case", "median_ms", "explain_ms", "rows_returned", "rows_read",
            "full_scan_reads", "index_reads", "key_lookups", "table_scans", "indexes_used",
            "sort", "hash_join"]
    extra = ["sort_merge_passes", "sort_algorithm", "sort_peak_memory", "sort_chunks_spilled",
             "tmp_disk_tables"]
    cols += [c for c in extra if df[c].notna().any() and (df[c] != 0).any()]
    cols.append("result_ok")
    with open(out / "summary.md", "w", encoding="utf-8") as fh:
        fh.write(f"# {exp.key.upper()}: {exp.title}\n\n{exp.question}\n\n")
        fh.write("## Runs\n\n")
        for run in exp.runs:
            fh.write(f"- **{run.label}**: setup {'; '.join(run.setup) or 'none'}"
                     f"{'. ' + run.note if run.note else ''}\n")
        fh.write(f"\n## Results\n\n{WARM} warm-up runs, then median of {TIMED} timed runs (client "
                 "side). rows_read = all Handler_read_* for one execution: full_scan_reads "
                 "(Handler_read_rnd_next), index_reads (next/prev), key_lookups "
                 "(Handler_read_key).\n\n")
        fh.write(df[cols].to_markdown(index=False))
        if len(sizes):
            fh.write("\n\n## Index sizes (after ANALYZE TABLE)\n\n")
            fh.write(sizes.drop_duplicates(["table", "index", "pages"]).to_markdown(index=False))
        fh.write("\n")


# --------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("experiments", nargs="*", help=" ".join(EXPERIMENTS))
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--cleanup", action="store_true")
    args = ap.parse_args()
    if unknown := set(args.experiments) - set(EXPERIMENTS):
        ap.error(f"unknown experiments {sorted(unknown)}; choose from {' '.join(EXPERIMENTS)}")

    conn = workload.connect()
    print("Cleaning up leftovers")
    cleanup(conn)
    if args.cleanup:
        return

    pitch_idx = {i for (i,) in execute(conn, "SELECT DISTINCT index_name FROM information_schema.statistics "
                                              "WHERE table_schema='statcast' AND table_name='pitch'")}
    if pitch_idx != {"PRIMARY"}:
        raise SystemExit(f"pitch has secondary indexes {sorted(pitch_idx - {'PRIMARY'})}; "
                         "run sql/04_experiment_baseline.sql first")

    keys = list(EXPERIMENTS) if args.all else args.experiments
    if not keys:
        ap.error("name experiments (e1 .. e6) or pass --all")
    start = time.perf_counter()
    for k in keys:
        run_experiment(conn, EXPERIMENTS[k])
    print(f"\nDone in {(time.perf_counter() - start) / 60:.1f} min")


if __name__ == "__main__":
    main()
