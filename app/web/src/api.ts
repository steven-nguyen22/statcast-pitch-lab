// Thin client for the FastAPI server (proxied at /api by Vite).

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch { /* not JSON */ }
    throw new Error(`${res.status}: ${detail}`);
  }
  return res.json();
}

export const api = {
  get: <T = any>(path: string) => call<T>("GET", path),
  post: <T = any>(path: string, body?: unknown) => call<T>("POST", path, body ?? {}),
  put: <T = any>(path: string, body: unknown) => call<T>("PUT", path, body),
  del: <T = any>(path: string) => call<T>("DELETE", path),
};

export type Row = Record<string, any>;

export interface RunResult {
  key: string;
  title: string;
  columns: string[];
  rows: Row[];
  ms: number;
  rows_read: number;
  sql: string;
  params: Row;
  indexes: string[];
  plan?: string;
  features?: {
    total_ms: number | null;
    table_scans: string[];
    index_access: string[];
    filesort: boolean;
    hash_join: boolean;
    temp_table: boolean;
  };
}

/** Run one of the workload queries (sql/queries/qNN.sql) with parameters. */
export const runQuery = (key: string, params: Row = {}, explain = false) =>
  api.post<RunResult>(`/run/${key}`, { params, explain });

export const seasonRange = (season: number) => ({
  season_start: `${season}-01-01`,
  season_end: `${season + 1}-01-01`,
});
