import { useEffect, useMemo, useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, runQuery, seasonRange, Row } from "../api";
import { useMeta } from "../App";
import {
  Card, ChartTip, DataTable, ErrorBox, PlayerSearch, Seg, Spinner, StrikeZone, Tile, Timing,
  pitchColor, useLoad,
} from "../ui";

const DEFAULT_PITCHER = 694819;

export default function Scouting() {
  const meta = useMeta();
  const [pid, setPid] = useState(DEFAULT_PITCHER);
  const [season, setSeason] = useState(meta.seasons.at(-1)!);
  const [zoneCode, setZoneCode] = useState("");
  const [veloCode, setVeloCode] = useState("");

  const report = useLoad(() => api.get(`/pitcher/${pid}?season=${season}`), [pid, season]);
  const arsenal: Row[] = report.data?.arsenal ?? [];

  // Default the velocity chart to the pitcher's most-used fastball.
  useEffect(() => {
    const fb = arsenal.find((a) => ["FF", "SI", "FC"].includes(a.pitch_code)) ?? arsenal[0];
    setVeloCode(fb?.pitch_code ?? "");
    setZoneCode("");
  }, [report.data]);

  const locs = useLoad(
    () => api.get(`/pitcher/${pid}/locations?season=${season}&pitch_code=${zoneCode}&limit=1500`),
    [pid, season, zoneCode]);

  const velo = useLoad(
    () => veloCode
      ? runQuery("q03", { pitcher_id: pid, pitch_code: veloCode, ...seasonRange(season) })
      : Promise.resolve(null),
    [pid, season, veloCode]);

  const s = report.data?.summary;
  const p = report.data?.player;
  const totalPitches = arsenal.reduce((n, a) => n + a.pitches, 0);
  const kPct = s && s.batters_faced ? (100 * s.strikeouts / s.batters_faced).toFixed(1) + "%" : "—";

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h2>Scouting Report</h2>
          <p>Pick any pitcher and season. Every number below is computed live from the <code>pitch</code>,{" "}
            <code>at_bat</code> and <code>player</code> tables.</p>
        </div>
        <div className="spacer" />
        <PlayerSearch role="pitcher" onSelect={(pl) => setPid(pl.player_id)} />
        <Seg value={season} onChange={setSeason}
          options={meta.seasons.map((y) => ({ value: y, label: String(y) }))} />
      </div>

      <ErrorBox error={report.error} />

      <Card kicker={p ? `${p.throws}HP · player ${p.player_id}` : "loading"}
        title={p ? p.full_name : "…"}
        desc={`${season} regular season`}
        timing={<Timing ms={report.data ? report.data.ms.summary + report.data.ms.arsenal : null}
          extra="2 queries" />}>
        <div className={`tiles ${report.loading ? "loading-veil" : ""}`}>
          <Tile label="Games" value={s?.games ?? "—"} />
          <Tile label="Batters faced" value={s?.batters_faced?.toLocaleString() ?? "—"} />
          <Tile label="Pitches" value={totalPitches.toLocaleString()} />
          <Tile label="Strikeouts" value={s?.strikeouts ?? "—"} gold />
          <Tile label="K%" value={kPct} gold />
          <Tile label="Walks" value={s?.walks ?? "—"} />
          <Tile label="Home runs" value={s?.home_runs ?? "—"} />
          <Tile label="Top velo" value={arsenal.length ? Math.max(...arsenal.map((a) => a.max_velo ?? 0)).toFixed(1) : "—"} />
        </div>
      </Card>

      <div className="grid-2">
        <Card kicker="Arsenal" title="Pitch mix"
          desc="Usage, velocity, spin, movement (inches, catcher's view) and whiff rate per pitch type.">
          {arsenal.length === 0 && !report.loading
            ? <div className="empty">No pitches for this pitcher in {season}.</div>
            : <DataTable rows={arsenal} columns={[
              {
                key: "pitch_name", label: "Pitch", render: (r) => (
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }} title={r.pitch_code}>
                    <span className="dot" style={{ background: pitchColor(r.pitch_code) }} />
                    {r.pitch_name}
                  </span>),
              },
              {
                key: "usage_pct", label: "Usage", num: true, render: (r) => (
                  <span className="row" style={{ gap: 8, justifyContent: "flex-end", flexWrap: "nowrap" }}>
                    <span style={{
                      width: 40, height: 6, borderRadius: 4, background: "#1a2c47", overflow: "hidden",
                      display: "inline-block",
                    }}>
                      <span style={{
                        display: "block", height: "100%", width: `${r.usage_pct}%`,
                        background: pitchColor(r.pitch_code), borderRadius: 4,
                      }} />
                    </span>
                    {r.usage_pct.toFixed(1)}%
                  </span>),
              },
              { key: "pitches", label: "#", num: true },
              { key: "avg_velo", label: "Velo", num: true, digits: 1 },
              { key: "avg_spin", label: "Spin", num: true },
              { key: "h_break_in", label: "H-brk", num: true, digits: 1 },
              { key: "v_break_in", label: "V-brk", num: true, digits: 1 },
              { key: "whiff_pct", label: "Whiff%", num: true, digits: 1 },
            ]} />}
        </Card>

        <Card kicker="Locations" title="Where the pitches crossed the plate"
          desc="Most recent 1,500 pitches; filter by type with the chips."
          timing={<Timing ms={locs.data?.ms} extra={`${locs.data?.rows.length ?? 0} rows`} />}
          tools={
            <div className="row" style={{ gap: 6 }}>
              <button className={`chip ${zoneCode === "" ? "on" : ""}`} onClick={() => setZoneCode("")}>All</button>
              {arsenal.map((a) => (
                <button key={a.pitch_code} className={`chip ${zoneCode === a.pitch_code ? "on" : ""}`}
                  onClick={() => setZoneCode(a.pitch_code)}>
                  <span className="dot" style={{ background: pitchColor(a.pitch_code) }} />{a.pitch_code}
                </button>
              ))}
            </div>
          }>
          <div className={locs.loading ? "loading-veil" : ""}>
            <StrikeZone points={locs.data?.rows ?? []} height={400} />
          </div>
        </Card>
      </div>

      <div className="grid-2">
        <Card kicker="Q3 · workload query" title="Velocity by inning"
          desc="Average velocity of one pitch type in each inning: does the pitcher lose zip as the game goes on?"
          timing={<Timing ms={velo.data?.ms} />}
          tools={
            <label className="field">Pitch type
              <select value={veloCode} onChange={(e) => setVeloCode(e.target.value)}>
                {arsenal.map((a) => <option key={a.pitch_code} value={a.pitch_code}>{a.pitch_name}</option>)}
              </select>
            </label>
          }>
          <ErrorBox error={velo.error} />
          <VeloChart rows={velo.data?.rows ?? []} color={pitchColor(veloCode)} />
          {velo.data && (
            <DataTable rows={velo.data.rows} maxHeight={200} columns={[
              { key: "inning", num: true, raw: true }, { key: "pitches", num: true }, { key: "games", num: true },
              { key: "avg_velo", num: true }, { key: "max_velo", num: true },
            ]} />
          )}
        </Card>

        <FastestPitches pid={pid} season={season} />
      </div>
    </div>
  );
}

