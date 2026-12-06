"""Physical-design experiments E1–E6, as data.  Run with bench/run_experiment.py.

An Experiment is a list of Runs.  A Run is one physical design: its setup
statements (CREATE INDEX ...) are applied, the tables are ANALYZEd, every
Case is measured, then the teardown statements restore the baseline.  Every
experiment index is named x_* so a crashed run can be cleaned up.

Baseline: sql/04_experiment_baseline.sql applied, so pitch has only its
PRIMARY KEY.  at_bat and game keep their FK indexes.
"""
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import workload  # noqa: E402

FAST = 694819        # Jacob Misiorowski, ~100.6 mph: his pitches top any velocity ordering
SLOW = 676282        # Joey Cantillo, ~84.9 mph: same number of Q2 rows, opposite end
Q2_WINDOW = dict(start="2026-04-01", end="2026-06-30", limit=20)   # 1,382 / 1,373 rows
GAME = 823773        # one 2026 game (~300 pitches) for the clustered-range case


@dataclass
class Case:
    name: str
    sql: str
    params: dict = field(default_factory=dict)
    session: dict = field(default_factory=dict)   # SET SESSION name = value
    trace: bool = False                            # capture filesort_summary


@dataclass
class Run:
    label: str
    cases: list
    setup: list = field(default_factory=list)
    teardown: list = field(default_factory=list)
    analyze: tuple = ("pitch",)
    note: str = ""


@dataclass
class Experiment:
    key: str
    title: str
    runs: list
    question: str = ""


# ------------------------------------------------------------------ helpers

def index(name, table, cols):
    return f"CREATE INDEX {name} ON {table} ({cols})", f"DROP INDEX {name} ON {table}"


def with_indexes(label, cases, *defs, analyze=("pitch",), note=""):
    """A Run that creates the given indexes and drops them afterwards."""
    return Run(label, cases, setup=[d[0] for d in defs],
               teardown=[d[1] for d in reversed(defs)], analyze=analyze, note=note)


def patch(sql, old, new):
    """Rewrite part of a workload query, failing loudly if the text moved."""
    if old not in sql:
        raise ValueError(f"patch target not found: {old!r}")
    return sql.replace(old, new, 1)


def q(key, name=None, **params):
    w = workload.load(key)
    return Case(name or key, w.sql, {**w.params, **params})


# ------------------------------------------------------------------ E1 selectivity

E1_SQL = "SELECT COUNT(*) AS n, AVG(release_speed) AS avg_velo FROM pitch WHERE pitch_code = %(code)s"
# Ascending frequency across 3 seasons: 648 rows (0.03 %) .. 671,501 (31.4 %)
E1_CODES = ["CS", "FO", "SV", "KC", "FS", "CU", "CH", "SI", "FF"]


def e1_cases(sql=E1_SQL):
    cases = [Case(f"avg_{c}", sql, {"code": c}) for c in E1_CODES]
    return cases + [q("q08", "q08_CS", pitch_code="CS"), q("q08", "q08_FF", pitch_code="FF")]


def forced(cases, hint):
    return [Case(c.name, patch(c.sql, "FROM pitch", f"FROM pitch {hint}"), c.params)
            for c in cases if c.name.startswith("avg_")]


E1 = Experiment(
    "e1", "Selectivity and the optimizer's index decision",
    question="Same query, same index, different constant: when does MySQL use idx(pitch_code), "
             "and is it right?",
    runs=[
        Run("no_index", e1_cases()),
        with_indexes("idx_pitch_code", e1_cases(),
                     index("x_pitch_code", "pitch", "pitch_code"),
                     note="optimizer chooses between index and full scan"),
        with_indexes("idx_pitch_code_forced", forced(e1_cases(), "FORCE INDEX (x_pitch_code)"),
                     index("x_pitch_code", "pitch", "pitch_code"),
                     note="index forced for every constant: what the optimizer avoided"),
        with_indexes("idx_pitch_code_speed", e1_cases(),
                     index("x_pitch_code_speed", "pitch", "pitch_code, release_speed"),
                     note="covering for avg_*: no clustered-row lookups at all"),
    ])


# ------------------------------------------------------------------ E2 composite indexes

def e2_cases():
    w = workload.load("q02")
    return [Case("q02_fast", w.sql, {"pitcher_id": FAST, **Q2_WINDOW}),
            Case("q02_slow", w.sql, {"pitcher_id": SLOW, **Q2_WINDOW}),
            Case("q02_fast_3seasons", w.sql,
                 {"pitcher_id": FAST, "start": "2024-01-01", "end": "2026-12-31", "limit": 20})]


