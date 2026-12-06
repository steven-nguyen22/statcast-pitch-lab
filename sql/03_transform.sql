-- =====================================================================
--  Transform one season from stg_pitch into the normalized tables.
--  Run by etl/load.py once per season, after the staging load and after
--  load.py has inserted that season's players (names need Python).
--
--  Parent-first, so every FK validates on insert:
--      pitch_type -> game -> at_bat -> pitch
--  NULLIF(col, '') turns the feed's empty cells into NULL; the VARCHAR
--  values are otherwise converted by assignment to the typed columns.
-- =====================================================================
USE statcast;

-- 1. Regular season only.  The export also contains spring training ('S')
--    and postseason games.
DELETE FROM stg_pitch WHERE game_type <> 'R';


-- 2. Any pitch code this season that the seed list does not have.
INSERT INTO pitch_type (pitch_code, pitch_name)
SELECT s.pitch_type, MAX(s.pitch_name)
FROM stg_pitch s
LEFT JOIN pitch_type t ON t.pitch_code = s.pitch_type
WHERE s.pitch_type <> '' AND t.pitch_code IS NULL
GROUP BY s.pitch_type;


-- 3. Handedness observations, finalized into player after the last season.
INSERT INTO stg_hand (player_id, role, side)
SELECT h.player_id, h.role, h.side
FROM (
    SELECT DISTINCT batter  AS player_id, 'B' AS role, stand    AS side FROM stg_pitch
    UNION
    SELECT DISTINCT pitcher AS player_id, 'P' AS role, p_throws AS side FROM stg_pitch
) AS h
ON DUPLICATE KEY UPDATE side = h.side;


-- 4. game: one row per game_pk.  A suspended game resumed on a later day
--    has pitches on two dates; game_date keeps the day it started, while
--    pitch.game_date keeps the actual date of each pitch.
INSERT INTO game (game_pk, game_date, game_year, game_type,
                  home_team, away_team, final_home_score, final_away_score)
SELECT game_pk,
       MIN(game_date),
       MIN(game_year),
       MIN(game_type),
       MIN(home_team),
       MIN(away_team),
       MAX(CAST(NULLIF(post_home_score, '') AS UNSIGNED)),
       MAX(CAST(NULLIF(post_away_score, '') AS UNSIGNED))
FROM stg_pitch
GROUP BY game_pk;


-- 5. at_bat: situation from the FIRST pitch of the plate appearance
--    (the state when it began); participants and outcome from the LAST
--    pitch (who was in when it ended).  Both lookups are PK probes into
--    stg_pitch.
INSERT INTO at_bat (game_pk, at_bat_number, pitcher_id, batter_id,
                    stand, p_throws, inning, inning_topbot, outs_when_up,
                    events, on_1b, on_2b, on_3b, bat_score, fld_score,
                    if_alignment, of_alignment)
SELECT k.game_pk,
       k.at_bat_number,
       l.pitcher,
       l.batter,
       l.stand,
       l.p_throws,
       f.inning,
       f.inning_topbot,
       f.outs_when_up,
       NULLIF(l.events, ''),
       NULLIF(f.on_1b, ''),
       NULLIF(f.on_2b, ''),
       NULLIF(f.on_3b, ''),
       NULLIF(f.bat_score, ''),
       NULLIF(f.fld_score, ''),
       NULLIF(f.if_fielding_alignment, ''),
       NULLIF(f.of_fielding_alignment, '')
FROM (
    SELECT game_pk, at_bat_number,
           MIN(pitch_number) AS first_pitch,
           MAX(pitch_number) AS last_pitch
    FROM stg_pitch
    GROUP BY game_pk, at_bat_number
) AS k
JOIN stg_pitch f
  ON f.game_pk = k.game_pk AND f.at_bat_number = k.at_bat_number
 AND f.pitch_number = k.first_pitch
JOIN stg_pitch l
  ON l.game_pk = k.game_pk AND l.at_bat_number = k.at_bat_number
 AND l.pitch_number = k.last_pitch;


-- 6. pitch: the fact table.
INSERT INTO pitch (game_pk, at_bat_number, pitch_number,
                   game_date, pitcher_id, pitch_code,
                   release_speed, effective_speed, release_spin_rate,
                   release_extension, release_pos_x, release_pos_z,
                   spin_axis, arm_angle, pfx_x, pfx_z,
                   plate_x, plate_z, zone, sz_top, sz_bot,
                   balls, strikes, description, pitch_result,
                   launch_speed, launch_angle, hit_distance_sc, bb_type,
                   est_woba, bat_speed, swing_length, delta_run_exp)
SELECT game_pk, at_bat_number, pitch_number,
       game_date,
       pitcher,
       NULLIF(pitch_type, ''),
       NULLIF(release_speed, ''),
       NULLIF(effective_speed, ''),
       NULLIF(release_spin_rate, ''),
       NULLIF(release_extension, ''),
       NULLIF(release_pos_x, ''),
       NULLIF(release_pos_z, ''),
       NULLIF(spin_axis, ''),
       NULLIF(arm_angle, ''),
       NULLIF(pfx_x, ''),
       NULLIF(pfx_z, ''),
       NULLIF(plate_x, ''),
       NULLIF(plate_z, ''),
       NULLIF(zone, ''),
       NULLIF(sz_top, ''),
       NULLIF(sz_bot, ''),
       balls,
       strikes,
       description,
       NULLIF(type, ''),
       NULLIF(launch_speed, ''),
       NULLIF(launch_angle, ''),
       NULLIF(hit_distance_sc, ''),
       NULLIF(bb_type, ''),
       NULLIF(estimated_woba_using_speedangle, ''),
       NULLIF(bat_speed, ''),
       NULLIF(swing_length, ''),
       NULLIF(delta_run_exp, '')
FROM stg_pitch;
