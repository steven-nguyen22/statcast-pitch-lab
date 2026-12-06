-- Q4  Swing-and-miss rate by pitch type
-- question:    Which pitch types produce the highest swing-and-miss rate?
-- exercises:   GROUP BY with conditional aggregates over the full fact table, join to a 18-row lookup
-- selectivity: none — every one of the ~2.1 M pitch rows is read
-- params:      min_swings=500
--
-- Definitions (Statcast `description` values):
--   swing = swinging_strike, swinging_strike_blocked, foul, foul_tip,
--           foul_bunt, bunt_foul_tip, missed_bunt, hit_into_play,
--           swinging_pitchout
--   whiff = swinging_strike, swinging_strike_blocked, missed_bunt,
--           swinging_pitchout          (a foul tip is contact, not a whiff)
--   whiff rate = whiffs / swings
SELECT pt.pitch_code,
       pt.pitch_name,
       COUNT(*) AS pitches,
       SUM(p.description IN ('swinging_strike', 'swinging_strike_blocked', 'foul',
                             'foul_tip', 'foul_bunt', 'bunt_foul_tip', 'missed_bunt',
                             'hit_into_play', 'swinging_pitchout'))   AS swings,
       SUM(p.description IN ('swinging_strike', 'swinging_strike_blocked',
                             'missed_bunt', 'swinging_pitchout'))     AS whiffs,
       ROUND(100 * SUM(p.description IN ('swinging_strike', 'swinging_strike_blocked',
                                         'missed_bunt', 'swinging_pitchout'))
                 / SUM(p.description IN ('swinging_strike', 'swinging_strike_blocked', 'foul',
                                         'foul_tip', 'foul_bunt', 'bunt_foul_tip', 'missed_bunt',
                                         'hit_into_play', 'swinging_pitchout')), 1) AS whiff_pct
FROM pitch p
JOIN pitch_type pt ON pt.pitch_code = p.pitch_code
GROUP BY pt.pitch_code, pt.pitch_name
HAVING swings >= %(min_swings)s
ORDER BY whiff_pct DESC;
