import { createContext, useContext, useEffect, useState } from "react";
import { api } from "./api";
import { Baseball, ErrorBox } from "./ui";
import Scouting from "./pages/Scouting";
import Leaders from "./pages/Leaders";
import Trends from "./pages/Trends";
import BoxScore from "./pages/BoxScore";
import QueryLab from "./pages/QueryLab";
import Compare from "./pages/Compare";

export interface Meta {
  seasons: number[];
  pitch_types: { pitch_code: string; pitch_name: string }[];
  teams: { team_code: string; team_name: string; league: string; division: string }[];
  dates: { first: string; last: string };
  counts: { pitches: number; at_bats: number; games: number; players: number };
}

const MetaCtx = createContext<Meta | null>(null);
export const useMeta = () => useContext(MetaCtx)!;

const PAGES = [
  { id: "scouting", label: "Scouting Report", el: Scouting },
  { id: "leaders", label: "Leaderboards", el: Leaders },
  { id: "trends", label: "League Trends", el: Trends },
  { id: "box", label: "Box Score", el: BoxScore },
  { id: "lab", label: "Query Lab", el: QueryLab },
  { id: "compare", label: "SQL vs Mongo", el: Compare },
];

const currentPage = () => {
  const id = window.location.hash.replace("#", "");
  return PAGES.some((p) => p.id === id) ? id : "scouting";
};

export default function App() {
  const [page, setPage] = useState(currentPage);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const onHash = () => setPage(currentPage());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  useEffect(() => {
    api.get<Meta>("/meta").then(setMeta).catch((e) => setError(
      `Could not reach the API (${e.message}). Is uvicorn running on :8000 and are the Docker databases up?`));
  }, []);

  const Page = PAGES.find((p) => p.id === page)!.el;
  const c = meta?.counts;

  return (
    <>
      <header className="scoreboard">
        <div className="scoreboard-inner">
          <div className="brand-row">
            <div className="brand">
              <Baseball size={42} />
              <div>
                <h1>Pitch <span>Lab</span></h1>
                <small>MLB Statcast · {meta ? `${meta.seasons[0]}–${meta.seasons.at(-1)}` : "…"} · MySQL + MongoDB</small>
              </div>
            </div>
            <div className="led-strip" aria-label="database row counts">
              {[["Pitches", c?.pitches], ["At-bats", c?.at_bats], ["Games", c?.games], ["Players", c?.players]]
                .map(([label, v]) => (
                  <div className="led" key={label as string}>
                    <b>{v === undefined ? "—" : (v as number).toLocaleString()}</b>
                    <i>{label}</i>
                  </div>
                ))}
            </div>
          </div>
          <nav className="tabs">
            {PAGES.map((p, i) => (
              <a key={p.id} href={`#${p.id}`} className={`tab ${p.id === page ? "active" : ""}`}
                style={{ textDecoration: "none" }}>
                <span className="inning">{i + 1}</span>{p.label}
              </a>
            ))}
          </nav>
        </div>
      </header>
      <main>
        {error && <ErrorBox error={error} />}
        {meta && (
          <MetaCtx.Provider value={meta}>
            <Page />
          </MetaCtx.Provider>
        )}
      </main>
    </>
  );
}
