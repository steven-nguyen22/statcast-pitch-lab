-- Q7  Highest average exit velocity
-- question:    Which batters have the highest average exit velocity on balls in play?
-- exercises:   NULL-excluding filter, two joins (pitch -> at_bat -> player), GROUP BY, HAVING, sort, LIMIT
-- selectivity: balls in play with tracked launch_speed are ~17 % of pitch; the season range keeps ~1/3 (~125 K rows)
-- params:      season_start=2026-01-01; season_end=2027-01-01; min_bip=200; limit=20
--
-- The batter is not on pitch, so the fact table must reach player through
-- at_bat.  launch_speed IS NOT NULL alone would also keep some foul balls;
-- description = 'hit_into_play' restricts it to balls actually in play.
SELECT pl.full_name,
       pl.bats,
       COUNT(*)                       AS balls_in_play,
       ROUND(AVG(p.launch_speed), 1)  AS avg_exit_velo,
       MAX(p.launch_speed)            AS max_exit_velo,
       ROUND(100 * AVG(p.launch_speed >= 95), 1) AS hard_hit_pct
FROM pitch p
JOIN at_bat a
  ON a.game_pk = p.game_pk
 AND a.at_bat_number = p.at_bat_number
JOIN player pl ON pl.player_id = a.batter_id
WHERE p.description = 'hit_into_play'
  AND p.launch_speed IS NOT NULL
  AND p.game_date >= %(season_start)s
  AND p.game_date <  %(season_end)s
GROUP BY a.batter_id, pl.full_name, pl.bats
HAVING COUNT(*) >= %(min_bip)s
ORDER BY avg_exit_velo DESC
LIMIT %(limit)s;
