-- Q2  A pitcher's fastest pitches in a date range
-- question:    For one pitcher over a given date range, what were their fastest pitches?
-- exercises:   Equality + range filter on two columns, sort on a third, LIMIT
-- selectivity: pitcher_id keeps ~0.1 % of pitch (~1-3 K rows per pitcher over 3 seasons); the date range narrows further
-- params:      pitcher_id=694819; start=2026-04-01; end=2026-06-30; limit=20
--
-- The headline query for Experiments 2 and 3.  It reads ONLY pitch
-- (pitcher_id and game_date are denormalized onto it), and it selects only
-- columns that an index on (pitcher_id, game_date, release_speed) carries —
-- the PK columns ride along in every InnoDB secondary index — so that
-- index is covering.  Note the date filter is a RANGE: even with that
-- index the rows come out ordered by game_date, not release_speed, so a
-- sort is still expected.  Experiment 3 tests (pitcher_id, release_speed).
--
-- The PK columns break ties so every plan returns the same 20 rows.  All
-- DESC: a backward scan of (pitcher_id, release_speed) — which InnoDB
-- extends with the PK — produces exactly this order.
SELECT game_date,
       release_speed,
       game_pk,
       at_bat_number,
       pitch_number
FROM pitch
WHERE pitcher_id = %(pitcher_id)s
  AND game_date BETWEEN %(start)s AND %(end)s
ORDER BY release_speed DESC, game_pk DESC, at_bat_number DESC, pitch_number DESC
LIMIT %(limit)s;
