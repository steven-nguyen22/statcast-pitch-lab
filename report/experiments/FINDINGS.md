# Physical-design experiments: findings

**Setup.** MySQL 8.4.13, InnoDB, 16 KB pages, 1.1 GB buffer pool (the whole
database fits, so every measurement is a warm, in-memory one).
`pitch` = 2,141,219 rows; the baseline has only its PRIMARY KEY
(`sql/04_experiment_baseline.sql`).

**Method.** Each design is created, then `ANALYZE TABLE`, then each query is
run 3 times to warm up, timed 3 times (the median is reported), run once more
between two `SHOW SESSION STATUS` snapshots to count rows read, then run under
`EXPLAIN ANALYZE`. Then the design is dropped. Every design returned
byte-identical results for every query (`result_ok` in each `results.csv`).

**Reproduce.** `python bench/run_experiment.py --all` (about 10 min). Raw
numbers are in `eN/results.csv`, plans in `eN/plans/`, and sizes in
`eN/index_sizes.csv`.

---

## E1: Selectivity and the optimizer's index decision

`SELECT COUNT(*), AVG(release_speed) FROM pitch WHERE pitch_code = ?`, the
same query with nine different constants.

| code | rows | share | no index | idx(pitch_code), optimizer's choice | idx forced | idx(pitch_code, release_speed), covering |
|---|---:|---:|---:|---:|---:|---:|
| CS | 648 | 0.03 % | 406 ms | **1.4 ms** | 1.4 | 0.9 |
| FO | 1,351 | 0.06 % | 425 | 2.2 | 2.1 | 1.1 |
| SV | 10,448 | 0.49 % | 408 | 13.8 | 14.3 | 3.4 |
| KC | 37,654 | 1.8 % | 419 | 50.5 | 51.1 | 10.0 |
| FS | 68,174 | 3.2 % | 415 | 89.6 | 91.6 | 16.3 |
| CU | 135,668 | 6.3 % | 413 | 176 | 169 | 31.1 |
| CH | 225,539 | 10.5 % | 414 | 281 | 279 | 51.0 |
| SI | 340,802 | 15.9 % | 425 | 402 | 404 | 75.4 |
| FF | 671,501 | 31.4 % | **450** | **734** | 727 | 144 |

- **The proposal predicted that MySQL would fall back to a full scan for FF. It
  did not.** The optimizer used the index for every constant; the "optimizer's
  choice" and "forced" columns are the same plan. For FF that was the wrong
  choice: the index path took 734 ms against 450 ms for the full scan.
- **The real crossover is about 16 % selectivity.** At SI the index and the
  scan are roughly even (402 vs 425 ms). Above that the scan wins. The
  index's cost grows linearly with the number of matching rows (about 1.1 µs
  each), while the scan's cost is flat at about 410 ms.
- **Why the optimizer got it wrong:** for FF it costed the index path at
  116,809 (for an estimated 1.06 M rows) and the scan at 216,110 (2.13 M rows).
  That works out to about 0.11 per row for both. In other words, it prices a
  row reached through a secondary index about the same as a row read by the
  scan, and does not charge for the extra clustered-index lookup each one
  needs. With the table in the buffer pool that lookup is cheap but not free:
  a row through the index costs about 1.1 µs here, against about 0.19 µs per
  scanned row (410 ms / 2.14 M), roughly 6× as much.
- **The covering index shows where the cost is.** `(pitch_code,
  release_speed)` answers the query without touching the table. Once more
  than about 1 % of rows match, it is about 5× faster than the plain index,
  and it is still 3× faster than the scan for FF. The cost of the plain index was the per-row
  clustered lookup, not the index search itself.
- **Q8 adds an access-order effect.** For FF (Q8 needs columns no index
  covers), `idx(pitch_code)` took 1,652 ms but `idx(pitch_code,
  release_speed)` took 2,577 ms, with the same rows matched. In
  `idx(pitch_code)`, entries with equal keys are stored in primary-key order,
  so the lookups walk the clustered index in order. With `release_speed` in
  the key, the lookups happen in velocity order and jump all over the table.

