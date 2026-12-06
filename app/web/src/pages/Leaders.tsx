import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { runQuery, seasonRange } from "../api";
import { useMeta } from "../App";
import { Card, DataTable, ErrorBox, Seg, Spinner, Timing, useLoad } from "../ui";

function PitchSelect({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const meta = useMeta();
  return (
    <label className="field">Pitch type
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {meta.pitch_types.map((t) => <option key={t.pitch_code} value={t.pitch_code}>{t.pitch_code} · {t.pitch_name}</option>)}
      </select>
    </label>
  );
}

function SeasonSeg({ value, onChange }: { value: number; onChange: (v: number) => void }) {
  const meta = useMeta();
  return <label className="field">Season<Seg value={value} onChange={onChange}
    options={meta.seasons.map((y) => ({ value: y, label: String(y) }))} /></label>;
}

const Num = ({ label, value, onChange, min = 0 }: { label: string; value: number; onChange: (v: number) => void; min?: number }) => (
  <label className="field">{label}
    <input type="number" min={min} value={value} onChange={(e) => onChange(Math.max(min, +e.target.value || 0))} />
  </label>
);

const nameCell = (hand: string) => (r: any) => (
  <span>{r.full_name} <span className="dim mono">{r[hand]}</span></span>
);

export default function Leaders() {
  const meta = useMeta();
  const last = meta.seasons.at(-1)!;
  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h2>Leaderboards</h2>
          <p>Four of the workload queries with their parameters exposed. Change a filter and the query re-runs
            against MySQL; the badge shows server-side time.</p>
        </div>
      </div>
      <div className="grid-2">
        <Velo season0={last} />
        <ExitVelo season0={last} />
      </div>
      <div className="grid-2">
        <RarePitch />
        <HomeRoad season0={last} />
      </div>
    </div>
  );
}

function Velo({ season0 }: { season0: number }) {
  const [code, setCode] = useState("FF");
  const [season, setSeason] = useState(season0);
  const [min, setMin] = useState(200);
  const q = useLoad(() => runQuery("q01", { pitch_code: code, ...seasonRange(season), min_pitches: min, limit: 25 }),
    [code, season, min]);
  return (
    <Card kicker="Q1" title="Hardest throwers" desc="Highest average velocity on one pitch type, minimum pitch count."
      timing={<Timing ms={q.data?.ms} />}
      tools={<><PitchSelect value={code} onChange={setCode} /><SeasonSeg value={season} onChange={setSeason} />
        <Num label="Min pitches" value={min} onChange={setMin} />{q.loading && <Spinner />}</>}>
      <ErrorBox error={q.error} />
      {q.data && <DataTable rank rows={q.data.rows} columns={[
        { key: "full_name", label: "Pitcher", render: nameCell("throws") },
        { key: "fastballs", label: "Pitches", num: true },
        { key: "avg_velo", label: "Avg mph", num: true, digits: 2 },
        { key: "max_velo", label: "Max mph", num: true, digits: 1 },
      ]} />}
    </Card>
  );
}

function ExitVelo({ season0 }: { season0: number }) {
  const [season, setSeason] = useState(season0);
  const [min, setMin] = useState(200);
  const q = useLoad(() => runQuery("q07", { ...seasonRange(season), min_bip: min, limit: 25 }), [season, min]);
  return (
    <Card kicker="Q7" title="Exit velocity leaders" desc="Average launch speed on balls in play; hard-hit = 95+ mph."
      timing={<Timing ms={q.data?.ms} />}
      tools={<><SeasonSeg value={season} onChange={setSeason} />
        <Num label="Min balls in play" value={min} onChange={setMin} />{q.loading && <Spinner />}</>}>
      <ErrorBox error={q.error} />
      {q.data && <DataTable rank rows={q.data.rows} columns={[
        { key: "full_name", label: "Batter", render: nameCell("bats") },
        { key: "balls_in_play", label: "BIP", num: true },
        { key: "avg_exit_velo", label: "Avg EV", num: true, digits: 1 },
        { key: "max_exit_velo", label: "Max EV", num: true, digits: 1 },
        { key: "hard_hit_pct", label: "Hard-hit %", num: true, digits: 1 },
      ]} />}
    </Card>
  );
}

