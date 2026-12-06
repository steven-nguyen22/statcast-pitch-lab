-- =====================================================================
--  Run once by etl/load.py after the last season is transformed.
-- =====================================================================
USE statcast;

-- Batting side: a player seen batting from both sides is a switch-hitter.
UPDATE player p
JOIN (
    SELECT player_id, IF(COUNT(*) > 1, 'S', MAX(side)) AS side
    FROM stg_hand
    WHERE role = 'B'
    GROUP BY player_id
) AS h ON h.player_id = p.player_id
SET p.bats = h.side;

-- Throwing arm.  No pitcher in the data throws with both arms; if one ever
-- does, MAX picks 'R' and the load report flags the player.
UPDATE player p
JOIN (
    SELECT player_id, MAX(side) AS side
    FROM stg_hand
    WHERE role = 'P'
    GROUP BY player_id
) AS h ON h.player_id = p.player_id
SET p.throws = h.side;

-- Staging is scaffolding: drop it so table and index sizes measured in
-- the experiments cover only the real schema.
DROP TABLE stg_pitch;
DROP TABLE stg_hand;

ANALYZE TABLE team, player, pitch_type, game, at_bat, pitch;
