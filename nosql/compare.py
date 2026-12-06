"""Run the same questions against MySQL and MongoDB and compare.

    python nosql/compare.py

Cases
  at_bat_fetch  one complete plate appearance (500 random keys)
  game_fetch    every plate appearance + pitch of one game (50 random games)
  q04           whiff rate by pitch type: every pitch ($unwind in Mongo)
  q05           batter hand vs pitcher hand: SQL self-joins player, Mongo has
                the hands copied into each document
  q02           one pitcher's fastest pitches in a window: run with no extra
                index, then with each system's index for it

Each case: 3 warm-up runs, median of 3 timed runs, client side (includes
driver decoding for both).  Both systems must return the same answer
(compared on counts/keys, so float-vs-DECIMAL rounding does not matter).
Writes report/nosql/{results.csv, storage.csv, summary.md, explain/*.json}.
"""
import json
import random
import statistics
import sys
import time
from pathlib import Path

import pandas as pd
from bson import json_util
from pymongo import ASCENDING, MongoClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "bench"))
import config  # noqa: E402
import workload  # noqa: E402
from experiments import FAST, Q2_WINDOW  # noqa: E402
from run_experiment import status  # noqa: E402

WARM, TIMED = 3, 3
OUT = ROOT / "report" / "nosql"

SWINGS = ["swinging_strike", "swinging_strike_blocked", "foul", "foul_tip", "foul_bunt",
          "bunt_foul_tip", "missed_bunt", "hit_into_play", "swinging_pitchout"]
WHIFFS = ["swinging_strike", "swinging_strike_blocked", "missed_bunt", "swinging_pitchout"]
HITS = ["single", "double", "triple", "home_run"]
NOT_AB = ["walk", "intent_walk", "hit_by_pitch", "sac_fly", "sac_bunt",
          "sac_fly_double_play", "catcher_interf"]


def count_if(cond):
    return {"$sum": {"$cond": [cond, 1, 0]}}


# --------------------------------------------------------------------- SQL side

AB_SQL = """
SELECT a.*, g.game_date, g.home_team, g.away_team,
       pp.full_name AS pitcher_name, pp.throws, pb.full_name AS batter_name, pb.bats,
       p.*
FROM at_bat a
JOIN game g    ON g.game_pk = a.game_pk
JOIN player pp ON pp.player_id = a.pitcher_id
JOIN player pb ON pb.player_id = a.batter_id
JOIN pitch p   ON p.game_pk = a.game_pk AND p.at_bat_number = a.at_bat_number
WHERE a.game_pk = %s {extra}
ORDER BY a.at_bat_number, p.pitch_number"""


# Q4 rewritten to aggregate BEFORE joining, which is what the Mongo pipeline
# does ($group, then $lookup on 18 rows).  MySQL does not push the GROUP BY
# below the join by itself, so the stock Q4 joins all 2.13 M rows first.
SW = ", ".join(f"'{d}'" for d in SWINGS)
WH = ", ".join(f"'{d}'" for d in WHIFFS)
Q4_GROUP_FIRST = f"""
SELECT pt.pitch_code, pt.pitch_name, s.pitches, s.swings, s.whiffs,
       ROUND(100 * s.whiffs / s.swings, 1) AS whiff_pct
FROM (SELECT pitch_code, COUNT(*) AS pitches,
             SUM(description IN ({SW})) AS swings,
             SUM(description IN ({WH})) AS whiffs
      FROM pitch WHERE pitch_code IS NOT NULL
      GROUP BY pitch_code) AS s
JOIN pitch_type pt ON pt.pitch_code = s.pitch_code
WHERE s.swings >= 500
ORDER BY whiff_pct DESC"""


def sql_rows(conn, sql, args=None):
    with conn.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchall()


# --------------------------------------------------------------------- Mongo side

Q4_PIPELINE = [
    {"$unwind": "$pitches"},
    {"$match": {"pitches.pitch_code": {"$exists": True}}},
    {"$group": {"_id": "$pitches.pitch_code",
                "pitches": {"$sum": 1},
                "swings": count_if({"$in": ["$pitches.description", SWINGS]}),
                "whiffs": count_if({"$in": ["$pitches.description", WHIFFS]})}},
    {"$match": {"swings": {"$gte": 500}}},
    {"$lookup": {"from": "pitch_types", "localField": "_id", "foreignField": "_id", "as": "t"}},
    {"$project": {"_id": 0, "pitch_code": "$_id", "pitch_name": {"$first": "$t.pitch_name"},
                  "pitches": 1, "swings": 1, "whiffs": 1,
                  "whiff_pct": {"$round": [{"$multiply": [100, {"$divide": ["$whiffs", "$swings"]}]}, 1]}}},
    {"$sort": {"whiff_pct": -1}},
]

