import { useMemo, useState } from "react";
import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { runQuery, Row } from "../api";
import { useMeta } from "../App";
import { Card, ChartTip, DataTable, ErrorBox, Spinner, Timing, pitchColor, useLoad } from "../ui";

// Validated (dark surface, all pairs, CVD) — one colour per season, fixed order.
const SEASON_COLORS = ["#3f95d6", "#c28b1e", "#c0509a"];
const MONTHS = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export default function Trends() {
  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h2>League Trends</h2>
          <p>League-wide summaries. These are the full-table queries in the workload: each one aggregates
            hundreds of thousands to millions of rows on every run.</p>
        </div>
      </div>
      <VeloByMonth />
      <div className="grid-2">
        <WhiffByType />
        <CountGrid />
      </div>
      <Platoon />
    </div>
  );
}

function VeloByMonth() {
  const meta = useMeta();
  const [code, setCode] = useState("FF");
  const q = useLoad(() => runQuery("q10", { pitch_code: code }), [code]);
  const seasons = meta.seasons;
  const data = useMemo(() => {
    const byMonth: Record<number, Row> = {};
    for (const r of q.data?.rows ?? []) {
      byMonth[r.month] ??= { month: MONTHS[r.month] };
      byMonth[r.month][r.season] = r.avg_velo;
      byMonth[r.month][`n${r.season}`] = r.fastballs;
    }
    return Object.keys(byMonth).map(Number).sort((a, b) => a - b).map((m) => byMonth[m]);
  }, [q.data]);
  const vals = (q.data?.rows ?? []).map((r) => r.avg_velo);
  return (
    <Card kicker="Q10" title="Velocity by month"
      desc="Average velocity of one pitch type per calendar month, one line per season. Pitchers usually gain velocity as spring turns to summer."
      timing={<Timing ms={q.data?.ms} extra={q.data ? `${q.data.rows_read.toLocaleString()} rows read` : ""} />}
      tools={<>
        <label className="field">Pitch type
          <select value={code} onChange={(e) => setCode(e.target.value)}>
            {meta.pitch_types.map((t) => <option key={t.pitch_code} value={t.pitch_code}>{t.pitch_code} · {t.pitch_name}</option>)}
          </select>
        </label>{q.loading && <Spinner />}
      </>}>
      <ErrorBox error={q.error} />
      {data.length > 0 && (
        <div style={{ height: 300 }}>
          <ResponsiveContainer>
            <LineChart data={data} margin={{ top: 8, right: 24, bottom: 0, left: -6 }}>
              <CartesianGrid stroke="#1f3454" strokeDasharray="2 6" vertical={false} />
              <XAxis dataKey="month" stroke="#2c4a73" tickLine={false} />
              <YAxis stroke="#2c4a73" tickLine={false} width={48}
                domain={[Math.floor(Math.min(...vals) - 0.3), Math.ceil(Math.max(...vals) + 0.3)]} />
              <Tooltip content={<ChartTip unit=" mph" />} cursor={{ stroke: "#2c4a73" }} />
              <Legend wrapperStyle={{ fontSize: 12, color: "#94a6c2" }} />
              {seasons.map((y, i) => (
                <Line key={y} dataKey={String(y)} name={String(y)} stroke={SEASON_COLORS[i % 3]} strokeWidth={2}
                  connectNulls dot={{ r: 4, fill: SEASON_COLORS[i % 3], stroke: "#0f1c31", strokeWidth: 2 }}
                  activeDot={{ r: 6 }} />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </Card>
  );
}

function WhiffByType() {
  const [min, setMin] = useState(500);
  const q = useLoad(() => runQuery("q04", { min_swings: min }), [min]);
  const rows = q.data?.rows ?? [];
  return (
    <Card kicker="Q4" title="Swing-and-miss by pitch type"
      desc="Whiffs ÷ swings over every pitch in the database (a foul tip counts as contact)."
      timing={<Timing ms={q.data?.ms} extra="full scan" />}
      tools={<>
        <label className="field">Min swings
          <input type="number" min={0} value={min} onChange={(e) => setMin(Math.max(0, +e.target.value || 0))} />
        </label>{q.loading && <Spinner />}
      </>}>
      <ErrorBox error={q.error} />
      {rows.length > 0 && (
        <div style={{ height: Math.max(220, rows.length * 28) }}>
          <ResponsiveContainer>
            <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 40, bottom: 0, left: 0 }} barCategoryGap={4}>
              <CartesianGrid stroke="#1f3454" strokeDasharray="2 6" horizontal={false} />
              <XAxis type="number" stroke="#2c4a73" tickLine={false} unit="%" />
              <YAxis type="category" dataKey="pitch_name" stroke="#2c4a73" tickLine={false} width={120} interval={0}
                tick={{ fontSize: 11.5 }} />
              <Tooltip cursor={{ fill: "rgba(243,239,228,0.04)" }} content={({ active, payload }) =>
                active && payload?.length ? (
                  <div className="tt">
                    <b>{payload[0].payload.pitch_name} ({payload[0].payload.pitch_code})</b>
                    <div>whiff {payload[0].payload.whiff_pct}%</div>
                    <div className="dim">{payload[0].payload.whiffs.toLocaleString()} / {payload[0].payload.swings.toLocaleString()} swings</div>
                  </div>) : null} />
              <Bar dataKey="whiff_pct" radius={[0, 4, 4, 0]}
                label={{ position: "right", fill: "#94a6c2", fontSize: 11, formatter: (v: any) => `${v}%` }}>
                {rows.map((r) => <Cell key={r.pitch_code} fill={pitchColor(r.pitch_code)} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </Card>
  );
}

function CountGrid() {
  const q = useLoad(() => runQuery("q06", { min_pitches: 0 }), []);
  const [metric, setMetric] = useState<"fastball_pct" | "breaking_pct" | "offspeed_pct">("fastball_pct");
  const cell: Record<string, Row> = {};
  for (const r of q.data?.rows ?? []) cell[r.count_state] = r;
  const vals = Object.values(cell).map((r) => r[metric]);
  const lo = Math.min(...vals), hi = Math.max(...vals);
  // Sequential: one hue (clay), light → dark by share.
  const shade = (v: number) => {
    const t = hi > lo ? (v - lo) / (hi - lo) : 0.5;
    return `rgba(224, 138, 79, ${0.08 + 0.72 * t})`;
  };
  const label = { fastball_pct: "Fastball", breaking_pct: "Breaking", offspeed_pct: "Offspeed" }[metric];
  return (
    <Card kicker="Q6" title="Pitch selection by count"
      desc="Share of each pitch family in all 12 ball-strike counts. Pitchers lean on fastballs when behind (3-0) and on breaking/offspeed when ahead (0-2)."
      timing={<Timing ms={q.data?.ms} extra="full scan" />}
      tools={
        <div className="seg">
          {(["fastball_pct", "breaking_pct", "offspeed_pct"] as const).map((m) => (
            <button key={m} className={metric === m ? "on" : ""} onClick={() => setMetric(m)}>
              {m.split("_")[0]}
            </button>
          ))}
        </div>
      }>
      <ErrorBox error={q.error} />
      {q.loading && !q.data && <Spinner />}
      {q.data && (
        <>
          <div className="count-grid">
            <div />
            {[0, 1, 2].map((s) => <div className="hdr" key={s}>{s} strike{s === 1 ? "" : "s"}</div>)}
            {[0, 1, 2, 3].map((b) => (
              <Row4 key={b} b={b} cell={cell} metric={metric} shade={shade} />
            ))}
          </div>
          <p className="note">{label} share of pitches in each count · darker = higher · hover a cell for the pitch count.</p>
        </>
      )}
    </Card>
  );
}

function Row4({ b, cell, metric, shade }: { b: number; cell: Record<string, Row>; metric: string; shade: (v: number) => string }) {
  return (
    <>
      <div className="hdr">{b} ball{b === 1 ? "" : "s"}</div>
      {[0, 1, 2].map((s) => {
        const r = cell[`${b}-${s}`];
        return (
          <div key={s} className="count-cell" style={{ background: r ? shade(r[metric]) : undefined }}
            title={r ? `${b}-${s}: ${r.pitches.toLocaleString()} pitches, avg ${r.avg_velo} mph` : ""}>
            <b>{r ? `${r[metric].toFixed(1)}%` : "—"}</b>
            <i>{b}-{s} · {r ? (r.pitches / 1000).toFixed(0) + "K" : ""}</i>
          </div>
        );
      })}
    </>
  );
}

function Platoon() {
  const [min, setMin] = useState(1000);
  const q = useLoad(() => runQuery("q05", { min_pa: min }), [min]);
  const hand = { L: "Left", R: "Right", S: "Switch" } as Record<string, string>;
  return (
    <Card kicker="Q5" title="Platoon splits"
      desc="Batter's listed side vs pitcher's throwing hand, over every plate appearance. Same-side matchups (L vs L, R vs R) favour the pitcher."
      timing={<Timing ms={q.data?.ms} extra="self-join of player" />}
      tools={<>
        <label className="field">Min PA
          <input type="number" min={0} value={min} onChange={(e) => setMin(Math.max(0, +e.target.value || 0))} />
        </label>{q.loading && <Spinner />}
      </>}>
      <ErrorBox error={q.error} />
      {q.data && <DataTable rows={q.data.rows} columns={[
        { key: "batter_bats", label: "Batter", render: (r) => `${hand[r.batter_bats] ?? r.batter_bats}-handed hitters` },
        { key: "pitcher_throws", label: "vs pitcher", render: (r) => <span className={r.batter_bats === r.pitcher_throws ? "badge sort" : "badge"}>{hand[r.pitcher_throws]}-handed{r.batter_bats === r.pitcher_throws ? " · same side" : ""}</span> },
        { key: "pa", label: "PA", num: true },
        { key: "batting_avg", label: "AVG", num: true, render: (r) => r.batting_avg.toFixed(3).replace(/^0/, "") },
        { key: "k_pct", label: "K %", num: true, digits: 1 },
        { key: "bb_pct", label: "BB %", num: true, digits: 1 },
        { key: "hr_pct", label: "HR %", num: true, digits: 2 },
      ]} />}
    </Card>
  );
}