## E2: Single-column vs composite indexes (Q2)

Q2: one pitcher, 2026-04-01..06-30, the 20 fastest pitches.
**Fast** = Misiorowski (about 100.6 mph, 1,382 rows in the window).
**Slow** = Cantillo (about 84.9 mph, 1,373 rows). They have almost the same
number of rows; the difference is where they sit in velocity order.

| index | fast | slow | rows read (fast / slow) | sort step? |
|---|---:|---:|---:|---|
| none | 487 ms | 477 ms | 2.14 M / 2.14 M | yes |
| (release_speed) | **1.0** | **1,345** | 109 / 549,080 | no |
| (pitcher_id) | 5.1 | 6.6 | 3,815 / 5,101 | yes |
| (pitcher_id, game_date) | 3.0 | 3.0 | 1,383 / 1,374 | yes |
| (pitcher_id, game_date, release_speed), covering | 1.8 | 1.8 | 1,383 / 1,374 | yes |
| (game_date, pitcher_id) | 490 | 486 | 2.14 M (not used) | yes |
| **(pitcher_id, release_speed)** | **1.3** | **1.5** | 54 / 115 | **no** |

- **`(release_speed)` depends entirely on who the pitcher is.** MySQL reads
  the index from the fastest pitch down and stops after 20 matches. For the
  hardest thrower in baseball that is 109 entries. For a soft-tosser it is
  549,080 entries, each followed by a clustered lookup, which makes it **2.8×
  slower than having no index**. The optimizer estimated reading **20 rows**
  (cost 2.01) for both pitchers, because it assumes matching rows are spread
  evenly through the order.
- **Column order matters.** `(game_date, pitcher_id)` was never used: a
  three-month date range is roughly 15 % of the table, so it is not selective
  enough to lead the index, as the proposal predicted.
- **The covering index still sorts.** `(pitcher_id, game_date,
  release_speed)` is the fastest of the filter-first designs, but because
  the date condition is a range, rows come out in date order and have to be
  sorted by velocity afterwards.
- **`(pitcher_id, release_speed)` is the best design:** equality on the
  leading column, then the sort column. MySQL reads the index backwards,
  checks the date as a filter, and stops after 20 rows. It even provides the
  primary-key tie-breaker, because InnoDB stores the primary key at the end
  of every secondary index (index extensions).

## E3: Sorting

**Index-provided order.** For `WHERE pitcher_id = ? ORDER BY release_speed DESC LIMIT 20`:

| index | fast | slow | rows read | sort step? |
|---|---:|---:|---:|---|
| (pitcher_id) | 5.0 ms | 6.3 ms | 3,815 / 5,101 | yes |
| (pitcher_id, release_speed) | 0.9 ms | 0.9 ms | 20 / 20 | **no** |

When the sort column is the next index column after an equality, the sort
step disappears and the LIMIT stops the scan after exactly 20 rows.

**Sorting in memory vs spilling to disk.** This test sorts about 671 K
fastballs by (velocity, spin) and keeps the row at OFFSET 600,000, with no
index. Only `sort_buffer_size` changes.

| sort_buffer_size | time | merge passes | chunks spilled to disk | peak sort memory |
|---|---:|---:|---:|---:|
| 32 KB | 964 ms | 247 | 1,483 | 33 KB |
| 256 KB (default) | 916 ms | 32 | 191 | 256 KB |
| 2 MB | 914 ms | 4 | 24 | 2 MB |
| 16 MB | 933 ms | 1 | 3 | 16 MB |
| 64 MB | 985 ms | 0 | 0 | 45 MB (all in memory) |

- **Below 45 MB the sort is external,** as described in class: sorted runs are
  written to temporary files and combined in merge passes, and the number of
  passes falls as the buffer grows (247 → 32 → 4 → 1 → 0).
