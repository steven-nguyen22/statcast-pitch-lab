-- Q9  Home vs road fastball velocity by pitching staff
-- question:    Does a pitching staff throw harder at home than on the road?
-- exercises:   Four-table join reaching team through at_bat and game, conditional aggregation, grouped comparison
-- selectivity: pitch_code = 'FF' in one season (~224 K pitch rows), each joined to at_bat and game
-- params:      pitch_code=FF; season_start=2026-01-01; season_end=2027-01-01
--
-- Which team is pitching is not stored anywhere directly: in the top of an
-- inning the home team is in the field, in the bottom the away team is.
-- So the pitching team is IF(inning_topbot = 'Top', home_team, away_team),
-- which needs at_bat (half-inning) and game (the two teams).
SELECT t.team_code,
       t.team_name,
       COUNT(*)                                                         AS fastballs,
       ROUND(AVG(CASE WHEN a.inning_topbot = 'Top' THEN p.release_speed END), 2) AS home_velo,
       ROUND(AVG(CASE WHEN a.inning_topbot = 'Bot' THEN p.release_speed END), 2) AS road_velo,
       ROUND(AVG(CASE WHEN a.inning_topbot = 'Top' THEN p.release_speed END)
           - AVG(CASE WHEN a.inning_topbot = 'Bot' THEN p.release_speed END), 2) AS home_minus_road
FROM pitch p
JOIN at_bat a
  ON a.game_pk = p.game_pk
 AND a.at_bat_number = p.at_bat_number
JOIN game g ON g.game_pk = p.game_pk
JOIN team t ON t.team_code = IF(a.inning_topbot = 'Top', g.home_team, g.away_team)
WHERE p.pitch_code = %(pitch_code)s
  AND p.game_date >= %(season_start)s
  AND p.game_date <  %(season_end)s
GROUP BY t.team_code, t.team_name
ORDER BY home_minus_road DESC;
