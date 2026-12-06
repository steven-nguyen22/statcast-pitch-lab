-- Q8  Who throws a rare pitch type, and how well
-- question:    Who throws the rarest pitch types, and how effective are they?
-- exercises:   Highly selective equality filter, join, aggregation
-- selectivity: pitch_code = 'CS' keeps 648 of 2.14 M rows (0.03 %); compare 'FF' at 671 K (31 %)
-- params:      pitch_code=CS; min_pitches=10
--
-- The same query with pitch_code=FF is the common-value end of
-- Experiment 1.  Swing / whiff definitions match Q4.
SELECT pl.full_name,
       pl.throws,
       COUNT(*)                               AS pitches,
       ROUND(AVG(p.release_speed), 1)         AS avg_velo,
       ROUND(AVG(p.release_spin_rate))        AS avg_spin,
       ROUND(100 * SUM(p.description IN ('swinging_strike', 'swinging_strike_blocked',
                                         'missed_bunt', 'swinging_pitchout'))
                 / NULLIF(SUM(p.description IN ('swinging_strike', 'swinging_strike_blocked',
                                                'foul', 'foul_tip', 'foul_bunt', 'bunt_foul_tip',
                                                'missed_bunt', 'hit_into_play',
                                                'swinging_pitchout')), 0), 1) AS whiff_pct,
       ROUND(AVG(p.est_woba), 3)              AS est_woba_on_contact
FROM pitch p
JOIN player pl ON pl.player_id = p.pitcher_id
WHERE p.pitch_code = %(pitch_code)s
GROUP BY p.pitcher_id, pl.full_name, pl.throws
HAVING COUNT(*) >= %(min_pitches)s
ORDER BY pitches DESC, p.pitcher_id;
