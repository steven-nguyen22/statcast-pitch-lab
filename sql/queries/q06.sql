-- Q6  Pitch selection by count
-- question:    How does pitch selection shift as the count moves from 0-0 to 3-2?
-- exercises:   Aggregation grouped by two small-domain columns (4 x 3 = 12 counts), conditional aggregates
-- selectivity: none — every pitch with a classified type (~99.6 % of pitch)
-- params:      min_pitches=0
--
-- Pitch families:
--   fastball = FF, SI, FC
--   breaking = SL, ST, CU, KC, SV, CS
--   offspeed = CH, FS, FO, SC
--   (KN, EP, FA, PO, UN fall into none of the three; their share is the remainder)
SELECT CONCAT(balls, '-', strikes)                                    AS count_state,
       COUNT(*)                                                       AS pitches,
       ROUND(100 * AVG(pitch_code IN ('FF', 'SI', 'FC')), 1)          AS fastball_pct,
       ROUND(100 * AVG(pitch_code IN ('SL', 'ST', 'CU', 'KC', 'SV', 'CS')), 1) AS breaking_pct,
       ROUND(100 * AVG(pitch_code IN ('CH', 'FS', 'FO', 'SC')), 1)    AS offspeed_pct,
       ROUND(AVG(release_speed), 1)                                   AS avg_velo
FROM pitch
WHERE pitch_code IS NOT NULL
GROUP BY balls, strikes
HAVING COUNT(*) >= %(min_pitches)s
ORDER BY balls, strikes;