Q5_PIPELINE = [
    {"$match": {"events": {"$exists": True, "$ne": "truncated_pa"}}},
    {"$group": {"_id": {"bats": "$batter.bats", "throws": "$pitcher.throws"},
                "pa": {"$sum": 1},
                "hits": count_if({"$in": ["$events", HITS]}),
                "ab": count_if({"$not": [{"$in": ["$events", NOT_AB]}]}),
                "k": count_if({"$eq": ["$events", "strikeout"]}),
                "bb": count_if({"$in": ["$events", ["walk", "intent_walk"]]}),
                "hr": count_if({"$eq": ["$events", "home_run"]})}},
    {"$match": {"pa": {"$gte": 1000}}},
    {"$project": {"_id": 0, "batter_bats": "$_id.bats", "pitcher_throws": "$_id.throws", "pa": 1,
                  "batting_avg": {"$round": [{"$divide": ["$hits", "$ab"]}, 3]},
                  "k_pct": {"$round": [{"$multiply": [100, {"$divide": ["$k", "$pa"]}]}, 1]},
                  "bb_pct": {"$round": [{"$multiply": [100, {"$divide": ["$bb", "$pa"]}]}, 1]},
                  "hr_pct": {"$round": [{"$multiply": [100, {"$divide": ["$hr", "$pa"]}]}, 2]}}},
    {"$sort": {"batter_bats": 1, "pitcher_throws": 1}},
]


def q2_pipeline(pitcher_id, start, end, limit):
    lo, hi = pd.Timestamp(start).to_pydatetime(), pd.Timestamp(end).to_pydatetime()
    return [
        # document-level filter: can use a multikey index on pitches.pitcher_id
        {"$match": {"pitches.pitcher_id": pitcher_id, "game.date": {"$gte": lo, "$lte": hi}}},
        {"$unwind": "$pitches"},
        # element-level filter: a mid-at-bat pitching change puts two pitchers in one array
        {"$match": {"pitches.pitcher_id": pitcher_id}},
        {"$sort": {"pitches.release_speed": -1, "game_pk": -1, "at_bat_number": -1,
                   "pitches.pitch_number": -1}},
        {"$limit": limit},
        {"$project": {"_id": 0, "game_date": "$game.date", "release_speed": "$pitches.release_speed",
                      "game_pk": 1, "at_bat_number": 1, "pitch_number": "$pitches.pitch_number"}},
    ]


# --------------------------------------------------------------------- measuring

def same(sql_df, mongo_rows, cols):
    """Same answer?  Values normalized (DECIMAL vs double, 3 dp), rows sorted."""
    def norm(v):
        if isinstance(v, str) or v is None:
            return v
        return round(float(v), 3)
    a = sorted(tuple(norm(v) for v in r) for r in sql_df[cols].itertuples(index=False))
    b = sorted(tuple(norm(r.get(c)) for c in cols) for r in mongo_rows)
    return a == b


def timed(fn):
    for _ in range(WARM):
        fn()
    times = []
    for _ in range(TIMED):
        t = time.perf_counter()
        result = fn()
        times.append((time.perf_counter() - t) * 1000)
    return result, statistics.median(times)


def sql_reads(conn, fn):
    before = status(conn)
    fn()
    after = status(conn)
    return sum(after[k] - before[k] for k in after if k.startswith("Handler_read"))


def mongo_explain(db, pipeline, name):
    exp = db.command("explain", {"aggregate": "at_bats", "pipeline": pipeline, "cursor": {}},
                     verbosity="executionStats")
    (OUT / "explain" / f"{name}.json").write_text(json_util.dumps(exp, indent=1))
    text = json.dumps(json.loads(json_util.dumps(exp)))
    docs = sum(int(x) for x in _find_all(exp, "totalDocsExamined"))
    keys = sum(int(x) for x in _find_all(exp, "totalKeysExamined"))
    stage = "IXSCAN" if '"IXSCAN"' in text else "COLLSCAN" if '"COLLSCAN"' in text else "-"
    return docs, keys, stage


def _find_all(node, key):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key:
                yield v
            else:
                yield from _find_all(v, key)
    elif isinstance(node, list):
        for v in node:
            yield from _find_all(v, key)


# --------------------------------------------------------------------- cases

