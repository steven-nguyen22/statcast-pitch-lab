"""Build the MongoDB representation from the loaded MySQL database.

    python nosql/build_mongo.py          # rebuild statcast.at_bats (all seasons)

One document per plate appearance, its pitches embedded as an ordered array:

    {
      game_pk, at_bat_number,
      game:    {date, season, home_team, away_team},          <- copied from game
      pitcher: {id, name, throws},  batter: {id, name, bats, stand}
                                                              <- copied from player
      inning, inning_topbot, outs_when_up, bat_score, fld_score,
      if_alignment, of_alignment, runners: {on_1b, on_2b, on_3b}, events,
      pitches: [ {pitch_number, pitcher_id, pitch_code, release_speed, ...}, ... ]
    }

The relational parents (game, player) are copied into every document instead
of referenced, which is what makes "fetch an at-bat" a single read with no
join.  NULL columns are left out of the document rather than stored.
Field names match the SQL columns so queries read the same in both systems;
BSON stores every field name in every document, which is part of the
storage comparison.

Secondary indexes are created after the load, as on the MySQL side.
"""
import sys
import time
from datetime import datetime, time as dtime
from pathlib import Path

import pymysql
from pymongo import ASCENDING, MongoClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config  # noqa: E402

CHUNK_GAMES = 200
PITCH_FIELDS = [   # every pitch column except the ones the at-bat already holds
    "pitch_number", "pitcher_id", "pitch_code",
    "release_speed", "effective_speed", "release_spin_rate", "release_extension",
    "release_pos_x", "release_pos_z", "spin_axis", "arm_angle", "pfx_x", "pfx_z",
    "plate_x", "plate_z", "zone", "sz_top", "sz_bot",
    "balls", "strikes", "description", "pitch_result",
    "launch_speed", "launch_angle", "hit_distance_sc", "bb_type", "est_woba",
    "bat_speed", "swing_length", "delta_run_exp",
]


def mysql():
    # DECIMAL -> float (Mongo stores doubles; Python Decimal would also be slow)
    conv = pymysql.converters.conversions.copy()
    conv[pymysql.constants.FIELD_TYPE.NEWDECIMAL] = float
    return pymysql.connect(**config.MYSQL, conv=conv,
                           cursorclass=pymysql.cursors.DictCursor)


def compact(d):
    return {k: v for k, v in d.items() if v is not None}


def build_docs(cur, game_pks):
    marks = ", ".join(["%s"] * len(game_pks))
    cur.execute(f"""
        SELECT a.*, g.game_date, g.game_year, g.home_team, g.away_team,
               pp.full_name AS pitcher_name, pp.throws,
               pb.full_name AS batter_name,  pb.bats
        FROM at_bat a
        JOIN game g    ON g.game_pk = a.game_pk
        JOIN player pp ON pp.player_id = a.pitcher_id
        JOIN player pb ON pb.player_id = a.batter_id
        WHERE a.game_pk IN ({marks})
        ORDER BY a.game_pk, a.at_bat_number""", game_pks)
    at_bats = cur.fetchall()
    cur.execute(f"""
        SELECT game_pk, at_bat_number, {', '.join(PITCH_FIELDS)}
        FROM pitch WHERE game_pk IN ({marks})
        ORDER BY game_pk, at_bat_number, pitch_number""", game_pks)
    pitches = {}
    for p in cur.fetchall():
        key = (p.pop("game_pk"), p.pop("at_bat_number"))
        pitches.setdefault(key, []).append(compact(p))

    docs = []
    for a in at_bats:
        docs.append(compact({
            "game_pk": a["game_pk"],
            "at_bat_number": a["at_bat_number"],
            "game": {"date": datetime.combine(a["game_date"], dtime()),
                     "season": a["game_year"],
                     "home_team": a["home_team"], "away_team": a["away_team"]},
            "pitcher": compact({"id": a["pitcher_id"], "name": a["pitcher_name"],
                                "throws": a["throws"]}),
            "batter": compact({"id": a["batter_id"], "name": a["batter_name"],
                               "bats": a["bats"], "stand": a["stand"]}),
            "inning": a["inning"], "inning_topbot": a["inning_topbot"],
            "outs_when_up": a["outs_when_up"],
            "bat_score": a["bat_score"], "fld_score": a["fld_score"],
            "if_alignment": a["if_alignment"], "of_alignment": a["of_alignment"],
            "runners": compact({k: a[k] for k in ("on_1b", "on_2b", "on_3b")}) or None,
            "events": a["events"],
            "pitches": pitches.get((a["game_pk"], a["at_bat_number"]), []),
        }))
    return docs


def main():
    start = time.perf_counter()
    client = MongoClient(config.MONGO_URI)
    db = client[config.MONGO_DB]
    db.drop_collection("at_bats")
    db.drop_collection("pitch_types")
    coll = db["at_bats"]

    conn = mysql()
    with conn.cursor() as cur:
        cur.execute("SELECT pitch_code AS _id, pitch_name FROM pitch_type")
        db["pitch_types"].insert_many(cur.fetchall())
        cur.execute("SELECT game_pk FROM game ORDER BY game_pk")
        games = [r["game_pk"] for r in cur.fetchall()]

        n_docs = n_pitches = 0
        for i in range(0, len(games), CHUNK_GAMES):
            docs = build_docs(cur, games[i:i + CHUNK_GAMES])
            coll.insert_many(docs, ordered=False)
            n_docs += len(docs)
            n_pitches += sum(len(d["pitches"]) for d in docs)
            print(f"\r  {min(i + CHUNK_GAMES, len(games)):>5,}/{len(games):,} games  "
                  f"{n_docs:>8,} at-bats  {n_pitches:>10,} pitches", end="", flush=True)
    print()

    t = time.perf_counter()
    # Mirrors the relational PRIMARY KEY of at_bat.  MongoDB still keeps its
    # own _id index as well: WiredTiger does not cluster documents on a key.
    coll.create_index([("game_pk", ASCENDING), ("at_bat_number", ASCENDING)],
                      unique=True, name="game_pk_1_at_bat_number_1")
    print(f"  index (game_pk, at_bat_number) built in {time.perf_counter() - t:.1f}s")

    stats = db.command("collStats", "at_bats")
    print(f"\n  documents          {stats['count']:>12,}")
    print(f"  pitches embedded   {n_pitches:>12,}")
    print(f"  avg document       {stats['avgObjSize']:>12,} bytes")
    print(f"  data (BSON)        {stats['size'] / 1048576:>12,.1f} MB")
    print(f"  on disk (snappy)   {stats['storageSize'] / 1048576:>12,.1f} MB")
    print(f"  indexes            {stats['totalIndexSize'] / 1048576:>12,.1f} MB  "
          f"{list(stats['indexSizes'])}")
    print(f"\nDone in {(time.perf_counter() - start) / 60:.1f} min")


if __name__ == "__main__":
    main()