function VeloChart({ rows, color }: { rows: Row[]; color: string }) {
  if (!rows.length) return <div className="empty">No pitches of this type.</div>;
  const lo = Math.floor(Math.min(...rows.map((r) => r.avg_velo)) - 0.5);
  const hi = Math.ceil(Math.max(...rows.map((r) => r.avg_velo)) + 0.5);
  return (
    <div style={{ height: 220, marginBottom: 12 }}>
      <ResponsiveContainer>
        <LineChart data={rows} margin={{ top: 8, right: 16, bottom: 4, left: -8 }}>
          <CartesianGrid stroke="#1f3454" strokeDasharray="2 6" vertical={false} />
          <XAxis dataKey="inning" stroke="#2c4a73" tickLine={false}
            label={{ value: "inning", position: "insideBottomRight", offset: -2, fill: "#5f7395", fontSize: 11 }} />
          <YAxis domain={[lo, hi]} stroke="#2c4a73" tickLine={false} width={44} unit="" />
          <Tooltip content={<ChartTip unit=" mph" />} cursor={{ stroke: "#2c4a73" }} />
          <Line dataKey="avg_velo" name="avg velo" stroke={color} strokeWidth={2}
            dot={{ r: 4, fill: color, stroke: "#0f1c31", strokeWidth: 2 }} activeDot={{ r: 6 }} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

function FastestPitches({ pid, season }: { pid: number; season: number }) {
  const [start, setStart] = useState(`${season}-03-01`);
  const [end, setEnd] = useState(`${season}-11-30`);
  const [limit, setLimit] = useState(15);
  useEffect(() => { setStart(`${season}-03-01`); setEnd(`${season}-11-30`); }, [season]);
  const q = useLoad(() => runQuery("q02", { pitcher_id: pid, start, end, limit }), [pid, start, end, limit]);
  const rows = useMemo(() => q.data?.rows ?? [], [q.data]);
  return (
    <Card kicker="Q2 · workload query" title="Fastest pitches in a date range"
      desc="Equality on pitcher, range on date, sort on speed — the query behind Experiments 2 and 3."
      timing={<Timing ms={q.data?.ms} extra={q.data ? `${q.data.rows_read.toLocaleString()} rows read` : ""} />}
      tools={<>
        <label className="field">From<input type="date" value={start} onChange={(e) => setStart(e.target.value)} /></label>
        <label className="field">To<input type="date" value={end} onChange={(e) => setEnd(e.target.value)} /></label>
        <label className="field">Top N<input type="number" min={1} max={200} value={limit}
          onChange={(e) => setLimit(Math.max(1, +e.target.value || 1))} /></label>
        {q.loading && <Spinner />}
      </>}>
      <ErrorBox error={q.error} />
      <DataTable rows={rows} rank maxHeight={380} columns={[
        { key: "game_date", label: "Date" },
        { key: "release_speed", label: "MPH", num: true, render: (r) => <b className="mono" style={{ color: "var(--gold)" }}>{r.release_speed.toFixed(1)}</b> },
        { key: "game_pk", label: "Game", num: true, render: (r) => <a href={`#box`} onClick={() => sessionStorage.setItem("box-game", JSON.stringify({ day: r.game_date, game_pk: r.game_pk }))}>{r.game_pk}</a> },
        { key: "at_bat_number", label: "AB", num: true, raw: true },
        { key: "pitch_number", label: "Pitch", num: true },
      ]} />
    </Card>
  );
}
