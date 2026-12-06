-- =====================================================================
--  PHYSICAL DESIGN EXPERIMENTS — design notes
--  (moved out of the original schema.sql so the baseline load has PK/FK
--  only).  Section 5 turns each block into a script run by
--  bench/run_experiment.py: create index -> ANALYZE TABLE -> 3 warm runs
--  -> EXPLAIN ANALYZE -> drop index.
-- =====================================================================

-- --- Experiment 1: selectivity and the optimizer's index decision -----
-- Same query shape, same index, different constants.
-- 2024 regular-season shares: FF 31.85 %, SL 14.69 %, SV 0.52 %,
-- CS 0.009 %  (~3,500x spread; CS is rarer than the sample suggested).
--   CREATE INDEX idx_pitch_code ON pitch (pitch_code);
--   SELECT AVG(release_speed) FROM pitch WHERE pitch_code = 'CS';  -- rare   -> index
--   SELECT AVG(release_speed) FROM pitch WHERE pitch_code = 'FF';  -- common -> likely full scan
-- Also sweep the codes in between to locate the crossover point.

-- --- Experiment 2: composite index, column order, covering (Q2) -------
-- One pitcher, a date window, ORDER BY release_speed DESC LIMIT n.
-- pitch.pitcher_id and pitch.game_date are denormalized, so on pitch:
--   (none)
--   CREATE INDEX idx_speed               ON pitch (release_speed);
--   CREATE INDEX idx_pitcher_date        ON pitch (pitcher_id, game_date);
--   CREATE INDEX idx_pitcher_date_speed  ON pitch (pitcher_id, game_date, release_speed);
--   CREATE INDEX idx_date_pitcher        ON pitch (game_date, pitcher_id);
-- Normalized variant: same question via pitch JOIN at_bat JOIN game,
-- with indexes on at_bat (pitcher_id) and game (game_date).
-- Compare plan shape, rows examined, time, and index storage.

-- --- Experiment 3: sorting -------------------------------------------
-- ORDER BY release_speed DESC LIMIT 20 with and without the trailing
-- index column; look for "Using filesort" disappearing.  Shrink
-- sort_buffer_size and watch Sort_merge_passes to see the spill to disk.

-- --- Experiment 4: join algorithms ------------------------------------
-- pitch (2.1 M) -> pitch_type (18), at_bat (552 K) -> player (~1.9 K),
-- pitch -> at_bat.  Compare MySQL's choice with STRAIGHT_JOIN orders and
-- join hints; relate to nested-loop vs hash join.

-- --- Experiment 5: clustered-index side effects -----------------------
-- (i)  "every pitch in one game" is a PK range scan with no secondary index;
-- (ii) every secondary index carries the 7-byte PK as its row pointer.
-- Measure with INFORMATION_SCHEMA.TABLES and mysql.innodb_index_stats.
