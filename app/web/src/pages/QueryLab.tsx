import { useEffect, useState } from "react";
import { api, runQuery, Row, RunResult } from "../api";
import {
  Card, DataTable, ErrorBox, PlanBadges, PlanTree, SqlBlock, Spinner, Timing, autoColumns, useLoad,
} from "../ui";

interface QueryInfo {
  key: string; title: string; question: string; exercises: string; selectivity: string; params: Row;
}
interface Preset { name: string; table: string; columns: string; active: boolean; size_mb: number | null }

const isDate = (v: any) => typeof v === "string" && /^\d{4}-\d{2}-\d{2}$/.test(v);

export default function QueryLab() {
  const queries = useLoad(() => api.get<QueryInfo[]>("/queries"), []);
  const [key, setKey] = useState("q02");
  const [params, setParams] = useState<Row>({});
  const [explain, setExplain] = useState(true);
  const [result, setResult] = useState<RunResult | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [history, setHistory] = useState<Row[]>([]);

  const q = queries.data?.find((x) => x.key === key);
  useEffect(() => { if (q) { setParams({ ...q.params }); setResult(null); setError(null); } }, [q?.key]);

  const run = async () => {
    setRunning(true); setError(null);
    try {
      const r = await runQuery(key, params, explain);
      setResult(r);
      setHistory((h) => [{
        n: h.length + 1, key, ms: r.ms, rows: r.rows.length, rows_read: r.rows_read,
        indexes: r.indexes.join(", ") || "baseline (PK/FK only)",
        plan: r.features ? [
          r.features.table_scans.length ? `scan ${r.features.table_scans.join(",")}` : "",
          r.features.index_access.filter((i) => i !== "temporary").join(","),
          r.features.filesort ? "sort" : "", r.features.hash_join ? "hash join" : "",
        ].filter(Boolean).join(" · ") : "—",
      }, ...h].slice(0, 30));
    } catch (e: any) { setError(e.message); }
    setRunning(false);
  };

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h2>Query Lab</h2>
          <p>Run any of the ten workload queries with your own parameters, see the plan MySQL picked
            (<code>EXPLAIN ANALYZE</code>), then build or drop one of the experiment indexes and run it again.</p>
        </div>
      </div>

      <div className="split">
        <div className="stack">
          <Card kicker="Workload" title="Queries">
            <ErrorBox error={queries.error} />
            <div className="qlist">
              {(queries.data ?? []).map((x) => (
                <button key={x.key} className={`qitem ${x.key === key ? "on" : ""}`} onClick={() => setKey(x.key)}>
                  <span className="qk">{x.key.toUpperCase()}</span>
                  <span className="qt">{x.title.replace(/^Q\d+\s+/, "")}</span>
                </button>
              ))}
            </div>
          </Card>
          <IndexPanel />
        </div>

        <div className="stack">
          {q && (
            <Card kicker={q.key.toUpperCase()} title={q.title.replace(/^Q\d+\s+/, "")} desc={q.question}>
              <div className="row" style={{ gap: 6, marginBottom: 12 }}>
                <span className="badge">exercises: {q.exercises}</span>
              </div>
              <p className="note" style={{ marginTop: 0 }}>Selectivity: {q.selectivity}</p>
              <div className="card-tools">
                {Object.entries(q.params).map(([k, def]) => (
                  <label className="field" key={k}>{k.replace(/_/g, " ")}
                    <input
                      type={typeof def === "number" ? "number" : isDate(def) ? "date" : "text"}
                      value={params[k] ?? ""}
                      style={typeof def === "string" && !isDate(def) ? { width: 110 } : undefined}
                      onChange={(e) => setParams({ ...params, [k]: typeof def === "number" ? +e.target.value : e.target.value })}
                    />
                  </label>
                ))}
                <label className="field" style={{ flexDirection: "row", alignItems: "center", gap: 8, paddingBottom: 8 }}>
                  <span className="switch"><input type="checkbox" aria-label="EXPLAIN ANALYZE" checked={explain} onChange={(e) => setExplain(e.target.checked)} /><span /></span>
                  EXPLAIN ANALYZE
                </label>
                <button className="btn" onClick={run} disabled={running}>
                  {running ? <Spinner /> : "▶"} Run query
                </button>
                <button className="btn ghost small" onClick={() => setParams({ ...q.params })}>Defaults</button>
              </div>
            </Card>
          )}

          <ErrorBox error={error} />

          {result && (
            <>
              <Card kicker="Result" title={`${result.rows.length.toLocaleString()} rows`}
                desc={<>Rows read by the storage engine (<code>Handler_read_*</code>): <b className="mono">{result.rows_read.toLocaleString()}</b>
                  {" · "}active experiment indexes: <b className="mono">{result.indexes.join(", ") || "none"}</b></>}
                timing={<Timing ms={result.ms} />}>
                {result.features && <div style={{ marginBottom: 12 }}><PlanBadges f={result.features} /></div>}
                <DataTable rows={result.rows} columns={autoColumns(result.columns, result.rows)} rank maxHeight={360} />
              </Card>
              <div className="stack">
                {result.plan && (
                  <Card kicker="EXPLAIN ANALYZE" title="Query plan"
                    desc={<>Red = full table scan · green = index access · gold = sort · blue = hash join.
                      Plan's own total: <b className="mono">{result.features?.total_ms?.toFixed(1)} ms</b></>}>
                    <PlanTree text={result.plan} />
                  </Card>
                )}
                <Card kicker="Executed SQL" title="With your parameters bound"
                  desc="Parameters are escaped by PyMySQL; the UI never sends raw SQL.">
                  <SqlBlock sql={result.sql} />
                </Card>
              </div>
            </>
          )}

          {history.length > 0 && (
            <Card kicker="This session" title="Run history"
              desc="Compare the same query across index configurations."
              tools={<button className="btn ghost small" onClick={() => setHistory([])}>Clear</button>}>
              <DataTable rows={history} maxHeight={280} columns={[
                { key: "n", label: "#", num: true },
                { key: "key", label: "Query", render: (r) => r.key.toUpperCase() },
                { key: "indexes", label: "Indexes" },
                { key: "ms", label: "ms", num: true },
                { key: "rows_read", label: "Rows read", num: true },
                { key: "rows", label: "Rows out", num: true },
                { key: "plan", label: "Plan" },
              ]} />
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}

function IndexPanel() {
  const [data, setData] = useState<{ presets: Preset[]; baseline: Row[]; build_ms?: number } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showBase, setShowBase] = useState(false);

  useEffect(() => { api.get("/indexes").then(setData).catch((e) => setError(e.message)); }, []);

  const toggle = async (p: Preset) => {
    setBusy(p.name); setError(null);
    try {
      setData(p.active ? await api.del(`/indexes/${p.name}`) : await api.post(`/indexes/${p.name}`));
    } catch (e: any) { setError(e.message); }
    setBusy(null);
  };
  const reset = async () => {
    setBusy("reset");
    try { setData(await api.post("/indexes-reset")); } catch (e: any) { setError(e.message); }
    setBusy(null);
  };

  return (
    <Card kicker="Physical design" title="Experiment indexes"
      desc="Building one on pitch (2.1 M rows) takes a few seconds. Reset returns to the PK-only baseline."
      tools={<>
        <button className="btn ghost small" onClick={reset} disabled={!!busy}>Reset to baseline</button>
        {busy && <Spinner />}
        {data?.build_ms !== undefined && <span className="timing">built in {(data.build_ms / 1000).toFixed(1)} s</span>}
      </>}>
      <ErrorBox error={error} />
      <div className="stack" style={{ gap: 6 }}>
        {(data?.presets ?? []).map((p) => (
          <div key={p.name} className={`idx-row ${p.active ? "on" : ""}`}>
            <label className="switch">
              <input type="checkbox" aria-label={`index ${p.name}`} checked={p.active} disabled={!!busy} onChange={() => toggle(p)} />
              <span />
            </label>
            <div>
              <code>{p.table}({p.columns})</code><br />
              <small>{p.name}</small>
            </div>
            <small>{busy === p.name ? <Spinner /> : p.size_mb !== null ? `${p.size_mb} MB` : ""}</small>
          </div>
        ))}
      </div>
      <div className="chalk" />
      <button className="btn ghost small" onClick={() => setShowBase(!showBase)}>
        {showBase ? "Hide" : "Show"} baseline keys ({data?.baseline.length ?? 0})
      </button>
      {showBase && data && (
        <div style={{ marginTop: 10 }}>
          <DataTable rows={data.baseline} maxHeight={260} columns={[
            { key: "tbl", label: "Table" }, { key: "idx", label: "Index" }, { key: "cols", label: "Columns" },
          ]} />
        </div>
      )}
    </Card>
  );
}