E2 = Experiment(
    "e2", "Single-column vs composite indexes, and column order (Q2)",
    question="Which index design serves 'one pitcher, a date window, fastest first'?",
    runs=[
        Run("no_index", e2_cases()),
        with_indexes("idx_speed", e2_cases(), index("x_speed", "pitch", "release_speed"),
                     note="helps ORDER BY only; the pitcher filter is checked row by row"),
        with_indexes("idx_pitcher", e2_cases(), index("x_pitcher", "pitch", "pitcher_id")),
        with_indexes("idx_pitcher_date", e2_cases(),
                     index("x_pitcher_date", "pitch", "pitcher_id, game_date")),
        with_indexes("idx_pitcher_date_speed", e2_cases(),
                     index("x_pitcher_date_speed", "pitch", "pitcher_id, game_date, release_speed"),
                     note="covering"),
        with_indexes("idx_date_pitcher", e2_cases(),
                     index("x_date_pitcher", "pitch", "game_date, pitcher_id"),
                     note="leading column reversed: date range first"),
        with_indexes("idx_pitcher_speed", e2_cases(),
                     index("x_pitcher_speed", "pitch", "pitcher_id, release_speed"),
                     note="equality then sort column: can supply ORDER BY"),
    ])


# ------------------------------------------------------------------ E3 sorting

E3_TOPN = ("SELECT game_pk, at_bat_number, pitch_number, release_speed FROM pitch "
           "WHERE pitcher_id = %(pitcher_id)s "
           "ORDER BY release_speed DESC, game_pk DESC, at_bat_number DESC, pitch_number DESC "
           "LIMIT 20")
E3_ALL = ("SELECT COUNT(*) FROM (SELECT game_pk, release_speed FROM pitch "
          "WHERE pitcher_id = %(pitcher_id)s ORDER BY release_speed DESC LIMIT 100000) s")

# Sort ~671 K fastballs.  The OFFSET forces MySQL to order (almost) all of
# them, while only one row is sent back to the client.
E3_BIG = ("SELECT game_pk, at_bat_number, pitch_number, release_speed, release_spin_rate, "
          "plate_x, plate_z FROM pitch WHERE pitch_code = 'FF' "
          "ORDER BY release_speed DESC, release_spin_rate DESC, game_pk, at_bat_number, pitch_number "
          "LIMIT 1 OFFSET 600000")
SORT_BUFFERS = [32 * 1024, 256 * 1024, 2 * 1024**2, 16 * 1024**2, 64 * 1024**2]


def e3_order_cases():
    return [Case("topn_fast", E3_TOPN, {"pitcher_id": FAST}),
            Case("topn_slow", E3_TOPN, {"pitcher_id": SLOW}),
            Case("all_fast", E3_ALL, {"pitcher_id": FAST})]


E3 = Experiment(
    "e3", "Sorting: index-provided order and in-memory vs external sort",
    question="When does 'Sort' disappear from the plan, and when does a sort spill to disk?",
    runs=[
        with_indexes("idx_pitcher", e3_order_cases(), index("x_pitcher", "pitch", "pitcher_id"),
                     note="filter by index, sort explicitly"),
        with_indexes("idx_pitcher_speed", e3_order_cases(),
                     index("x_pitcher_speed", "pitch", "pitcher_id, release_speed"),
                     note="rows arrive already ordered"),
        Run("sort_buffer", [Case(f"sort_{b // 1024}KB", E3_BIG, session={"sort_buffer_size": b},
                                 trace=True) for b in SORT_BUFFERS],
            note=f"no index; default sort_buffer_size is 256 KB"),
    ])


# ------------------------------------------------------------------ E4 joins

def e4_cases():
    q4, q5, q9 = (workload.load(k) for k in ("q04", "q05", "q09"))
    return [
        Case("q04_nlj", q4.sql, q4.params),
        Case("q04_hash", patch(q4.sql, "JOIN pitch_type pt", "JOIN pitch_type pt IGNORE INDEX (PRIMARY)"),
             q4.params),
        Case("q05_nlj", q5.sql, q5.params),
        # Hide player's PK AND at_bat's FK indexes on pitcher_id/batter_id:
        # with only the PK hidden, the optimizer drove the join from player
        # through at_bat(pitcher_id) and hash-joined just the batter side.
        Case("q05_hash",
             patch(patch(patch(q5.sql,
                               "FROM at_bat a", "FROM at_bat a IGNORE INDEX (fk_ab_pitcher, fk_ab_batter)"),
                         "JOIN player b ", "JOIN player b IGNORE INDEX (PRIMARY) "),
                   "JOIN player pt ", "JOIN player pt IGNORE INDEX (PRIMARY) "), q5.params),
        Case("q09_game_first", q9.sql, q9.params),
        Case("q09_pitch_first", patch(q9.sql, "SELECT", "SELECT /*+ JOIN_ORDER(p, a, g, t) */"),
             q9.params),
    ]


def e4_reverse_cases():
    q4 = workload.load("q04")
    return [Case("q04_nlj", q4.sql, q4.params),
            Case("q04_type_first", patch(q4.sql, "SELECT", "SELECT /*+ JOIN_ORDER(pt, p) */"),
                 q4.params)]


