import { useEffect, useState } from "react";
import { api, Row } from "../api";
import { Card, DataTable, ErrorBox, Player, PlayerSearch, Seg, Spinner, Timing, autoColumns, useLoad } from "../ui";

/** Syntax-highlighted JSON for the Mongo document. */
function Json({ value }: { value: any }) {
  const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;");
  const html = esc(JSON.stringify(value, null, 2))
    .replace(/("(?:[^"\\]|\\.)*")(\s*:)/g, '<span class="k">$1</span>$2')
    .replace(/(:\s*)("(?:[^"\\]|\\.)*")/g, '$1<span class="s">$2</span>')
    .replace(/(:\s*|^\s*)(-?\d+(?:\.\d+)?)(,?)$/gm, '$1<span class="n">$2</span>$3');
  return <div className="json" dangerouslySetInnerHTML={{ __html: html }} />;
}

export default function Compare() {
  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h2>SQL vs Mongo</h2>
          <p>The same data in two shapes: six normalized MySQL tables, and one MongoDB document per at-bat with its
            pitches embedded. See the shape, race the two systems, and update a player in both.</p>
        </div>
      </div>
      <AtBat />
      <Race />
      <Rename />
    </div>
  );
}

function AtBat() {
  const [key, setKey] = useState<{ game_pk: number; at_bat_number: number }>({ game_pk: 823773, at_bat_number: 1 });
  const d = useLoad<any>(() => api.get(`/atbat/${key.game_pk}/${key.at_bat_number}`), [key.game_pk, key.at_bat_number]);
  const random = async () => setKey(await api.get("/atbat-random"));
  const sql = d.data?.sql;
  const doc = d.data?.mongo.document;
  return (
    <Card kicker="One plate appearance" title="Rows vs a document"
      desc={doc ? `${doc.batter.name} vs ${doc.pitcher.name} · ${doc.game.date} · inning ${doc.inning} · ${(doc.events ?? "").replace(/_/g, " ")}` : ""}
      tools={<>
        <label className="field">game_pk<input type="number" style={{ width: 120 }} value={key.game_pk}
          onChange={(e) => setKey({ ...key, game_pk: +e.target.value })} /></label>
        <label className="field">at-bat #<input type="number" style={{ width: 80 }} min={1} value={key.at_bat_number}
          onChange={(e) => setKey({ ...key, at_bat_number: +e.target.value })} /></label>
        <button className="btn ghost small" onClick={random}>🎲 Random at-bat</button>
        {d.loading && <Spinner />}
      </>}>
      <ErrorBox error={d.error} />
      {sql && doc && (
        <div className="grid-2">
          <div>
            <div className="row" style={{ marginBottom: 8 }}>
              <span className="kicker" style={{ margin: 0 }}>MySQL</span>
              <span className="note">{sql.rows.length} rows × {sql.columns.length} columns · at_bat ⋈ game ⋈ player ⋈ player ⋈ pitch</span>
              <span style={{ marginLeft: "auto" }}><Timing ms={sql.ms} /></span>
            </div>
            <DataTable rows={sql.rows} columns={autoColumns(sql.columns, sql.rows)} maxHeight={430} />
            <p className="note">At-bat, game and player values repeat on every pitch row — that is the join's output.</p>
          </div>
          <div>
            <div className="row" style={{ marginBottom: 8 }}>
              <span className="kicker" style={{ margin: 0 }}>MongoDB</span>
              <span className="note">1 document · {doc.pitches.length} embedded pitches</span>
              <span style={{ marginLeft: "auto" }}><Timing ms={d.data.mongo.ms} src="MongoDB" /></span>
            </div>
            <Json value={doc} />
            <p className="note">Game and player fields are copied into the document — no join at read time.</p>
          </div>
        </div>
      )}
    </Card>
  );
}

const RACES = [
  { value: "q04", label: "Q4 whiff by type" },
  { value: "q05", label: "Q5 platoon" },
  { value: "q02", label: "Q2 fastest pitches" },
];
const RACE_NOTES: Record<string, string> = {
  q04: "Pitch-level aggregate over 2.1 M pitches. Mongo must $unwind every embedded pitch; MySQL can be rewritten to group pitch first and join the 18-row lookup after.",
  q05: "At-bat-level aggregate. MySQL joins player twice; the documents already carry both hands.",
  q02: "Selective lookup: one pitcher, one date range, top 20 by speed. Race with no indexes (both scan), then switch on an index in each system and race again.",
};

