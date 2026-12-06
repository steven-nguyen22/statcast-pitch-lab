"""HTTP API for the web UI.  Every response is computed from MySQL / MongoDB.

    uvicorn api:app --app-dir app --port 8000

The UI never sends SQL.  It names a workload query (sql/queries/qNN.sql) or a
fixed endpoint and supplies parameters, which PyMySQL escapes as literals.
Index changes are limited to the x_* presets used in the experiments.
"""
import re
import sys
import time
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "bench"))
sys.path.insert(0, str(ROOT / "nosql"))
import config  # noqa: E402
import workload  # noqa: E402
from compare import (AB_SQL, Q4_GROUP_FIRST, Q4_PIPELINE, Q5_PIPELINE,  # noqa: E402
                     q2_pipeline)
from run_experiment import status  # noqa: E402

app = FastAPI(title="Statcast Pitch Lab")
mongo = MongoClient(config.MONGO_URI)[config.MONGO_DB]

# Index presets the Query Lab may create/drop (all from the experiments).
PRESETS = {
    "x_pitch_code":          ("pitch", "pitch_code"),
    "x_pitch_code_speed":    ("pitch", "pitch_code, release_speed"),
    "x_speed":               ("pitch", "release_speed"),
    "x_pitcher":             ("pitch", "pitcher_id"),
    "x_pitcher_date":        ("pitch", "pitcher_id, game_date"),
    "x_pitcher_date_speed":  ("pitch", "pitcher_id, game_date, release_speed"),
    "x_date_pitcher":        ("pitch", "game_date, pitcher_id"),
    "x_pitcher_speed":       ("pitch", "pitcher_id, release_speed"),
    "x_game_date":           ("game",  "game_date"),
}
# MongoDB counterpart used in the Q2 comparison (nosql/compare.py).
MONGO_PRESETS = {
    "x_pitcher_date": [("pitches.pitcher_id", 1), ("game.date", 1)],
}


def mongo_active():
    return sorted(set(mongo["at_bats"].index_information()) & set(MONGO_PRESETS))


# --------------------------------------------------------------------- helpers

@contextmanager
def db():
    conn = workload.connect()
    try:
        yield conn
    finally:
        conn.close()


def plain(v):
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (date, datetime)):
        return v.isoformat()[:10]
    return v


def query(conn, sql, args=None):
    """Run SQL; return (columns, rows as dicts, elapsed ms)."""
    t = time.perf_counter()
    with conn.cursor() as cur:
        cur.execute(sql, args)
        cols = [d[0] for d in cur.description] if cur.description else []
        rows = cur.fetchall() if cur.description else []
    ms = (time.perf_counter() - t) * 1000
    return cols, [{c: plain(v) for c, v in zip(cols, r)} for r in rows], round(ms, 1)


def season_range(season):
    return f"{season}-01-01", f"{season + 1}-01-01"


# --------------------------------------------------------------------- reference data

@app.get("/api/meta")
def meta():
    with db() as conn:
        _, seasons, _ = query(conn, "SELECT DISTINCT game_year AS season FROM game ORDER BY 1")
        _, types, _ = query(conn, "SELECT pitch_code, pitch_name FROM pitch_type ORDER BY pitch_code")
        _, teams, _ = query(conn, "SELECT team_code, team_name, league, division FROM team "
                                  "ORDER BY league, division, team_name")
        _, rng, _ = query(conn, "SELECT MIN(game_date) AS first, MAX(game_date) AS last FROM game")
        _, counts, _ = query(conn, """
            SELECT (SELECT COUNT(*) FROM pitch)  AS pitches,
                   (SELECT COUNT(*) FROM at_bat) AS at_bats,
                   (SELECT COUNT(*) FROM game)   AS games,
                   (SELECT COUNT(*) FROM player) AS players""")
    return {"seasons": [s["season"] for s in seasons], "pitch_types": types,
            "teams": teams, "dates": rng[0], "counts": counts[0]}


@app.get("/api/players")
def players(q: str = "", role: str = "pitcher", limit: int = 12):
    """Name search.  Activity counts use the at_bat FK indexes, so no pitch scan."""
    if len(q.strip()) < 2:
        return []
    col = "pitcher_id" if role == "pitcher" else "batter_id"
    with db() as conn:
        _, rows, _ = query(conn, f"""
            SELECT pl.player_id, pl.full_name, pl.bats, pl.throws,
                   (SELECT COUNT(*) FROM at_bat a WHERE a.{col} = pl.player_id) AS plate_appearances
            FROM player pl
            WHERE pl.full_name LIKE %s
            HAVING plate_appearances > 0
            ORDER BY plate_appearances DESC
            LIMIT %s""", (f"%{q.strip()}%", min(limit, 50)))
    return rows