E4 = Experiment(
    "e4", "Join algorithms and join order",
    question="Nested loop with index lookups vs hash join, and forcing the other join order.",
    runs=[
        Run("baseline", e4_cases(), note="pitch has only PRIMARY"),
        with_indexes("idx_pitch_code", e4_reverse_cases(),
                     index("x_pitch_code", "pitch", "pitch_code"),
                     note="lets pitch_type drive the join into pitch"),
    ])


# ------------------------------------------------------------------ E5 clustered index

# Explicit columns (not *) so the surrogate table's extra `id` column does
# not make its results differ; none of the indexes cover them, so every
# matching row is still fetched from the clustered index.
E5_COLS = ("game_pk, at_bat_number, pitch_number, game_date, pitcher_id, pitch_code, "
           "release_speed, release_spin_rate, plate_x, plate_z, description")
E5_GAME = f"SELECT {E5_COLS} FROM pitch WHERE game_pk = %(game_pk)s"
E5_PITCHER = f"SELECT {E5_COLS} FROM pitch WHERE pitcher_id = %(pitcher_id)s"
E5_SURR_GAME = f"SELECT {E5_COLS} FROM x_pitch_surrogate WHERE game_pk = %(game_pk)s"
E5_SURR_PITCHER = f"SELECT {E5_COLS} FROM x_pitch_surrogate WHERE pitcher_id = %(pitcher_id)s"

E5 = Experiment(
    "e5", "Clustered-index side effects",
    question="What does clustering pitch on (game_pk, at_bat_number, pitch_number) buy, "
             "and what does the 7-byte PK cost every secondary index?",
    runs=[
        Run("baseline", [Case("one_game", E5_GAME, {"game_pk": GAME}),
                         Case("one_pitcher", E5_PITCHER, {"pitcher_id": FAST})]),
        with_indexes("idx_pitcher", [Case("one_game", E5_GAME, {"game_pk": GAME}),
                                     Case("one_pitcher", E5_PITCHER, {"pitcher_id": FAST})],
                     index("x_pitcher", "pitch", "pitcher_id")),
        Run("surrogate_pk",
            [Case("one_game", E5_SURR_GAME, {"game_pk": GAME}),
             Case("one_pitcher", E5_SURR_PITCHER, {"pitcher_id": FAST})],
            setup=["CREATE TABLE x_pitch_surrogate LIKE pitch",
                   "ALTER TABLE x_pitch_surrogate DROP PRIMARY KEY, "
                   "ADD COLUMN id INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY",
                   "INSERT INTO x_pitch_surrogate SELECT p.*, NULL FROM pitch p "
                   "ORDER BY game_pk, at_bat_number, pitch_number",
                   "CREATE INDEX x_s_pitcher ON x_pitch_surrogate (pitcher_id)",
                   "CREATE INDEX x_pitcher ON pitch (pitcher_id)"],
            teardown=["DROP TABLE x_pitch_surrogate", "DROP INDEX x_pitcher ON pitch"],
            analyze=("pitch", "x_pitch_surrogate"),
            note="same rows, 4-byte surrogate PK: no game clustering key, smaller row pointer"),
    ])


# ------------------------------------------------------------------ E6 normalized vs denormalized

Q2_NORMALIZED = """SELECT g.game_date, p.release_speed, p.game_pk, p.at_bat_number, p.pitch_number
FROM at_bat a
JOIN game g ON g.game_pk = a.game_pk
JOIN pitch p ON p.game_pk = a.game_pk AND p.at_bat_number = a.at_bat_number
WHERE a.pitcher_id = %(pitcher_id)s
  AND g.game_date BETWEEN %(start)s AND %(end)s
ORDER BY p.release_speed DESC, p.game_pk DESC, p.at_bat_number DESC, p.pitch_number DESC
LIMIT %(limit)s"""


def e6_cases():
    q2, q9 = workload.load("q02"), workload.load("q09")
    q9_norm = patch(patch(q9.sql, "p.game_date >=", "g.game_date >="), "p.game_date <", "g.game_date <")
    return [Case("q02_denorm", q2.sql, {"pitcher_id": FAST, **Q2_WINDOW}),
            Case("q02_norm", Q2_NORMALIZED, {"pitcher_id": FAST, **Q2_WINDOW}),
            Case("q09_denorm", q9.sql, q9.params),
            Case("q09_norm", q9_norm, q9.params)]


E6 = Experiment(
    "e6", "Normalized vs denormalized access",
    question="What do pitch.game_date and pitch.pitcher_id buy over joining through at_bat and game?",
    runs=[
        Run("baseline", e6_cases(), note="at_bat(pitcher_id) exists as an FK index"),
        with_indexes("best_indexes", e6_cases(),
                     index("x_pitcher_date_speed", "pitch", "pitcher_id, game_date, release_speed"),
                     index("x_game_date", "game", "game_date"),
                     analyze=("pitch", "game"),
                     note="best denormalized index on pitch + date index on game"),
    ])


EXPERIMENTS = {e.key: e for e in (E1, E2, E3, E4, E5, E6)}