function Race() {
  const [c, setC] = useState("q04");
  const [res, setRes] = useState<Row | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const go = async () => {
    setBusy(true); setError(null); setRes(null);
    try { setRes(await api.post(`/race/${c}`)); } catch (e: any) { setError(e.message); }
    setBusy(false);
  };
  const max = Math.max(...(res?.lanes ?? []).map((l: Row) => l.ms), 1);
  const best = Math.min(...(res?.lanes ?? []).map((l: Row) => l.ms));
  return (
    <Card kicker="Head to head" title="Race the two systems"
      desc={RACE_NOTES[c]}
      tools={<>
        <Seg value={c} onChange={(v) => { setC(v); setRes(null); }} options={RACES} />
        <button className="btn" onClick={go} disabled={busy}>{busy ? <Spinner /> : "⚾"} Play ball</button>
      </>}>
      <ErrorBox error={error} />
      {c === "q02" && <Q2Indexes onChange={() => setRes(null)} />}
      {busy && <div className="note">Running each version once, back to back… (full-table cases take a few seconds)</div>}
      {res && (
        <>
          {res.lanes.map((l: Row) => (
            <div className="lane" key={l.label}>
              <span>{l.label}</span>
              <div className="bar-bg">
                <div className="bar" style={{
                  width: `${Math.max(1.5, (100 * l.ms) / max)}%`,
                  background: l.label.startsWith("MongoDB") ? "#46a66a" : "#3f95d6",
                }} />
              </div>
              <span className="ms">{l.ms.toLocaleString()} ms {l.ms === best ? "🏆" : ""}</span>
            </div>
          ))}
          <p className="note">
            <span className="dot" style={{ background: "#3f95d6" }} /> MySQL &nbsp;
            <span className="dot" style={{ background: "#46a66a" }} /> MongoDB · single warm run each; timings vary ±10%.
            The result set ({res.result.length} rows) is shown below.
          </p>
          <DataTable rows={res.result} columns={autoColumns(Object.keys(res.result[0] ?? {}), res.result)} maxHeight={260} />
        </>
      )}
    </Card>
  );
}

function Rename() {
  const [role, setRole] = useState<"pitcher" | "batter">("batter");
  const [player, setPlayer] = useState<Player | null>(null);
  const [name, setName] = useState("");
  const [res, setRes] = useState<Row | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [original, setOriginal] = useState<string | null>(null);

  const save = async (newName: string) => {
    if (!player) return;
    setBusy(true); setError(null);
    try {
      const r = await api.put(`/players/${player.player_id}`, { full_name: newName });
      setRes(r);
      setPlayer({ ...player, full_name: r.new_name });
      if (original === null) setOriginal(r.old_name);
      if (newName === original) setOriginal(null);
    } catch (e: any) { setError(e.message); }
    setBusy(false);
  };

  return (
    <Card kicker="Update" title="Correct a player's name in both databases"
      desc="An UPDATE in MySQL touches one row in player. In MongoDB the name is embedded in every at-bat document the player appears in, so the same correction rewrites hundreds of documents."
      tools={<>
        <Seg value={role} onChange={setRole} options={[{ value: "batter", label: "Batters" }, { value: "pitcher", label: "Pitchers" }]} />
        <PlayerSearch role={role} onSelect={(p) => { setPlayer(p); setName(p.full_name); setRes(null); setOriginal(null); }} />
      </>}>
      <ErrorBox error={error} />
      {!player && <div className="empty">Search for a player above to edit their name.</div>}
      {player && (
        <div className="stack" style={{ gap: 14 }}>
          <div className="card-tools" style={{ margin: 0 }}>
            <label className="field">player_id<input value={player.player_id} disabled style={{ width: 110 }} /></label>
            <label className="field" style={{ flex: 1, maxWidth: 360 }}>full_name
              <input value={name} onChange={(e) => setName(e.target.value)} />
            </label>
            <button className="btn" disabled={busy || name.trim().length < 2 || name === player.full_name}
              onClick={() => save(name)}>{busy ? <Spinner /> : null} Save to both</button>
            {original !== null && original !== player.full_name && (
              <button className="btn ghost" disabled={busy} onClick={() => { setName(original); save(original); }}>
                ↺ Revert to “{original}”
              </button>
            )}
          </div>
          {res && (
            <div className="grid-2">
              <div className="tile">
                <div className="row"><span className="kicker" style={{ margin: 0 }}>MySQL</span>
                  <span style={{ marginLeft: "auto" }}><Timing ms={res.mysql.ms} /></span></div>
                <b>{res.mysql.rows_changed} row</b>
                <i>UPDATE player SET full_name = … WHERE player_id = {res.player_id}</i>
              </div>
              <div className="tile">
                <div className="row"><span className="kicker" style={{ margin: 0 }}>MongoDB</span>
                  <span style={{ marginLeft: "auto" }}><Timing ms={res.mongo.ms} src="MongoDB" /></span></div>
                <b className="gold">{res.mongo.documents_changed.toLocaleString()} documents</b>
                <i>updateMany on pitcher.id and batter.id · {res.mongo.note}</i>
              </div>
            </div>
          )}
          {res && <Verify pid={player.player_id} role={role} name={player.full_name} />}
        </div>
      )}
    </Card>
  );
}