- **On this machine, spilling costs almost nothing.** The worst case is only
  5 % slower than the default, and the fully in-memory sort is the slowest. The
  temporary files never leave the operating system's file cache, and about
  440 ms of each run is the table scan. A 64 MB buffer also has to be
  allocated and filled. The I/O cost of an external merge sort only shows up
  when the spill files really reach disk.

## E4: Join algorithms and join order

| query | plan | time | rows read |
|---|---|---:|---:|
| Q4 pitch ⋈ pitch_type | nested loop: scan pitch, PK lookup into pitch_type for each row (MySQL's choice) | 3,805 ms | 5.71 M |
| Q4 | **hash join** (`IGNORE INDEX (PRIMARY)` on pitch_type) | **2,810 ms** | 4.27 M |
| Q4 with idx(pitch_code) | nested loop driven from pitch_type, index lookups into pitch (MySQL's choice) | 4,438 ms | 4.27 M |
| Q5 at_bat ⋈ player ⋈ player | nested loop, two PK lookups per at-bat (MySQL's choice) | 1,124 ms | 1.79 M |
| Q5 | **hash join, both sides** (player PK and at_bat's FK indexes hidden) | **776 ms** | 1.10 M |
| Q9 4-way join | driven from `game` (MySQL's choice) | 978 ms | 2.52 M |
| Q9 | `JOIN_ORDER(p, a, g, t)`, driven from pitch | 972 ms | 2.51 M |

- **A hash join beats 2.13 M index lookups into an 18-row table by 26 %.**
  MySQL only considers a hash join when no index fits the join condition, so
  the primary key on `pitch_type` pushed it into the slower nested loop. The
  hash join builds a hash table from the 18 `pitch_type` rows once and probes
  it with all 2.14 M pitches.
- **Adding an index made Q4 slower.** With `idx(pitch_code)` available, the
  optimizer switched to starting from `pitch_type` and probing `pitch` through
  the new index 18 times, about 118 K rows each. That is 17 % slower than the
  no-index plan and 58 % slower than the hash join. Every row is still a
  secondary-index lookup plus a clustered lookup, the same cost as in E1.
- **For Q5 the hash join is 31 % faster** (776 vs 1,124 ms) than MySQL's
  choice of 1.1 M primary-key lookups into `player`. To get a pure hash join
  we had to hide both `player`'s primary key and `at_bat`'s foreign-key
  indexes: with only the primary key hidden, the optimizer drove the join
  from `player` through `at_bat(pitcher_id)` instead. Unlike Q4, MySQL built
  the hash tables from the large side (the 549 K filtered at-bats) and probed
  them with the 2,075-row `player` table. That is the opposite of the usual
  rule of building on the smaller input, and it still won comfortably here
  because everything fits in memory.
- **Q9's join order makes no real difference** (978 vs 972 ms). Both orders
  end up reading every pitch: starting from `game` reads each game's pitches
  as one primary-key range, but the date filter is on `pitch.game_date`, so
  the 2024 and 2025 games are visited too (see E6).

## E5: Side effects of the clustered index

| query | PK (game_pk, at_bat_number, pitch_number) | + idx(pitcher_id) | 4-byte surrogate PK + idx(pitcher_id) |
|---|---:|---:|---:|
| every pitch of one game (311 rows) | **6.1 ms**, PK range, 311 reads | 5.7 ms | **772 ms**, full scan, 2.14 M reads |
| every pitch of one pitcher (3,815 rows) | 765 ms, full scan | 50.7 ms | 48.1 ms |

| structure | size | bytes per row |
|---|---:|---:|
| `pitch` clustered index (the table) | 218.8 MB | 107.2 |
| surrogate-key copy, clustered index | 227.8 MB | 111.5 |
| idx(pitcher_id) with the 7-byte composite PK as pointer | 39.6 MB | 19.4 |
| idx(pitcher_id) with the 4-byte surrogate as pointer | 32.5 MB | 15.9 |

- **Clustering on the natural key makes "everything in one game" free.** The
  311 pitches are adjacent on disk and read as one range with no secondary
  index. With a surrogate key the same question becomes a full scan, about
  127× slower, and would need its own index on `game_pk`.
- **The proposal's claim that every secondary index carries the 7-byte key is
  confirmed.** The same `pitcher_id` index is 3.5 bytes per row larger with
  the composite key, which matches the 3 extra bytes of pointer plus record
  overhead. That is 22 % larger (7.1 MB on this index) and applies to every
  secondary index. Of the 19.4 bytes per entry, only 4 are the indexed value.
- **The surrogate table is larger overall** (+9 MB): its clustered rows still
  carry all three natural-key columns, plus the 4-byte id.
- **One pitcher's 3,815 rows take 51 ms through a secondary index** (about
  13 µs each), because each row reached through a secondary index needs its
  own descent of the clustered index. A game's rows need one descent and
  then a sequential read.

## E6: Normalized vs denormalized access

Q2 written with the denormalized columns (`pitch.pitcher_id`,
`pitch.game_date`) vs through `at_bat ⋈ game`; Q9 filtered on
`pitch.game_date` vs `game.game_date`. Both forms returned identical results.

| query | baseline | with indexes¹ |
|---|---:|---:|
| Q2 denormalized (pitch only) | 478 ms (full scan) | **1.7 ms** |
| Q2 normalized (at_bat → game → pitch) | **2.8 ms** | 2.9 ms |
| Q9 date on `pitch` | 1,003 ms | 1,017 ms |
| Q9 date on `game` | **574 ms** | 576 ms |

¹ `pitch(pitcher_id, game_date, release_speed)` and `game(game_date)`.

- **The normalized Q2 starts with an index it gets for free.** InnoDB built
  `at_bat(pitcher_id)` for the foreign key, so the join path reads the
  pitcher's at-bats from that index, then each one's game and pitches by
  primary key (2,721 rows read in total), with no extra design work. The denormalized form needs a new 56 MB index on
  `pitch` to beat it, and then wins only by 1.2 ms.
- **What the denormalization costs:** 7 bytes per pitch (DATE 3 + INT 4),
  about 15 MB on 2.14 M rows, plus the 56 MB index. In return, Q2 needs one
  table instead of three, and the sort-free `(pitcher_id, release_speed)`
  design from E2 becomes possible.
- **For Q9 the normalized filter is faster** (−43 %). Filtering on
  `game.game_date` removes two thirds of the games *before* their pitches
  are read (1.09 M rows read instead of 2.51 M). A filter on the
  denormalized `pitch.game_date` cannot be applied until each pitch has been
  read. An index on `game(game_date)` adds nothing: scanning 7,288 game rows
  is already negligible.
- **Conclusion:** denormalizing helps when it lets one table and one
  composite index answer the query (Q2). It hurts when the parent table is
  the better place to filter (Q9).

---

## Summary for the report

1. The optimizer does not reliably avoid a non-selective index: it used
   `idx(pitch_code)` up to 31 % selectivity, while the measured break-even
   is about 16 %.
2. The per-row clustered lookup, not the index search, is what makes a
   secondary index expensive. Covering indexes remove it (E1: 5×), and the
   order of the lookups also matters (Q8: 1.6×).
3. Put equality columns first, then the sort column:
   `(pitcher_id, release_speed)` removed the sort step and read 54 rows
   instead of 1,383 (E2).
4. An ordering index with LIMIT is fast or slow depending on the data
   distribution: 1 ms or 1,345 ms for the same query with a different
   pitcher, and the optimizer cannot tell the two apart.
5. An external merge sort happens at the default `sort_buffer_size` but
   costs little while the spill files stay in the OS cache.
6. A hash join beat the optimizer's nested-loop choice by 26 % (Q4) and
   31 % (Q5), and adding an index made Q4 17 % slower.
7. The natural composite primary key gives game-level access for free (127×
   faster than a surrogate key) and costs 3.5 bytes per entry in every
   secondary index.
8. Denormalizing paid off for Q2, but filtering Q9 on the denormalized
   date made it 75 % slower than filtering on `game`.