function RarePitch() {
  const [code, setCode] = useState("CS");
  const [min, setMin] = useState(10);
  const q = useLoad(() => runQuery("q08", { pitch_code: code, min_pitches: min }), [code, min]);
  return (
    <Card kicker="Q8" title="Who throws it, and how well"
      desc="Every pitcher with this pitch type across all seasons. Try CS (slow curve, 0.03% of pitches) vs FF (31%) — the selectivity contrast behind Experiment 1."
      timing={<Timing ms={q.data?.ms} extra={q.data ? `${q.data.rows.length} pitchers` : ""} />}
      tools={<><PitchSelect value={code} onChange={setCode} />
        <Num label="Min pitches" value={min} onChange={setMin} />{q.loading && <Spinner />}</>}>
      <ErrorBox error={q.error} />
      {q.data && <DataTable rank rows={q.data.rows} columns={[
        { key: "full_name", label: "Pitcher", render: nameCell("throws") },
        { key: "pitches", num: true },
        { key: "avg_velo", label: "Velo", num: true, digits: 1 },
        { key: "avg_spin", label: "Spin", num: true },
        { key: "whiff_pct", label: "Whiff %", num: true, digits: 1 },
        { key: "est_woba_on_contact", label: "xwOBA con", num: true, digits: 3 },
      ]} />}
    </Card>
  );
}

function HomeRoad({ season0 }: { season0: number }) {
  const [code, setCode] = useState("FF");
  const [season, setSeason] = useState(season0);
  const q = useLoad(() => runQuery("q09", { pitch_code: code, ...seasonRange(season) }), [code, season]);
  const rows = q.data?.rows ?? [];
  return (
    <Card kicker="Q9" title="Home vs road velocity"
      desc="Each staff's average velocity at home minus on the road (mph). Above zero = throws harder at home."
      timing={<Timing ms={q.data?.ms} extra="4-table join" />}
      tools={<><PitchSelect value={code} onChange={setCode} /><SeasonSeg value={season} onChange={setSeason} />
        {q.loading && <Spinner />}</>}>
      <ErrorBox error={q.error} />
      {rows.length > 0 && (
        <div style={{ height: 470 }}>
          <ResponsiveContainer>
            <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 20, bottom: 4, left: 0 }} barCategoryGap={2}>
              <CartesianGrid stroke="#1f3454" strokeDasharray="2 6" horizontal={false} />
              <XAxis type="number" stroke="#2c4a73" tickLine={false} unit=" mph" />
              <YAxis type="category" dataKey="team_code" stroke="#2c4a73" tickLine={false} width={44} interval={0}
                tick={{ fontSize: 10.5 }} />
              <ReferenceLine x={0} stroke="#94a6c2" />
              <Tooltip cursor={{ fill: "rgba(243,239,228,0.04)" }} content={({ active, payload }) =>
                active && payload?.length ? (
                  <div className="tt">
                    <b>{payload[0].payload.team_name}</b>
                    <div>home {payload[0].payload.home_velo} · road {payload[0].payload.road_velo}</div>
                    <div>difference {payload[0].payload.home_minus_road > 0 ? "+" : ""}{payload[0].payload.home_minus_road} mph</div>
                    <div className="dim">{payload[0].payload.fastballs.toLocaleString()} pitches</div>
                  </div>) : null} />
              <Bar dataKey="home_minus_road" radius={4}>
                {rows.map((r) => <Cell key={r.team_code} fill={r.home_minus_road >= 0 ? "#e8504a" : "#3f95d6"} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
      <p className="note"><span className="dot" style={{ background: "#e8504a" }} /> harder at home &nbsp;
        <span className="dot" style={{ background: "#3f95d6" }} /> harder on the road &nbsp;·&nbsp;
        pitching team derived from <code>inning_topbot</code> + <code>game.home_team/away_team</code>.</p>
    </Card>
  );
}
