-- =====================================================================
--  DSCI 551 Course Project — MLB Statcast Pitch Database
--  Baseline relational schema (MySQL 8.4 / InnoDB)
--
--  PRIMARY and FOREIGN KEYS ONLY.  Every secondary index is created by the
--  experiment scripts in sql/experiments/, so each before/after comparison
--  runs against identical data.  (InnoDB still builds an index for each FK;
--  those are part of the baseline.)
--
--  Column widths were validated against ~505,000 regular-season pitches
--  (2024-03 .. 2024-07) plus the 2025-07-01..07 sample.  Observed ranges
--  are noted beside each column.
-- =====================================================================

DROP DATABASE IF EXISTS statcast;
CREATE DATABASE statcast
  CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE statcast;


-- ---------------------------------------------------------------------
-- 1. team — 30 rows.  Statcast carries only the code (AZ, ATH, CWS, WSH,
--    ...), so the descriptive columns come from sql/lookups/teams.sql.
-- ---------------------------------------------------------------------
CREATE TABLE team (
    team_code   CHAR(3)      NOT NULL,
    team_name   VARCHAR(40)  NOT NULL,
    league      CHAR(2)      NOT NULL,          -- 'AL' / 'NL'
    division    VARCHAR(10)  NOT NULL,          -- 'East' / 'Central' / 'West'
    PRIMARY KEY (team_code)
) ENGINE=InnoDB;


