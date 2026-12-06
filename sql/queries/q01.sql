-- Q1  Hardest average fastball
-- question:    Which pitchers threw the hardest average four-seam fastball last season, among those with at least 200?
-- exercises:   Filter, join, GROUP BY, HAVING, ORDER BY, LIMIT
-- selectivity: pitch_code = 'FF' keeps ~31 % of pitch; the season range keeps ~1/3 of that (~224 K rows)
-- params:      pitch_code=FF; season_start=2026-01-01; season_end=2027-01-01; min_pitches=200; limit=20
--
-- The season filter is a half-open range on pitch.game_date (sargable),
-- not YEAR(game_date) = 2026, so an index on game_date can serve it.
SELECT pl.full_name,
       pl.throws,
       COUNT(*)                     AS fastballs,
       ROUND(AVG(p.release_speed), 2) AS avg_velo,
       MAX(p.release_speed)         AS max_velo
FROM pitch p
JOIN player pl ON pl.player_id = p.pitcher_id
WHERE p.pitch_code = %(pitch_code)s
  AND p.game_date >= %(season_start)s
  AND p.game_date <  %(season_end)s
GROUP BY p.pitcher_id, pl.full_name, pl.throws
HAVING COUNT(*) >= %(min_pitches)s
ORDER BY avg_velo DESC
LIMIT %(limit)s;
