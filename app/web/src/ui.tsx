import { ReactNode, useEffect, useRef, useState } from "react";
import { api, Row } from "./api";

// ------------------------------------------------------------------ pitch colours

export const PITCH_COLORS: Record<string, string> = {
  FF: "#e8504a", SI: "#f19244", FC: "#c25e43",
  SL: "#f0c75e", ST: "#d9a531", SV: "#c7b75c",
  CU: "#5fb0ee", KC: "#6f8cf0", CS: "#93c3e6",
  CH: "#46c07f", FS: "#2fa79a", FO: "#6fd8a8", SC: "#9be7b0",
  KN: "#b9a3e3", EP: "#d6bce0", FA: "#9aa8b8", PO: "#6f7b8a", UN: "#6f7b8a",
};
export const pitchColor = (code?: string | null) => PITCH_COLORS[code ?? ""] ?? "#8796ab";

export const fmt = (v: any, digits?: number) => {
  if (v === null || v === undefined) return "—";
  if (typeof v === "number") {
    if (digits !== undefined) return v.toFixed(digits);
    return Number.isInteger(v) ? v.toLocaleString() : String(v);
  }
  return String(v);
};

// ------------------------------------------------------------------ icons

export const Baseball = ({ size = 40 }: { size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden>
    <defs>
      <radialGradient id="ball" cx="38%" cy="32%" r="70%">
        <stop offset="0" stopColor="#ffffff" />
        <stop offset="1" stopColor="#d9d2c0" />
      </radialGradient>
    </defs>
    <circle cx="32" cy="32" r="29" fill="url(#ball)" />
    <path d="M14 11c9 9 9 33 0 42M50 11c-9 9-9 33 0 42" fill="none" stroke="#d6283a" strokeWidth="2.2" />
    {[16, 22, 28, 34, 40, 46].map((y, i) => (
      <g key={i} stroke="#d6283a" strokeWidth="1.6" strokeLinecap="round">
        <path d={`M${17 + Math.abs(31 - y) * 0.12} ${y}l4 -2`} />
        <path d={`M${47 - Math.abs(31 - y) * 0.12} ${y}l-4 -2`} />
      </g>
    ))}
  </svg>
);

const Clock = () => (
  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" aria-hidden>
    <circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" />
  </svg>
);

// ------------------------------------------------------------------ building blocks

export function Card(props: {
  kicker?: string; title: string; desc?: ReactNode; timing?: ReactNode; tools?: ReactNode;
  children: ReactNode; className?: string;
}) {
  return (
    <section className={`card ${props.className ?? ""}`}>
      <div className="card-head">
        <div className="titles">
          {props.kicker && <div className="kicker">{props.kicker}</div>}
          <h3>{props.title}</h3>
          {props.desc && <p>{props.desc}</p>}
        </div>
        {props.timing}
      </div>
      {props.tools && <div className="card-tools">{props.tools}</div>}
      {props.children}
    </section>
  );
}

export const Timing = ({ ms, src = "MySQL", extra }: { ms?: number | null; src?: string; extra?: string }) =>
  ms === undefined || ms === null ? null : (
    <span className="timing" title="measured by the API server around the database call">
      <Clock /> {ms < 10 ? ms.toFixed(2) : ms.toLocaleString(undefined, { maximumFractionDigits: 1 })} ms
      <span className="src">{src}{extra ? ` · ${extra}` : ""}</span>
    </span>
  );

export const Spinner = () => <span className="spin" aria-label="loading" />;

export const ErrorBox = ({ error }: { error: string | null }) =>
  error ? <div className="error">{error}</div> : null;

export function Tile({ label, value, gold }: { label: string; value: ReactNode; gold?: boolean }) {
  return (
    <div className="tile">
      <b className={gold ? "gold" : ""}>{value}</b>
      <i>{label}</i>
    </div>
  );
}

export function Seg<T extends string | number>({ value, options, onChange }: {
  value: T; options: { value: T; label: string }[]; onChange: (v: T) => void;
}) {
  return (
    <div className="seg">
      {options.map((o) => (
        <button key={String(o.value)} className={o.value === value ? "on" : ""} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

// ------------------------------------------------------------------ table

export interface Col {
  key: string; label?: string; num?: boolean; digits?: number; raw?: boolean;
  render?: (row: Row) => ReactNode;
}

export function DataTable({ columns, rows, rank, maxHeight }: {
  columns: Col[]; rows: Row[]; rank?: boolean; maxHeight?: number;
}) {
  if (!rows.length) return <div className="empty">No rows.</div>;
  return (
    <div className="table-wrap" style={maxHeight ? { maxHeight } : undefined}>
      <table>
        <thead>
          <tr>
            {rank && <th>#</th>}
            {columns.map((c) => <th key={c.key} className={c.num ? "num" : ""}>{c.label ?? c.key}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {rank && <td className="rank">{i + 1}</td>}
              {columns.map((c) => (
                <td key={c.key} className={c.num ? "num" : ""}>
                  {c.render ? c.render(r) : c.raw ? (r[c.key] ?? "—") : fmt(r[c.key], c.digits)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Columns inferred from a result set: numbers right-aligned. */
export const autoColumns = (cols: string[], rows: Row[]): Col[] =>
  cols.map((k) => ({
    key: k,
    num: rows.some((r) => typeof r[k] === "number"),
    raw: ID_LIKE.test(k),   // identifiers and years: no thousands separator
  }));
const ID_LIKE = /(_id|_pk|_number|^season|^game_year|^month|^inning)$/;

// ------------------------------------------------------------------ player search

export interface Player { player_id: number; full_name: string; bats?: string; throws?: string; plate_appearances?: number }

export function PlayerSearch({ role = "pitcher", placeholder, onSelect }: {
  role?: "pitcher" | "batter"; placeholder?: string; onSelect: (p: Player) => void;
}) {
  const [q, setQ] = useState("");
  const [items, setItems] = useState<Player[]>([]);
  const [open, setOpen] = useState(false);
  const [hl, setHl] = useState(0);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (q.trim().length < 2) { setItems([]); return; }
    const t = setTimeout(() => {
      api.get<Player[]>(`/players?role=${role}&q=${encodeURIComponent(q)}`)
        .then((r) => { setItems(r); setHl(0); setOpen(true); })
        .catch(() => setItems([]));
    }, 180);
    return () => clearTimeout(t);
  }, [q, role]);

  useEffect(() => {
    const close = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  const pick = (p: Player) => { onSelect(p); setQ(""); setOpen(false); };

  return (
    <div className="search" ref={box}>
      <svg className="icon" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2">
        <circle cx="11" cy="11" r="7" /><path d="m20 20-4-4" />
      </svg>
      <input
        value={q}
        placeholder={placeholder ?? `Search ${role}s by name…`}
        onChange={(e) => setQ(e.target.value)}
        onFocus={() => items.length && setOpen(true)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") setHl((h) => Math.min(h + 1, items.length - 1));
          if (e.key === "ArrowUp") setHl((h) => Math.max(h - 1, 0));
          if (e.key === "Enter" && items[hl]) pick(items[hl]);
          if (e.key === "Escape") setOpen(false);
        }}
      />
      {open && items.length > 0 && (
        <div className="search-menu">
          {items.map((p, i) => (
            <button key={p.player_id} className={i === hl ? "hl" : ""} onMouseEnter={() => setHl(i)} onClick={() => pick(p)}>
              <span>{p.full_name}</span>
              <span className="dim">{role === "pitcher" ? p.throws && `${p.throws}HP` : p.bats && `bats ${p.bats}`}</span>
              <small>{p.plate_appearances?.toLocaleString()} PA</small>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ strike zone

/** Catcher's view.  plate_x / plate_z in feet; zone ≈ ±0.83 ft × 1.5–3.5 ft. */
export function StrikeZone({ points, height = 380 }: { points: Row[]; height?: number }) {
  const W = 300, H = 380;
  const sx = (x: number) => W / 2 + x * 72;
  const sz = (z: number) => H - 40 - z * 72;
  const zone = { x0: sx(-0.83), x1: sx(0.83), z0: sz(3.5), z1: sz(1.5) };
  const third = (zone.x1 - zone.x0) / 3, thirdZ = (zone.z1 - zone.z0) / 3;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", maxHeight: height }} role="img"
      aria-label="Pitch locations, catcher's view">
      <defs>
        <radialGradient id="dirt" cx="50%" cy="100%" r="80%">
          <stop offset="0" stopColor="rgba(224,138,79,0.20)" />
          <stop offset="1" stopColor="rgba(224,138,79,0)" />
        </radialGradient>
      </defs>
      <rect x="0" y="0" width={W} height={H} fill="url(#dirt)" rx="12" />
      {/* zone */}
      <rect x={zone.x0} y={zone.z0} width={zone.x1 - zone.x0} height={zone.z1 - zone.z0}
        fill="rgba(243,239,228,0.03)" stroke="rgba(243,239,228,0.75)" strokeWidth="1.6" />
      {[1, 2].map((i) => (
        <g key={i} stroke="rgba(243,239,228,0.18)" strokeDasharray="3 4">
          <line x1={zone.x0 + i * third} x2={zone.x0 + i * third} y1={zone.z0} y2={zone.z1} />
          <line y1={zone.z0 + i * thirdZ} y2={zone.z0 + i * thirdZ} x1={zone.x0} x2={zone.x1} />
        </g>
      ))}
      {/* home plate */}
      <path d={`M${sx(-0.71)} ${H - 30} h${0.71 * 2 * 72} l-14 9 l-${0.71 * 72 - 14} 9 l-${0.71 * 72 - 14} -9 z`}
        fill="rgba(243,239,228,0.85)" />
      {points.map((p, i) => (
        <circle key={i} cx={sx(p.plate_x)} cy={sz(p.plate_z)} r="3.8"
          fill={pitchColor(p.pitch_code)} fillOpacity="0.55" stroke="rgba(0,0,0,0.35)" strokeWidth="0.6">
          <title>{`${p.pitch_code} ${p.release_speed ?? ""} mph · ${p.description}`}</title>
        </circle>
      ))}
      <text x={W - 10} y="18" textAnchor="end" fill="var(--dim)" fontSize="10" fontFamily="var(--display)"
        letterSpacing="2">CATCHER'S VIEW</text>
    </svg>
  );
}

// ------------------------------------------------------------------ plan + SQL

export function PlanTree({ text }: { text: string }) {
  const html = text
    .replace(/&/g, "&amp;").replace(/</g, "&lt;")
    .replace(/(Table scan on \S+)/g, '<span class="scan">$1</span>')
    .replace(/((?:Covering index|Index) (?:lookup|range scan|scan) on \S+ using \S+(?: \(reverse\))?|Single-row (?:covering )?index lookup on \S+ using \S+)/g,
      '<span class="idx">$1</span>')
    .replace(/(Sort(?: with limit)?:)/g, '<span class="sort">$1</span>')
    .replace(/(Inner hash join|Hash\b)/g, '<span class="hash">$1</span>')
    .replace(/(\(actual time=[^)]*\))/g, '<span class="time">$1</span>');
  return <div className="plan" dangerouslySetInnerHTML={{ __html: html }} />;
}

const KW = /\b(SELECT|FROM|JOIN|ON|WHERE|AND|OR|GROUP BY|ORDER BY|HAVING|LIMIT|AS|IN|IS|NOT|NULL|BETWEEN|DESC|ASC|COUNT|SUM|AVG|MAX|MIN|ROUND|CASE|WHEN|THEN|ELSE|END|IF|DISTINCT|NULLIF|CONCAT|YEAR|MONTH)\b/g;
export function SqlBlock({ sql }: { sql: string }) {
  const html = sql.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(KW, '<span class="kw">$1</span>');
  return <div className="sql" dangerouslySetInnerHTML={{ __html: html }} />;
}

/** Badges summarizing an EXPLAIN ANALYZE plan. */
export function PlanBadges({ f }: { f?: Row }) {
  if (!f) return null;
  return (
    <div className="row" style={{ gap: 6 }}>
      {f.table_scans?.length ? <span className="badge scan">full scan: {f.table_scans.join(", ")}</span> : null}
      {f.index_access?.filter((i: string) => i !== "temporary").map((i: string) =>
        <span key={i} className="badge index">index: {i}</span>)}
      {f.filesort && <span className="badge sort">sort</span>}
      {f.hash_join && <span className="badge hash">hash join</span>}
      {f.temp_table && <span className="badge">temp table</span>}
    </div>
  );
}

// ------------------------------------------------------------------ chart tooltip

export const ChartTip = ({ active, payload, label, unit = "" }: any) =>
  active && payload?.length ? (
    <div className="tt">
      <b>{label}</b>
      {payload.map((p: any) => (
        <div key={p.dataKey} style={{ color: p.color ?? p.fill }}>
          {p.name}: {typeof p.value === "number" ? p.value.toLocaleString() : p.value}{unit}
        </div>
      ))}
    </div>
  ) : null;

/** Small hook: run an async loader whenever deps change; tracks loading/error. */
export function useLoad<T>(fn: () => Promise<T>, deps: any[]) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [nonce, setNonce] = useState(0);
  useEffect(() => {
    let live = true;
    setLoading(true); setError(null);
    fn().then((d) => live && setData(d))
      .catch((e) => live && setError(String(e.message ?? e)))
      .finally(() => live && setLoading(false));
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, nonce]);
  return { data, loading, error, reload: () => setNonce((n) => n + 1) };
}