# --------------------------------------------------------------------- workload queries

@app.get("/api/queries")
def list_queries():
    return [{"key": q.key, "title": q.title, "question": q.question, "exercises": q.exercises,
             "selectivity": q.selectivity, "params": q.params} for q in workload.load_all()]


class RunRequest(BaseModel):
    params: dict = Field(default_factory=dict)
    explain: bool = False


@app.post("/api/run/{key}")
def run_query(key: str, req: RunRequest):
    if not re.fullmatch(r"q\d\d", key) or not (workload.QUERY_DIR / f"{key}.sql").exists():
        raise HTTPException(404, f"no query {key}")
    q = workload.load(key)
    params = dict(q.params)
    for k, v in req.params.items():
        if k not in params:
            raise HTTPException(400, f"{key} has no parameter {k}")
        try:
            params[k] = int(v) if isinstance(q.params[k], int) else str(v)
        except ValueError:
            raise HTTPException(400, f"{k} must be an integer")

    with db() as conn:
        before = status(conn)
        cols, rows, ms = query(conn, q.sql, params)
        after = status(conn)
        reads = sum(after[k] - before[k] for k in after if k.startswith("Handler_read"))
        out = {"key": key, "title": q.title, "columns": cols, "rows": rows, "ms": ms,
               "rows_read": reads, "sql": q.bind(**params), "params": params,
               "indexes": active_indexes(conn)}
        if req.explain:
            with conn.cursor() as cur:
                cur.execute("EXPLAIN ANALYZE " + q.sql, params)
                tree = cur.fetchone()[0]
            out["plan"] = tree
            out["features"] = workload.plan_features(tree)
    return out


# --------------------------------------------------------------------- scouting report

PITCHER_FROM = """
FROM at_bat a
JOIN pitch p ON p.game_pk = a.game_pk AND p.at_bat_number = a.at_bat_number"""
PITCHER_WHERE = """
WHERE a.pitcher_id = %(pid)s AND p.pitcher_id = %(pid)s
  AND p.game_date >= %(start)s AND p.game_date < %(end)s"""
# Reached through at_bat's FK index on pitcher_id (fast with no extra index,
# see E6).  at_bat.pitcher_id is the pitcher who finished the at-bat, so the
# rare pitch thrown before a mid-count pitching change is not counted here.


@app.get("/api/pitcher/{pid}")
def pitcher_report(pid: int, season: int = 2026):
    start, end = season_range(season)
    args = {"pid": pid, "start": start, "end": end}
    with db() as conn:
        _, info, _ = query(conn, "SELECT player_id, full_name, throws, bats FROM player "
                                 "WHERE player_id = %s", (pid,))
        if not info:
            raise HTTPException(404, "unknown player")
        _, summary, ms1 = query(conn, """
            SELECT COUNT(DISTINCT a.game_pk) AS games,
                   COUNT(*) AS batters_faced,
                   SUM(a.events = 'strikeout') AS strikeouts,
                   SUM(a.events IN ('walk', 'intent_walk')) AS walks,
                   SUM(a.events = 'home_run') AS home_runs
            FROM at_bat a JOIN game g ON g.game_pk = a.game_pk
            WHERE a.pitcher_id = %(pid)s AND g.game_date >= %(start)s AND g.game_date < %(end)s
              AND a.events IS NOT NULL""", args)
        _, arsenal, ms2 = query(conn, f"""
            SELECT p.pitch_code, pt.pitch_name,
                   COUNT(*) AS pitches,
                   ROUND(100 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS usage_pct,
                   ROUND(AVG(p.release_speed), 1) AS avg_velo,
                   MAX(p.release_speed) AS max_velo,
                   ROUND(AVG(p.release_spin_rate)) AS avg_spin,
                   ROUND(12 * AVG(p.pfx_x), 1) AS h_break_in,
                   ROUND(12 * AVG(p.pfx_z), 1) AS v_break_in,
                   ROUND(100 * SUM(p.description IN ('swinging_strike', 'swinging_strike_blocked',
                                                     'missed_bunt', 'swinging_pitchout'))
                         / NULLIF(SUM(p.description IN ('swinging_strike', 'swinging_strike_blocked',
                                    'foul', 'foul_tip', 'foul_bunt', 'bunt_foul_tip', 'missed_bunt',
                                    'hit_into_play', 'swinging_pitchout')), 0), 1) AS whiff_pct
            {PITCHER_FROM}
            JOIN pitch_type pt ON pt.pitch_code = p.pitch_code
            {PITCHER_WHERE}
            GROUP BY p.pitch_code, pt.pitch_name
            ORDER BY pitches DESC""", args)
    return {"player": info[0], "season": season, "summary": summary[0], "arsenal": arsenal,
            "ms": {"summary": ms1, "arsenal": ms2}}


