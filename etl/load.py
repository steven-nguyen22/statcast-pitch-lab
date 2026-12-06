"""Build the statcast database from the season CSVs, end to end.

    python etl/load.py                 # every season CSV that exists
    python etl/load.py 2024            # just these seasons
    python etl/load.py --checks-only   # re-run the verification report

Steps: rebuild schema + lookups -> for each season: staging load
(LOAD DATA LOCAL INFILE), resolve player names, transform -> finalize
(handedness, drop staging, ANALYZE) -> verification report.
The load is reproducible from data/raw/ alone; it always starts from an
empty database.
"""
import argparse
import re
import sys
import time
from pathlib import Path

import pandas as pd
import pymysql

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config  # noqa: E402

SQL = config.ROOT / "sql"
PLAYERS_CACHE = config.ROOT / "data" / "players.csv"


# --------------------------------------------------------------------- helpers

def connect(database=None):
    return pymysql.connect(**{**config.MYSQL, "database": database},
                           local_infile=True, autocommit=True)


def statements(path):
    """Split a .sql file into statements (comments stripped)."""
    text = "\n".join(line.split("--", 1)[0] for line in path.read_text().splitlines())
    return [s.strip() for s in text.split(";") if s.strip()]


def run_file(conn, path, label=True):
    if label:
        print(f"  {path.relative_to(config.ROOT)}")
    with conn.cursor() as cur:
        for stmt in statements(path):
            t = time.perf_counter()
            cur.execute(stmt)
            if cur.description:          # ANALYZE TABLE etc. return rows
                cur.fetchall()
            m = re.match(r"(INSERT INTO|DELETE FROM|UPDATE)\s+(\w+)", stmt)
            if m:
                print(f"    {m.group(1).split()[0]:6} {m.group(2):<11} "
                      f"{cur.rowcount:>10,} rows  {time.perf_counter() - t:6.1f}s")


def scalar(conn, sql):
    with conn.cursor() as cur:
        cur.execute(sql)
        return cur.fetchone()[0]


# --------------------------------------------------------------------- steps

def stage(conn, csv_path):
    """LOAD DATA LOCAL INFILE one season into stg_pitch."""
    with conn.cursor() as cur:
        cur.execute("SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema='statcast' AND table_name='stg_pitch'")
        wanted = {r[0] for r in cur.fetchall()}

    with open(csv_path, "rb") as f:
        first = f.readline()
    header = first.decode("utf-8").strip().split(",")
    eol = r"\r\n" if first.endswith(b"\r\n") else r"\n"
    targets = [f"`{c}`" if c in wanted else "@skip" for c in header]
    missing = wanted - set(header)
    if missing:
        raise SystemExit(f"{csv_path.name} lacks expected columns: {sorted(missing)}")

    t = time.perf_counter()
    with conn.cursor() as cur:
        cur.execute(f"""
            LOAD DATA LOCAL INFILE '{csv_path.as_posix()}'
            INTO TABLE stg_pitch CHARACTER SET utf8mb4
            FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"' ESCAPED BY ''
            LINES TERMINATED BY '{eol}'
            IGNORE 1 LINES
            ({', '.join(targets)})""")
        rows = cur.rowcount
        cur.execute("SHOW COUNT(*) WARNINGS")
        warnings = cur.fetchone()[0]
    print(f"    LOAD   stg_pitch   {rows:>10,} rows  {time.perf_counter() - t:6.1f}s"
          f"  ({warnings} warnings)")
    if warnings:
        with conn.cursor() as cur:
            cur.execute("SHOW WARNINGS LIMIT 5")
            for w in cur.fetchall():
                print("      ", w)


def load_players(conn):
    """Insert every regular-season pitcher, batter and baserunner not yet in player.

    Names: the feed's player_name (pitchers, properly cased "Last, First")
    first, then the Chadwick register via playerid_reverse_lookup (lowercase,
    so title-cased; McX is fixed, other inner capitals like DeJong are not),
    then a placeholder. Resolved names are cached in
    data/players.csv so re-loads do not hit the network.
    """
    with conn.cursor() as cur:
        cur.execute("""
            SELECT id FROM (
                SELECT pitcher AS id FROM stg_pitch WHERE game_type = 'R'
                UNION SELECT batter FROM stg_pitch WHERE game_type = 'R'
                UNION SELECT on_1b  FROM stg_pitch WHERE game_type = 'R'
                UNION SELECT on_2b  FROM stg_pitch WHERE game_type = 'R'
                UNION SELECT on_3b  FROM stg_pitch WHERE game_type = 'R'
            ) ids
            WHERE id <> '' AND CAST(id AS UNSIGNED) NOT IN (SELECT player_id FROM player)""")
        ids = sorted({int(float(r[0])) for r in cur.fetchall()})
        cur.execute("SELECT DISTINCT pitcher, player_name FROM stg_pitch "
                    "WHERE player_name <> ''")
        feed_names = {int(p): n for p, n in cur.fetchall()}

    cache = (pd.read_csv(PLAYERS_CACHE).set_index("player_id").full_name.to_dict()
             if PLAYERS_CACHE.exists() else {})

    for pid, name in feed_names.items():          # "Ohtani, Shohei" -> "Shohei Ohtani"
        if pid not in cache:
            last, _, first = name.partition(", ")
            cache[pid] = f"{first} {last}".strip()

    unresolved = [i for i in ids if i not in cache]
    if unresolved:
        import pybaseball
        found = pybaseball.playerid_reverse_lookup(unresolved, key_type="mlbam")
        for row in found.dropna(subset=["name_last"]).itertuples():
            first = row.name_first if isinstance(row.name_first, str) else ""
            name = f"{first} {row.name_last}".strip().title()
            cache[int(row.key_mlbam)] = re.sub(r"\bMc(\w)", lambda m: "Mc" + m[1].upper(), name)

    PLAYERS_CACHE.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(sorted(cache.items()), columns=["player_id", "full_name"]) \
        .to_csv(PLAYERS_CACHE, index=False)

    rows = [(i, cache.get(i, f"Unknown {i}")) for i in ids]
    with conn.cursor() as cur:
        cur.executemany("INSERT INTO player (player_id, full_name) VALUES (%s, %s)", rows)
    print(f"    INSERT player      {len(rows):>10,} rows"
          f"  ({len(unresolved)} looked up, "
          f"{sum(i not in cache for i in ids)} unnamed)")