-- ---------------------------------------------------------------------
-- 2. player — every MLBAM id that appears as pitcher, batter, OR
--    baserunner.  Runners must be included: pinch runners appear in
--    on_1b/on_2b/on_3b without ever batting or pitching.
--
--    full_name comes from playerid_reverse_lookup() (the raw player_name
--    column holds only the pitcher's name).  bats/throws are derived from
--    the feed: a batter seen on both sides of the plate is 'S'.  Each is
--    NULL for a player who never batted / never pitched.  Two-way players
--    (and position players who pitched) have both.
-- ---------------------------------------------------------------------
CREATE TABLE player (
    player_id   INT          NOT NULL,
    full_name   VARCHAR(80)  NOT NULL,
    bats        CHAR(1)      NULL,              -- L / R / S
    throws      CHAR(1)      NULL,              -- L / R
    PRIMARY KEY (player_id)
) ENGINE=InnoDB;


-- ---------------------------------------------------------------------
-- 3. pitch_type — 18 codes observed in 2024 (FF ... UN).  Lifted out of the fact
--    table: the feed repeats pitch_name on every row; a 2-byte FK
--    replaces ~30 MB of repeated strings.
-- ---------------------------------------------------------------------
CREATE TABLE pitch_type (
    pitch_code  CHAR(2)      NOT NULL,          -- FF, SI, SL, CH, ...
    pitch_name  VARCHAR(24)  NOT NULL,          -- '4-Seam Fastball', ...
    PRIMARY KEY (pitch_code)
) ENGINE=InnoDB;


-- ---------------------------------------------------------------------
-- 4. game — 2,430 regular-season games per season.  Spring training
--    ('S') is in the raw export and is filtered out during the load.
-- ---------------------------------------------------------------------
CREATE TABLE game (
    game_pk           INT              NOT NULL,
    game_date         DATE             NOT NULL,
    game_year         SMALLINT         NOT NULL,
    game_type         CHAR(1)          NOT NULL,   -- 'R' after the load filter
    home_team         CHAR(3)          NOT NULL,
    away_team         CHAR(3)          NOT NULL,
    final_home_score  TINYINT UNSIGNED NULL,       -- max post_home_score, 0..20 seen
    final_away_score  TINYINT UNSIGNED NULL,
    PRIMARY KEY (game_pk),
    CONSTRAINT fk_game_home FOREIGN KEY (home_team) REFERENCES team (team_code),
    CONSTRAINT fk_game_away FOREIGN KEY (away_team) REFERENCES team (team_code)
) ENGINE=InnoDB;


-- ---------------------------------------------------------------------
-- 5. at_bat — one plate appearance, ~184,000 per season.
--    at_bat_number is unique only within a game, hence the composite key.
--
--    Situation fields (inning, outs, score, alignment) are taken from the
--    FIRST pitch.  pitcher_id, batter_id, stand, p_throws and events are
--    taken from the LAST pitch: about 0.03 % of at-bats change pitcher or
--    batter mid-count, and the last pitch is the one the outcome belongs to.
--    pitch.pitcher_id (below) is exact for every pitch.
-- ---------------------------------------------------------------------
CREATE TABLE at_bat (
    game_pk          INT               NOT NULL,
    at_bat_number    SMALLINT UNSIGNED NOT NULL,   -- 1..107 seen
    pitcher_id       INT               NOT NULL,
    batter_id        INT               NOT NULL,
    stand            CHAR(1)           NOT NULL,   -- batter side L/R this PA
    p_throws         CHAR(1)           NOT NULL,
    inning           TINYINT UNSIGNED  NOT NULL,
    inning_topbot    CHAR(3)           NOT NULL,   -- 'Top' / 'Bot'
    outs_when_up     TINYINT UNSIGNED  NOT NULL,
    events           VARCHAR(32)       NULL,       -- outcome; 22 values, longest 25
    on_1b            INT               NULL,
    on_2b            INT               NULL,
    on_3b            INT               NULL,
    bat_score        TINYINT UNSIGNED  NULL,
    fld_score        TINYINT UNSIGNED  NULL,
    if_alignment     VARCHAR(16)       NULL,       -- Standard / Strategic / Infield shade
    of_alignment     VARCHAR(16)       NULL,
    PRIMARY KEY (game_pk, at_bat_number),
    CONSTRAINT fk_ab_game    FOREIGN KEY (game_pk)    REFERENCES game   (game_pk),
    CONSTRAINT fk_ab_pitcher FOREIGN KEY (pitcher_id) REFERENCES player (player_id),
    CONSTRAINT fk_ab_batter  FOREIGN KEY (batter_id)  REFERENCES player (player_id),
    CONSTRAINT fk_ab_on1b    FOREIGN KEY (on_1b)      REFERENCES player (player_id),
    CONSTRAINT fk_ab_on2b    FOREIGN KEY (on_2b)      REFERENCES player (player_id),
    CONSTRAINT fk_ab_on3b    FOREIGN KEY (on_3b)      REFERENCES player (player_id)
) ENGINE=InnoDB;


-- ---------------------------------------------------------------------
-- 6. pitch — the fact table.  ~700,000 rows per season, ~2.1 M for three.
--
--    Two columns are DENORMALIZED on purpose:
--      game_date   (from game)    and
--      pitcher_id  (from at_bat).
--    The headline workload query (Q2) filters on pitcher + date range and
--    sorts by velocity.  With both columns here, that becomes one table and
--    one composite index (pitcher_id, game_date, release_speed); without
--    them it is pitch ⋈ at_bat ⋈ game.  Experiment 2 compares the two.
--    pitcher_id here is also the exact pitcher of each pitch, which
--    at_bat.pitcher_id is not when a pitcher is changed mid-count.
--
--    NULL rates (regular + spring, 2024): tracking columns ~3 %,
--    arm_angle ~7 %, bat_speed/swing_length ~59 %, launch_* ~68 %,
--    est_woba ~76 %.
-- ---------------------------------------------------------------------
CREATE TABLE pitch (
    game_pk            INT               NOT NULL,
    at_bat_number      SMALLINT UNSIGNED NOT NULL,
    pitch_number       TINYINT  UNSIGNED NOT NULL,   -- 1..14 seen

    game_date          DATE              NOT NULL,   -- denormalized from game
    pitcher_id         INT               NOT NULL,   -- denormalized from at_bat
    pitch_code         CHAR(2)           NULL,       -- NULL when untracked

    -- release / flight
    release_speed      DECIMAL(4,1)      NULL,       -- 31.9 .. 104.5 mph
    effective_speed    DECIMAL(4,1)      NULL,       -- 28.5 .. 106.7
    release_spin_rate  SMALLINT UNSIGNED NULL,       -- 14 .. 3,578 rpm
    release_extension  DECIMAL(4,2)      NULL,       -- 3.2 .. 8.7 ft
    release_pos_x      DECIMAL(4,2)      NULL,       -- -4.73 .. 4.62
    release_pos_z      DECIMAL(4,2)      NULL,       -- 0.85 .. 8.06
    spin_axis          SMALLINT UNSIGNED NULL,       -- 0 .. 360 degrees
    arm_angle          DECIMAL(4,1)      NULL,       -- -71.2 .. 144.0
    pfx_x              DECIMAL(4,2)      NULL,       -- -2.95 .. 2.40 ft
    pfx_z              DECIMAL(4,2)      NULL,       -- -2.45 .. 2.31

    -- location at the plate
    plate_x            DECIMAL(6,3)      NULL,       -- -5.36 .. 10.20 ft
    plate_z            DECIMAL(6,3)      NULL,       -- -7.65 .. 12.36
    zone               TINYINT UNSIGNED  NULL,       -- 1 .. 14
    sz_top             DECIMAL(4,2)      NULL,
    sz_bot             DECIMAL(4,2)      NULL,

    -- count and result
    balls              TINYINT UNSIGNED  NOT NULL,   -- 0 .. 3
    strikes            TINYINT UNSIGNED  NOT NULL,   -- 0 .. 2
    description        VARCHAR(32)       NOT NULL,   -- 15 values, longest 23
    pitch_result       CHAR(1)           NULL,       -- B / S / X  (raw `type`)

    -- batted ball (NULL unless contact)
    launch_speed       DECIMAL(4,1)      NULL,       -- 3.0 .. 121.5 mph
    launch_angle       TINYINT           NULL,       -- -89 .. 90 degrees
    hit_distance_sc    SMALLINT UNSIGNED NULL,       -- 0 .. 478 ft
    bb_type            VARCHAR(16)       NULL,       -- 4 values
    est_woba           DECIMAL(6,5)      NULL,       -- 0 .. 2.0155, 5 decimals in the feed

    -- swing tracking (2024+ only)
    bat_speed          DECIMAL(4,1)      NULL,       -- 0.9 .. 88.0 mph
    swing_length       DECIMAL(4,2)      NULL,       -- 0.3 .. 10.4 ft

    delta_run_exp      DECIMAL(5,3)      NULL,       -- -0.684 .. 2.718

    PRIMARY KEY (game_pk, at_bat_number, pitch_number),
    CONSTRAINT fk_pitch_ab      FOREIGN KEY (game_pk, at_bat_number)
                                REFERENCES at_bat (game_pk, at_bat_number),
    CONSTRAINT fk_pitch_pitcher FOREIGN KEY (pitcher_id)
                                REFERENCES player (player_id),
    CONSTRAINT fk_pitch_type    FOREIGN KEY (pitch_code)
                                REFERENCES pitch_type (pitch_code)
) ENGINE=InnoDB;


-- =====================================================================
--  Columns deliberately DROPPED from the raw 119-column feed
--
--  100 % NULL / deprecated upstream:
--      spin_dir, spin_rate_deprecated, break_angle_deprecated,
--      break_length_deprecated, tfs_deprecated, tfs_zulu_deprecated,
--      umpire, sv_id
--
--  Derivable or redundant:
--      player_name          (pitcher name -> player table)
--      pitch_name           (-> pitch_type)
--      home_score/away_score, post_* scores, *_score_diff
--                           (final score kept on game; rest recomputable)
--      woba_value, woba_denom, babip_value, iso_value, launch_speed_angle
--      age_pit, age_bat, *_legacy, *_days_since/until_* , n_thruorder_pitcher,
--      n_priorpa_thisgame_player_at_bat
--      home_win_exp, bat_win_exp, delta_home_win_exp, delta_pitcher_run_exp
--
--  Out of scope for the workload:
--      fielder_2 .. fielder_9, hc_x, hc_y, hit_location, vx0/vy0/vz0,
--      ax/ay/az, api_break_*, attack_*, swing_path_tilt, intercept_*,
--      hyper_speed, estimated_ba/slg_using_speedangle, des
-- =====================================================================