@app.get("/api/pitcher/{pid}/locations")
def pitcher_locations(pid: int, season: int = 2026, pitch_code: str = "", limit: int = 1500):
    start, end = season_range(season)
    args = {"pid": pid, "start": start, "end": end, "code": pitch_code, "limit": min(limit, 5000)}
    code_filter = "AND p.pitch_code = %(code)s" if pitch_code else ""
    with db() as conn:
        cols, rows, ms = query(conn, f"""
            SELECT p.plate_x, p.plate_z, p.pitch_code, p.release_speed, p.description,
                   p.pitch_result, a.stand
            {PITCHER_FROM}{PITCHER_WHERE} AND p.plate_x IS NOT NULL {code_filter}
            ORDER BY p.game_pk DESC, p.at_bat_number DESC, p.pitch_number DESC
            LIMIT %(limit)s""", args)
    return {"rows": rows, "ms": ms}


# --------------------------------------------------------------------- box score

@app.get("/api/games")
def games_on(day: str):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        raise HTTPException(400, "day must be YYYY-MM-DD")
    with db() as conn:
        _, rows, ms = query(conn, """
            SELECT g.game_pk, g.game_date, g.home_team, h.team_name AS home_name,
                   g.away_team, a.team_name AS away_name,
                   g.final_home_score, g.final_away_score
            FROM game g
            JOIN team h ON h.team_code = g.home_team
            JOIN team a ON a.team_code = g.away_team
            WHERE g.game_date = %s
            ORDER BY g.game_pk""", (day,))
    return {"games": rows, "ms": ms}


def nest_sql_game(rows):
    """Flat join rows -> the same nested shape the Mongo documents have."""
    abs_, out = {}, []
    for r in rows:
        k = r["at_bat_number"]
        if k not in abs_:
            abs_[k] = {
                "at_bat_number": k, "inning": r["inning"], "inning_topbot": r["inning_topbot"],
                "outs_when_up": r["outs_when_up"], "events": r["events"],
                "pitcher": {"id": r["pitcher_id"], "name": r["pitcher_name"], "throws": r["throws"]},
                "batter": {"id": r["batter_id"], "name": r["batter_name"], "bats": r["bats"],
                           "stand": r["stand"]},
                "pitches": []}
            out.append(abs_[k])
        abs_[k]["pitches"].append({
            "pitch_number": r["pitch_number"], "pitch_code": r["pitch_code"],
            "release_speed": r["release_speed"], "description": r["description"],
            "balls": r["balls"], "strikes": r["strikes"], "launch_speed": r["launch_speed"]})
    return out


def mongo_ab(d):
    return {
        "at_bat_number": d["at_bat_number"], "inning": d["inning"],
        "inning_topbot": d["inning_topbot"], "outs_when_up": d["outs_when_up"],
        "events": d.get("events"), "pitcher": d["pitcher"], "batter": d["batter"],
        "pitches": [{k: p.get(k) for k in ("pitch_number", "pitch_code", "release_speed",
                                           "description", "balls", "strikes", "launch_speed")}
                    for p in d["pitches"]]}


@app.get("/api/games/{game_pk}")
def game_detail(game_pk: int, source: str = "mysql"):
    if source == "mongo":
        t = time.perf_counter()
        docs = list(mongo["at_bats"].find({"game_pk": game_pk}, {"_id": 0})
                    .sort("at_bat_number", 1))
        ms = round((time.perf_counter() - t) * 1000, 1)
        at_bats = [mongo_ab(d) for d in docs]
        detail = f"{len(docs)} documents via index (game_pk, at_bat_number)"
    else:
        with db() as conn:
            cols, rows, ms = query(conn, AB_SQL.format(extra=""), (game_pk,))
        # AB_SQL selects a.* and p.*: duplicate names collapse to the pitch values,
        # which agree for game_pk / at_bat_number.
        at_bats = nest_sql_game(rows)
        detail = f"{len(rows)} joined rows (at_bat ⋈ game ⋈ player ⋈ player ⋈ pitch)"
    if not at_bats:
        raise HTTPException(404, "no such game")
    return {"source": source, "ms": ms, "detail": detail, "at_bats": at_bats}


