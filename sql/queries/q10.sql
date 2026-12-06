-- Q10 League fastball velocity by month
-- question:    How did league-wide average fastball velocity trend month by month across the three seasons?
-- exercises:   Date grouping over the full fact table, ordered output
-- selectivity: pitch_code = 'FF' keeps ~31 % (~671 K rows) across all three seasons
-- params:      pitch_code=FF
--
-- Grouping on YEAR()/MONTH() of game_date is an expression, so an index
-- on game_date can supply rows in order but cannot make the GROUP BY free
-- of a temporary table on its own.
SELECT YEAR(game_date)                AS season,
       MONTH(game_date)               AS month,
       COUNT(*)                       AS fastballs,
       ROUND(AVG(release_speed), 2)   AS avg_velo
FROM pitch
WHERE pitch_code = %(pitch_code)s
GROUP BY YEAR(game_date), MONTH(game_date)
ORDER BY season, month;
