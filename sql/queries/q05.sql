-- Q5  Batter hand vs pitcher hand
-- question:    How do left-handed batters fare against left- versus right-handed pitchers (and every other combination)?
-- exercises:   Self-join of player through at_bat (as batter and as pitcher), grouping on two attributes
-- selectivity: every completed plate appearance (~550 K at_bat rows), each joined to player twice
-- params:      min_pa=1000
--
-- player appears twice: b (the batter) and pt (the pitcher).  bats is the
-- player's listed side, so switch-hitters form their own 'S' group (the
-- side they actually stood on in each PA is at_bat.stand).
--
-- Outcomes come from at_bat.events.  'truncated_pa' (inning ended on a
-- baserunning play) is not a plate appearance.
--   hit = single, double, triple, home_run
--   not an at-bat = walk, intent_walk, hit_by_pitch, sac_fly, sac_bunt,
--                   sac_fly_double_play, catcher_interf
SELECT b.bats                                                AS batter_bats,
       pt.throws                                             AS pitcher_throws,
       COUNT(*)                                              AS pa,
       ROUND(SUM(a.events IN ('single', 'double', 'triple', 'home_run'))
             / SUM(a.events NOT IN ('walk', 'intent_walk', 'hit_by_pitch', 'sac_fly',
                                    'sac_bunt', 'sac_fly_double_play', 'catcher_interf')), 3)
                                                             AS batting_avg,
       ROUND(100 * AVG(a.events = 'strikeout'), 1)           AS k_pct,
       ROUND(100 * AVG(a.events IN ('walk', 'intent_walk')), 1) AS bb_pct,
       ROUND(100 * AVG(a.events = 'home_run'), 2)            AS hr_pct
FROM at_bat a
JOIN player b  ON b.player_id  = a.batter_id
JOIN player pt ON pt.player_id = a.pitcher_id
WHERE a.events IS NOT NULL
  AND a.events <> 'truncated_pa'
GROUP BY b.bats, pt.throws
HAVING COUNT(*) >= %(min_pa)s
ORDER BY b.bats, pt.throws;