# --------------------------------------------------------------------- query lab: indexes

def active_indexes(conn):
    _, rows, _ = query(conn, """
        SELECT table_name AS tbl, index_name AS idx,
               GROUP_CONCAT(column_name ORDER BY seq_in_index) AS cols
        FROM information_schema.statistics
        WHERE table_schema = 'statcast' AND index_name LIKE 'x\\_%%'
        GROUP BY table_name, index_name""")
    return [r["idx"] for r in rows]


@app.get("/api/indexes")
def list_indexes():
    with db() as conn:
        active = set(active_indexes(conn))
        _, sizes, _ = query(conn, """
            SELECT index_name AS idx, ROUND(stat_value * 16384 / 1048576, 1) AS size_mb
            FROM mysql.innodb_index_stats
            WHERE database_name = 'statcast' AND stat_name = 'size'""")
        _, others, _ = query(conn, """
            SELECT table_name AS tbl, index_name AS idx,
                   GROUP_CONCAT(column_name ORDER BY seq_in_index) AS cols
            FROM information_schema.statistics
            WHERE table_schema = 'statcast' AND index_name NOT LIKE 'x\\_%%'
            GROUP BY table_name, index_name ORDER BY table_name, index_name""")
    size = {s["idx"]: s["size_mb"] for s in sizes}
    return {
        "presets": [{"name": n, "table": t, "columns": c, "active": n in active,
                     "size_mb": size.get(n) if n in active else None}
                    for n, (t, c) in PRESETS.items()],
        "baseline": others,
        "mongo": [{"name": n, "keys": ", ".join(k for k, _ in spec), "active": n in mongo_active()}
                  for n, spec in MONGO_PRESETS.items()],
    }


@app.post("/api/indexes/{name}")
def create_index(name: str):
    if name not in PRESETS:
        raise HTTPException(404, "unknown preset")
    table, cols = PRESETS[name]
    with db() as conn:
        if name in active_indexes(conn):
            return list_indexes()
        t = time.perf_counter()
        query(conn, f"CREATE INDEX {name} ON {table} ({cols})")
        query(conn, f"ANALYZE TABLE {table}")
        ms = round((time.perf_counter() - t) * 1000)
    return {**list_indexes(), "build_ms": ms}


@app.delete("/api/indexes/{name}")
def drop_index(name: str):
    if name not in PRESETS:
        raise HTTPException(404, "unknown preset")
    table, _ = PRESETS[name]
    with db() as conn:
        if name in active_indexes(conn):
            query(conn, f"DROP INDEX {name} ON {table}")
            query(conn, f"ANALYZE TABLE {table}")
    return list_indexes()


@app.post("/api/mongo-indexes/{name}")
def create_mongo_index(name: str):
    if name not in MONGO_PRESETS:
        raise HTTPException(404, "unknown preset")
    t = time.perf_counter()
    mongo["at_bats"].create_index(MONGO_PRESETS[name], name=name)
    return {**list_indexes(), "build_ms": round((time.perf_counter() - t) * 1000)}


@app.delete("/api/mongo-indexes/{name}")
def drop_mongo_index(name: str):
    if name not in MONGO_PRESETS:
        raise HTTPException(404, "unknown preset")
    if name in mongo_active():
        mongo["at_bats"].drop_index(name)
    return list_indexes()


@app.post("/api/indexes-reset")
def reset_indexes():
    with db() as conn:
        for name in active_indexes(conn):
            if name in PRESETS:
                query(conn, f"DROP INDEX {name} ON {PRESETS[name][0]}")
        query(conn, "ANALYZE TABLE pitch, game")
    for name in mongo_active():
        mongo["at_bats"].drop_index(name)
    return list_indexes()


# --------------------------------------------------------------------- SQL vs Mongo

@app.get("/api/atbat/{game_pk}/{ab}")
def at_bat_both(game_pk: int, ab: int):
    """The same plate appearance as joined SQL rows and as one document."""
    with db() as conn:
        cols, rows, sql_ms = query(conn, AB_SQL.format(extra="AND a.at_bat_number = %s"),
                                   (game_pk, ab))
    t = time.perf_counter()
    doc = mongo["at_bats"].find_one({"game_pk": game_pk, "at_bat_number": ab}, {"_id": 0})
    mongo_ms = round((time.perf_counter() - t) * 1000, 2)
    if not rows or not doc:
        raise HTTPException(404, "no such at-bat")
    # a.* and p.* share game_pk / at_bat_number / ...; the row dicts already
    # hold one value per name, so list each column once.
    cols = list(dict.fromkeys(cols))
    doc["game"]["date"] = doc["game"]["date"].isoformat()[:10]
    return {"sql": {"columns": cols, "rows": rows, "ms": sql_ms},
            "mongo": {"document": doc, "ms": mongo_ms}}


