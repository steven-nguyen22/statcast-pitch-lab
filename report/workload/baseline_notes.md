# Workload baseline: observations

State: full three-season load (2,141,219 pitches) after
`sql/04_experiment_baseline.sql`, so `pitch` has only its PRIMARY KEY.
`at_bat` and `game` still carry the indexes InnoDB built for their foreign
keys (`at_bat.pitcher_id`, `batter_id`, `on_1b..3b`; `game.home_team`,
`away_team`). Timings and plans: `summary.md` and `qNN_explain.txt`.

## What each plan does with no secondary indexes

| Query | Access to `pitch` | Rows read → kept | Note |
|---|---|---|---|
| Q1 | full scan | 2.14 M → ~219 K FF in 2026 | NLJ to player by PK, temp-table GROUP BY, sort |
| Q2 | full scan | 2.14 M → 1,382 | **0.06 % of rows survive.** Main target for Experiments 2 and 3 |
| Q3 | full scan | 2.14 M → ~1.7 K | then PK probes into `at_bat` |
| Q4 | full scan | 2.14 M → 2.13 M | **2.13 M single-row PK lookups into an 18-row table**, slowest query (~4 s) |
| Q5 | `at_bat` full scan | 550 K → 549 K | two PK lookups into `player` per row (the self-join) |
| Q6 | full scan | 2.14 M → 2.13 M | 12 groups |
| Q7 | full scan | 2.14 M → ~125 K | two-level NLJ, pitch → at_bat → player |
| Q8 | full scan | 2.14 M → 648 | **0.03 % kept.** With an index on `pitch_code` it should be the clearest win in Experiment 1 |
| Q9 | **driven from `game`** | 7,288 games → PK range on pitch | see below |
| Q10 | full scan | 2.14 M → 671 K | 21 month groups |

## Worth writing up

1. **Q9 shows the clustered index at work (Experiment 5).** With no index on
   `pitch.game_date` or `pitch_code`, the optimizer does not scan `pitch`.
   It scans the 7,288-row `game` table and, for each game, reads that
   game's pitches as one contiguous PRIMARY KEY range (`game_pk` is the
   leading key column, ~294 rows per game). The date filter is on the
   denormalized `p.game_date`, so it cannot be pushed down to `game`: all
   three seasons' games are visited, and two thirds of the pitches read are
   discarded. Filtering on `g.game_date` instead (the normalized form) would
   let the optimizer cut `game` first, which is a direct comparison for the
   normalized-vs-denormalized experiment.

2. **Q4 is a nested-loop join against a tiny table.** MySQL chose a nested
   loop with a PRIMARY KEY lookup into `pitch_type` for every one of the
   2.13 M rows (~1.4 s of the join), because an index exists. A hash join
   builds an 18-row hash table once. Experiment 4 can force it by hiding
   the index (`IGNORE INDEX` / `NO_INDEX`) and compare. The remaining time
   is the temp-table aggregation evaluating the `IN (...)` lists.

3. **Q2 and Q8 read 2.14 M rows to keep about 1 K.** These are the
   high-selectivity end of the workload, and an index should make them
   100× faster or more. Q4, Q6 and Q10 keep nearly every row, so an index
   is not expected to help them. Q1 and Q7 are in between.

4. **Q2's sort remains even with the planned covering index.** The date
   filter is a range, so `(pitcher_id, game_date, release_speed)` returns
   rows in date order, not velocity order. Expect "Sort" to stay in the
   plan; `(pitcher_id, release_speed)` with the date checked as a filter is
   the variant that can remove it (Experiment 3).

5. **EXPLAIN ANALYZE timings run 10–20 % above client timings,** from the
   per-row instrumentation. Compare EXPLAIN time with EXPLAIN time and
   client time with client time, never one against the other.
