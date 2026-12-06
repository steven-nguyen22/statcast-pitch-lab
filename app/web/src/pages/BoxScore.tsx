import { useEffect, useMemo, useState } from "react";
import { api, Row } from "../api";
import { useMeta } from "../App";
import { Card, ErrorBox, Seg, Spinner, Timing, pitchColor, useLoad } from "../ui";

const DEFAULT_DAY = "2026-06-26";

/** Ball / strike / in-play from the Statcast pitch description. */
const pitchKind = (d: string) =>
  d === "hit_into_play" ? "X"
    : /ball|pitchout|hit_by_pitch/.test(d) && !/foul/.test(d) ? "B"
      : "S";

const resultClass = (e?: string | null) =>
  !e ? "" : e === "home_run" ? "hr"
    : ["single", "double", "triple"].includes(e) ? "hit"
      : e.startsWith("strikeout") ? "k"
        : ["walk", "intent_walk", "hit_by_pitch"].includes(e) ? "bb" : "";

const pretty = (s?: string | null) => (s ?? "in progress").replace(/_/g, " ");

const shiftDay = (day: string, n: number) => {
  const d = new Date(day + "T12:00:00");
  d.setDate(d.getDate() + n);
  return d.toISOString().slice(0, 10);
};

export default function BoxScore() {
  const meta = useMeta();
  const linked = JSON.parse(sessionStorage.getItem("box-game") ?? "null");
  const [day, setDay] = useState<string>(linked?.day ?? DEFAULT_DAY);
  const [gamePk, setGamePk] = useState<number | null>(linked?.game_pk ?? null);
  const [source, setSource] = useState<"mysql" | "mongo">("mysql");
  useEffect(() => { sessionStorage.removeItem("box-game"); }, []);

  const games = useLoad(() => api.get(`/games?day=${day}`), [day]);
  useEffect(() => {
    const list: Row[] = games.data?.games ?? [];
    if (list.length && !list.some((g) => g.game_pk === gamePk)) setGamePk(list[0].game_pk);
  }, [games.data]);

  const detail = useLoad(
    () => gamePk ? api.get(`/games/${gamePk}?source=${source}`) : Promise.resolve(null),
    [gamePk, source]);

  const game = (games.data?.games ?? []).find((g: Row) => g.game_pk === gamePk);

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h2>Box Score</h2>
          <p>Pick a date, then a game, to see every plate appearance pitch by pitch. Flip the source to read the same
            game from MySQL (a five-table join, re-nested in the API) or MongoDB (one document per at-bat).</p>
        </div>
        <div className="spacer" />
        <button className="btn ghost small" onClick={() => setDay(shiftDay(day, -1))}>◀ Prev</button>
        <label className="field">Date
          <input type="date" value={day} min={meta.dates.first} max={meta.dates.last}
            onChange={(e) => e.target.value && setDay(e.target.value)} />
        </label>
        <button className="btn ghost small" onClick={() => setDay(shiftDay(day, 1))}>Next ▶</button>
      </div>

      <Card kicker={day} title={`${games.data?.games.length ?? 0} games`}
        timing={<Timing ms={games.data?.ms} />}>
        <ErrorBox error={games.error} />
        {games.data && games.data.games.length === 0 &&
          <div className="empty">No regular-season games on {day}. Try another date (season runs late March – September).</div>}
        <div className="games">
          {(games.data?.games ?? []).map((g: Row) => {
            const awayWon = g.final_away_score > g.final_home_score;
            return (
              <button key={g.game_pk} className={`game-tile ${g.game_pk === gamePk ? "on" : ""}`}
                onClick={() => setGamePk(g.game_pk)}>
                <div className={`line ${awayWon ? "" : "lost"}`}>
                  <span className="team" title={g.away_name}>{g.away_team}</span>
                  <span className="score">{g.final_away_score}</span>
                </div>
                <div className={`line ${awayWon ? "lost" : ""}`}>
                  <span className="team" title={g.home_name}>@ {g.home_team}</span>
                  <span className="score">{g.final_home_score}</span>
                </div>
              </button>
            );
          })}
        </div>
      </Card>

      {gamePk && (
        <Card kicker={`game ${gamePk}`}
          title={game ? `${game.away_name} at ${game.home_name}` : "Play by play"}
          desc={detail.data?.detail}
          timing={<Timing ms={detail.data?.ms} src={source === "mysql" ? "MySQL" : "MongoDB"} />}
          tools={<>
            <Seg value={source} onChange={setSource}
              options={[{ value: "mysql", label: "MySQL · join" }, { value: "mongo", label: "MongoDB · documents" }]} />
            {detail.loading && <Spinner />}
            <span className="note" style={{ marginLeft: "auto" }}>
              <span className="p B">B</span> ball &nbsp;<span className="p S">S</span> strike/foul &nbsp;
              <span className="p X">X</span> in play
            </span>
          </>}>
          <ErrorBox error={detail.error} />
          {detail.data && <PlayByPlay atBats={detail.data.at_bats} game={game} />}
        </Card>
      )}
    </div>
  );
}

function PlayByPlay({ atBats, game }: { atBats: Row[]; game?: Row }) {
  const halves = useMemo(() => {
    const out: { key: string; inning: number; top: boolean; abs: Row[] }[] = [];
    for (const ab of atBats) {
      const key = `${ab.inning}-${ab.inning_topbot}`;
      if (out.at(-1)?.key !== key) out.push({ key, inning: ab.inning, top: ab.inning_topbot === "Top", abs: [] });
      out.at(-1)!.abs.push(ab);
    }
    return out;
  }, [atBats]);

  return (
    <div>
      {halves.map((h) => (
        <div className="half" key={h.key}>
          <h4>
            <span className="badge">{h.top ? "▲ Top" : "▼ Bot"} {h.inning}</span>
            {game && <span>{h.top ? game.away_name : game.home_name} batting</span>}
          </h4>
          {h.abs.map((ab) => (
            <div className="pa" key={ab.at_bat_number}>
              <div className="who">
                <b>{ab.batter.name}</b> <span className="dim">({ab.batter.stand ?? ab.batter.bats})</span>
                <small>vs {ab.pitcher.name} · {ab.outs_when_up} out · AB #{ab.at_bat_number}</small>
              </div>
              <span className={`result ${resultClass(ab.events)}`}>{pretty(ab.events)}</span>
              <div className="pitches">
                {ab.pitches.map((p: Row) => (
                  <span key={p.pitch_number} className={`p ${pitchKind(p.description ?? "")}`}
                    title={`${p.balls}-${p.strikes} · ${pretty(p.description)}${p.launch_speed ? ` · EV ${p.launch_speed}` : ""}`}>
                    <span className="dot" style={{ background: pitchColor(p.pitch_code), width: 7, height: 7 }} />
                    {p.pitch_code ?? "??"} {p.release_speed?.toFixed?.(0) ?? ""}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}