@app.get("/api/atbat-random")
def random_at_bat():
    # Two steps on purpose: with RAND() inside a scalar subquery MySQL treats the
    # subquery as non-deterministic and re-evaluates it for every at_bat row.
    with db() as conn:
        _, g, _ = query(conn, "SELECT game_pk FROM game ORDER BY RAND() LIMIT 1")
        _, rows, _ = query(conn, "SELECT game_pk, at_bat_number FROM at_bat WHERE game_pk = %s "
                                 "ORDER BY RAND() LIMIT 1", (g[0]["game_pk"],))
    return rows[0]


def _timed_mongo(pipeline):
    t = time.perf_counter()
    rows = list(mongo["at_bats"].aggregate(pipeline))
    return rows, round((time.perf_counter() - t) * 1000, 1)


@app.post("/api/race/{case}")
def race(case: str):
    """Run one comparison case in both systems once and time each."""
    with db() as conn:
        if case == "q04":
            q = workload.load("q04")
            _, s_rows, s_ms = query(conn, q.sql, q.params)
            _, g_rows, g_ms = query(conn, Q4_GROUP_FIRST)
            m_rows, m_ms = _timed_mongo(Q4_PIPELINE)
            lanes = [{"label": "MySQL · Q4 as written", "ms": s_ms},
                     {"label": "MySQL · group first, then join", "ms": g_ms},
                     {"label": "MongoDB · $unwind + $group", "ms": m_ms}]
            result = g_rows
        elif case == "q05":
            q = workload.load("q05")
            _, s_rows, s_ms = query(conn, q.sql, q.params)
            m_rows, m_ms = _timed_mongo(Q5_PIPELINE)
            lanes = [{"label": "MySQL · two joins to player", "ms": s_ms},
                     {"label": "MongoDB · hands embedded, no join", "ms": m_ms}]
            result = s_rows
        elif case == "q02":
            q = workload.load("q02")
            _, s_rows, s_ms = query(conn, q.sql, q.params)
            p = q.params
            m_rows, m_ms = _timed_mongo(q2_pipeline(p["pitcher_id"], p["start"], p["end"], p["limit"]))
            lanes = [{"label": f"MySQL · Q2 ({', '.join(active_indexes(conn)) or 'no x_ index'})",
                      "ms": s_ms},
                     {"label": f"MongoDB · Q2 ({', '.join(mongo_active()) or 'no index'})",
                      "ms": m_ms}]
            result = s_rows
        else:
            raise HTTPException(404, "unknown case")
    return {"case": case, "lanes": lanes, "result": result}


class Rename(BaseModel):
    full_name: str = Field(min_length=2, max_length=80)


@app.put("/api/players/{pid}")
def rename_player(pid: int, body: Rename):
    """Correct a player's name in both systems.

    MySQL: one row in player.  MongoDB: the name is copied into every
    at-bat document the player pitched or batted in.
    """
    name = body.full_name.strip()
    with db() as conn:
        _, before, _ = query(conn, "SELECT full_name FROM player WHERE player_id = %s", (pid,))
        if not before:
            raise HTTPException(404, "unknown player")
        t = time.perf_counter()
        with conn.cursor() as cur:
            n_sql = cur.execute("UPDATE player SET full_name = %s WHERE player_id = %s", (name, pid))
        sql_ms = round((time.perf_counter() - t) * 1000, 2)
    t = time.perf_counter()
    r1 = mongo["at_bats"].update_many({"pitcher.id": pid}, {"$set": {"pitcher.name": name}})
    r2 = mongo["at_bats"].update_many({"batter.id": pid}, {"$set": {"batter.name": name}})
    mongo_ms = round((time.perf_counter() - t) * 1000, 1)
    return {"player_id": pid, "old_name": before[0]["full_name"], "new_name": name,
            "mysql": {"rows_matched": 1, "rows_changed": n_sql, "ms": sql_ms},
            "mongo": {"documents_matched": r1.matched_count + r2.matched_count,
                      "documents_changed": r1.modified_count + r2.modified_count, "ms": mongo_ms,
                      "note": "no index on pitcher.id / batter.id: two collection scans"}}
