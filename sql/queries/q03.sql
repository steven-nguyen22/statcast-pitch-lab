-- Q3  A starter's velocity by inning
-- question:    How does a starter's average fastball velocity change from the first inning to the sixth and beyond?
-- exercises:   Join (pitch -> at_bat for the inning), aggregation grouped by inning, ordering
-- selectivity: one pitcher, one pitch type, one season: ~1-2 K pitch rows, each probing at_bat by PK
-- params:      pitcher_id=694819; pitch_code=FF; season_start=2026-01-01; season_end=2027-01-01
--
-- inning lives on at_bat, so this joins the fact table to its parent on
-- the identifying key (game_pk, at_bat_number) — the PK of at_bat.
SELECT a.inning,
       COUNT(*)                       AS pitches,
       COUNT(DISTINCT p.game_pk)      AS games,
       ROUND(AVG(p.release_speed), 2) AS avg_velo,
       MAX(p.release_speed)           AS max_velo
FROM pitch p
JOIN at_bat a
  ON a.game_pk = p.game_pk
 AND a.at_bat_number = p.at_bat_number
WHERE p.pitcher_id = %(pitcher_id)s
  AND p.pitch_code = %(pitch_code)s
  AND p.game_date >= %(season_start)s
  AND p.game_date <  %(season_end)s
GROUP BY a.inning
ORDER BY a.inning;