# --------------------------------------------------------------------- checks

CHECKS = [
    ("rows: team", "SELECT COUNT(*) FROM team"),
    ("rows: player", "SELECT COUNT(*) FROM player"),
    ("rows: pitch_type", "SELECT COUNT(*) FROM pitch_type"),
    ("rows: game", "SELECT COUNT(*) FROM game"),
    ("rows: at_bat", "SELECT COUNT(*) FROM at_bat"),
    ("rows: pitch", "SELECT COUNT(*) FROM pitch"),
    ("orphans: pitch -> at_bat",
     "SELECT COUNT(*) FROM pitch p LEFT JOIN at_bat a USING (game_pk, at_bat_number) "
     "WHERE a.game_pk IS NULL"),
    ("orphans: pitch -> player",
     "SELECT COUNT(*) FROM pitch p LEFT JOIN player pl ON pl.player_id = p.pitcher_id "
     "WHERE pl.player_id IS NULL"),
    ("orphans: pitch -> pitch_type",
     "SELECT COUNT(*) FROM pitch p LEFT JOIN pitch_type t ON t.pitch_code = p.pitch_code "
     "WHERE p.pitch_code IS NOT NULL AND t.pitch_code IS NULL"),
    ("orphans: at_bat -> game",
     "SELECT COUNT(*) FROM at_bat a LEFT JOIN game g USING (game_pk) WHERE g.game_pk IS NULL"),
    ("at_bats with no pitches",
     "SELECT COUNT(*) FROM at_bat a WHERE NOT EXISTS "
     "(SELECT 1 FROM pitch p WHERE p.game_pk = a.game_pk AND p.at_bat_number = a.at_bat_number)"),
    ("at_bats changing pitcher mid-count",
     "SELECT COUNT(DISTINCT p.game_pk, p.at_bat_number) FROM pitch p "
     "JOIN at_bat a USING (game_pk, at_bat_number) WHERE p.pitcher_id <> a.pitcher_id"),
    ("games spanning 2+ dates (suspended)",
     "SELECT COUNT(*) FROM (SELECT game_pk FROM pitch GROUP BY game_pk "
     "HAVING COUNT(DISTINCT game_date) > 1) s"),
    ("players with placeholder name",
     "SELECT COUNT(*) FROM player WHERE full_name LIKE 'Unknown %'"),
    ("switch-hitters", "SELECT COUNT(*) FROM player WHERE bats = 'S'"),
    ("pitch_code NULL %",
     "SELECT ROUND(100 * AVG(pitch_code IS NULL), 2) FROM pitch"),
]


def report(conn):
    print("\nVerification")
    for label, sql in CHECKS:
        print(f"  {label:<38} {scalar(conn, sql):>12,}")
    with conn.cursor() as cur:
        cur.execute("""
            SELECT g.game_year, COUNT(DISTINCT g.game_pk), COUNT(*),
                   MIN(p.game_date), MAX(p.game_date)
            FROM pitch p JOIN game g USING (game_pk)
            GROUP BY g.game_year ORDER BY g.game_year""")
        print("\n  season   games     pitches   first .. last")
        for y, g, n, lo, hi in cur.fetchall():
            print(f"  {y}  {g:>7,} {n:>11,}   {lo} .. {hi}")
        cur.execute("""
            SELECT table_name, ROUND(data_length / 1048576, 1),
                   ROUND(index_length / 1048576, 1)
            FROM information_schema.tables WHERE table_schema = 'statcast'
            ORDER BY data_length DESC""")
        print("\n  table        data MB  index MB")
        for t, d, i in cur.fetchall():
            print(f"  {t:<11} {d:>8} {i:>9}")


# --------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("seasons", nargs="*", type=int)
    ap.add_argument("--checks-only", action="store_true")
    args = ap.parse_args()

    if args.checks_only:
        report(connect("statcast"))
        return

    seasons = args.seasons or [s for s in config.SEASONS
                               if (config.RAW_DIR / f"statcast_{s}.csv").exists()]
    if not seasons:
        raise SystemExit(f"No season CSVs in {config.RAW_DIR}; run etl/fetch.py first.")

    start = time.perf_counter()
    conn = connect()
    print("Rebuilding schema")
    for f in ["01_schema.sql", "lookups/teams.sql", "lookups/pitch_types.sql"]:
        run_file(conn, SQL / f)
    conn.select_db("statcast")

    for season in seasons:
        csv_path = config.RAW_DIR / f"statcast_{season}.csv"
        print(f"\nSeason {season}  ({csv_path.name})")
        run_file(conn, SQL / "02_staging.sql", label=False)
        stage(conn, csv_path)
        load_players(conn)
        run_file(conn, SQL / "03_transform.sql", label=False)

    print("\nFinalizing")
    run_file(conn, SQL / "03_finalize.sql")
    report(conn)
    print(f"\nDone in {(time.perf_counter() - start) / 60:.1f} min")


if __name__ == "__main__":
    main()