def run_all():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "explain").mkdir(exist_ok=True)
    conn = workload.connect()
    db = MongoClient(config.MONGO_URI)[config.MONGO_DB]
    coll = db["at_bats"]
    rows = []

    def record(case, system, config_, ms, per_op=None, examined=None, keys=None, access="-", ok=None,
               note=""):
        rows.append({"case": case, "system": system, "config": config_, "median_ms": round(ms, 1),
                     "per_op_ms": round(per_op, 3) if per_op else None, "examined": examined,
                     "keys_examined": keys, "access": access, "same_answer": ok, "note": note})
        print(f"  {case:<13} {system:<6} {config_:<10} {ms:>9.1f} ms"
              + (f"  ({per_op:.3f} ms/op)" if per_op else "")
              + (f"  examined={examined:,}" if examined is not None else "")
              + (f"  {access}" if access != "-" else "") + (f"  same={ok}" if ok is not None else ""),
              flush=True)

    rng = random.Random(551)
    ab_keys = rng.sample(sql_rows(conn, "SELECT game_pk, at_bat_number FROM at_bat"), 500)
    games = rng.sample([g for (g,) in sql_rows(conn, "SELECT game_pk FROM game")], 50)

    # --- 1. fetch one at-bat -------------------------------------------------
    print("\nat_bat_fetch: one complete plate appearance, 500 random keys")
    sql_one = AB_SQL.format(extra="AND a.at_bat_number = %s")
    s_res, s_ms = timed(lambda: [sql_rows(conn, sql_one, k) for k in ab_keys])
    m_res, m_ms = timed(lambda: [coll.find_one({"game_pk": g, "at_bat_number": a}) for g, a in ab_keys])
    ok = [len(r) for r in s_res] == [len(d["pitches"]) for d in m_res]
    record("at_bat_fetch", "mysql", "baseline", s_ms, s_ms / len(ab_keys), access="5-way PK join", ok=ok)
    record("at_bat_fetch", "mongo", "baseline", m_ms, m_ms / len(ab_keys), access="1 doc via index", ok=ok)

    # --- 2. fetch one game ---------------------------------------------------
    print("game_fetch: every plate appearance and pitch of a game, 50 random games")
    sql_game = AB_SQL.format(extra="")
    s_res, s_ms = timed(lambda: [sql_rows(conn, sql_game, (g,)) for g in games])
    m_res, m_ms = timed(lambda: [list(coll.find({"game_pk": g}).sort("at_bat_number", 1)) for g in games])
    ok = [len(r) for r in s_res] == [sum(len(d["pitches"]) for d in docs) for docs in m_res]
    record("game_fetch", "mysql", "baseline", s_ms, s_ms / len(games), access="PK ranges + joins", ok=ok)
    record("game_fetch", "mongo", "baseline", m_ms, m_ms / len(games), access="index range", ok=ok)

    # --- 3. Q4: whiff rate by pitch type (touches every pitch) ----------------
    print("q04: whiff rate by pitch type")
    q4 = workload.load("q04")
    s_res, s_ms = timed(lambda: workload.run(conn, q4))
    m_res, m_ms = timed(lambda: list(coll.aggregate(Q4_PIPELINE)))
    ok = same(s_res, m_res, ["pitch_code", "pitches", "swings", "whiffs", "whiff_pct"])
    docs, keys, stage = mongo_explain(db, Q4_PIPELINE, "q04")
    record("q04", "mysql", "baseline", s_ms, examined=sql_reads(conn, lambda: workload.run(conn, q4)),
           access="scan pitch + NLJ pitch_type", ok=ok)
    record("q04", "mongo", "baseline", m_ms, examined=docs, keys=keys, access=f"{stage} + $unwind", ok=ok)
    g_res, g_ms = timed(lambda: pd.DataFrame(sql_rows(conn, Q4_GROUP_FIRST),
                                             columns=["pitch_code", "pitch_name", "pitches",
                                                      "swings", "whiffs", "whiff_pct"]))
    record("q04", "mysql", "group_first", g_ms,
           examined=sql_reads(conn, lambda: sql_rows(conn, Q4_GROUP_FIRST)),
           access="scan pitch, GROUP BY, then join 18 rows",
           ok=same(g_res, m_res, ["pitch_code", "pitches", "swings", "whiffs", "whiff_pct"]))

    # --- 4. Q5: batter hand vs pitcher hand ----------------------------------
    print("q05: batter hand vs pitcher hand")
    q5 = workload.load("q05")
    s_res, s_ms = timed(lambda: workload.run(conn, q5))
    m_res, m_ms = timed(lambda: list(coll.aggregate(Q5_PIPELINE)))
    ok = same(s_res, m_res, ["batter_bats", "pitcher_throws", "pa", "batting_avg", "k_pct", "bb_pct"])
    docs, keys, stage = mongo_explain(db, Q5_PIPELINE, "q05")
    record("q05", "mysql", "baseline", s_ms, examined=sql_reads(conn, lambda: workload.run(conn, q5)),
           access="scan at_bat + 2x PK into player", ok=ok)
    record("q05", "mongo", "baseline", m_ms, examined=docs, keys=keys, access=f"{stage}, no join", ok=ok)

    # --- 5. Q2: one pitcher's fastest pitches ---------------------------------
    print("q02: one pitcher's fastest pitches, no extra index then indexed")
    q2 = workload.load("q02")
    params = {"pitcher_id": FAST, **Q2_WINDOW}
    pipe = q2_pipeline(FAST, Q2_WINDOW["start"], Q2_WINDOW["end"], Q2_WINDOW["limit"])
    def q2_round(cfg):
        s_res, s_ms = timed(lambda: workload.run(conn, q2, **params))
        m_res, m_ms = timed(lambda: list(coll.aggregate(pipe)))
        keys_ = ["game_pk", "at_bat_number", "pitch_number"]
        ok = (s_res[keys_].astype(int).values.tolist()
              == [[r[k] for k in keys_] for r in m_res])   # order matters for Q2
        docs, keys, stage = mongo_explain(db, pipe, f"q02_{cfg}")
        record("q02", "mysql", cfg, s_ms,
               examined=sql_reads(conn, lambda: workload.run(conn, q2, **params)), ok=ok,
               access="full scan" if cfg == "baseline" else "x_pitcher_speed (reverse)")
        record("q02", "mongo", cfg, m_ms, examined=docs, keys=keys, access=stage, ok=ok)

    q2_round("baseline")
    sql_rows(conn, "CREATE INDEX x_pitcher_speed ON pitch (pitcher_id, release_speed)")
    coll.create_index([("pitches.pitcher_id", ASCENDING), ("game.date", ASCENDING)],
                      name="x_pitcher_date")
    try:
        sql_rows(conn, "ANALYZE TABLE pitch")
        q2_round("indexed")
        idx_sql = sql_rows(conn, """SELECT stat_value * 16384 FROM mysql.innodb_index_stats
                                    WHERE database_name='statcast' AND table_name='pitch'
                                      AND index_name='x_pitcher_speed' AND stat_name='size'""")[0][0]
        idx_mongo = db.command("collStats", "at_bats")["indexSizes"]["x_pitcher_date"]
        print(f"  index sizes: mysql x_pitcher_speed {idx_sql / 1048576:.1f} MB, "
              f"mongo x_pitcher_date {idx_mongo / 1048576:.1f} MB")
    finally:
        sql_rows(conn, "DROP INDEX x_pitcher_speed ON pitch")
        coll.drop_index("x_pitcher_date")

    # --- storage ---------------------------------------------------------------
    st = db.command("collStats", "at_bats")
    # information_schema sizes are only refreshed by ANALYZE: without it,
    # the just-dropped x_pitcher_speed would still be counted.
    sql_rows(conn, "ANALYZE TABLE pitch, at_bat, game, player")
    mysql_tables = sql_rows(conn, """
        SELECT table_name, data_length, index_length FROM information_schema.tables
        WHERE table_schema = 'statcast' AND table_name IN ('pitch', 'at_bat', 'game', 'player')""")
    storage = [{"system": "mysql", "object": t, "data_mb": round(d / 1048576, 1),
                "index_mb": round(i / 1048576, 1)} for t, d, i in mysql_tables]
    storage.append({"system": "mongo", "object": "at_bats (BSON, uncompressed)",
                    "data_mb": round(st["size"] / 1048576, 1),
                    "index_mb": round(st["totalIndexSize"] / 1048576, 1)})
    storage.append({"system": "mongo", "object": "at_bats (on disk, snappy)",
                    "data_mb": round(st["storageSize"] / 1048576, 1),
                    "index_mb": round(st["totalIndexSize"] / 1048576, 1)})

    df = pd.DataFrame(rows)
    df.to_csv(OUT / "results.csv", index=False)
    sdf = pd.DataFrame(storage)
    sdf.to_csv(OUT / "storage.csv", index=False)
    with open(OUT / "summary.md", "w", encoding="utf-8") as fh:
        fh.write("# MySQL vs MongoDB: measurements\n\n"
                 f"{WARM} warm-up runs, median of {TIMED} timed runs, client side. "
                 "examined = Handler_read_* rows (MySQL) or totalDocsExamined (Mongo).\n\n")
        fh.write(df.to_markdown(index=False))
        fh.write("\n\n## Storage\n\n")
        fh.write(sdf.to_markdown(index=False))
        fh.write("\n")
    print(f"\nWrote {OUT}")
    if not df.same_answer.dropna().all():
        print("!! some cases returned different answers")


if __name__ == "__main__":
    run_all()