/** Read the name back from MySQL to show the write landed. */
function Verify({ pid, role, name }: { pid: number; role: string; name: string }) {
  const [hit, setHit] = useState<Row | null>(null);
  useEffect(() => {
    api.get<Row[]>(`/players?role=${role}&q=${encodeURIComponent(name)}`)
      .then((rows) => setHit(rows.find((r) => r.player_id === pid) ?? null));
  }, [pid, role, name]);
  return (
    <p className="note">
      Read back from MySQL: {hit ? <span className="badge ok">✓ {hit.full_name} · {hit.plate_appearances} PA</span>
        : <Spinner />} — the box score and leaderboards now show this name too.
    </p>
  );
}

/** The two Q2 indexes from the Section 6 comparison, one per system. */
function Q2Indexes({ onChange }: { onChange: () => void }) {
  const [idx, setIdx] = useState<Row | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { api.get("/indexes").then(setIdx).catch((e) => setError(e.message)); }, []);
  const sql = idx?.presets?.find((p: Row) => p.name === "x_pitcher_speed");
  const mg = idx?.mongo?.find((p: Row) => p.name === "x_pitcher_date");
  const flip = async (kind: "sql" | "mongo", on: boolean) => {
    setBusy(kind); setError(null);
    const path = kind === "sql" ? "/indexes/x_pitcher_speed" : "/mongo-indexes/x_pitcher_date";
    try { setIdx(on ? await api.del(path) : await api.post(path)); onChange(); }
    catch (e: any) { setError(e.message); }
    setBusy(null);
  };
  const Toggle = ({ kind, on, label, sub }: { kind: "sql" | "mongo"; on: boolean; label: string; sub: string }) => (
    <div className={`idx-row ${on ? "on" : ""}`} style={{ flex: 1, minWidth: 280 }}>
      <label className="switch">
        <input type="checkbox" aria-label={label} checked={on} disabled={!!busy} onChange={() => flip(kind, on)} />
        <span />
      </label>
      <div><code>{label}</code><br /><small>{sub}</small></div>
      <small>{busy === kind ? <Spinner /> : on ? "on" : "off"}</small>
    </div>
  );
  return (
    <div className="row" style={{ marginBottom: 12, alignItems: "stretch" }}>
      <ErrorBox error={error} />
      {idx && <>
        <Toggle kind="sql" on={!!sql?.active} label="pitch(pitcher_id, release_speed)"
          sub={`MySQL x_pitcher_speed${sql?.size_mb ? ` · ${sql.size_mb} MB` : ""}`} />
        <Toggle kind="mongo" on={!!mg?.active} label={`at_bats{${mg?.keys}}`}
          sub="MongoDB x_pitcher_date (multikey)" />
      </>}
    </div>
  );
}
