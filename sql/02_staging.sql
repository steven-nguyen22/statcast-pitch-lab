-- =====================================================================
--  Staging table: one season's raw rows, loaded by etl/load.py with
--  LOAD DATA LOCAL INFILE.
--
--  Only the ~50 raw columns the schema uses are kept; load.py reads each
--  CSV's header and sends every other column to a dummy variable, so a
--  season whose export adds or reorders columns still loads.
--
--  Values stay VARCHAR so the feed's empty cells load as '' without
--  errors; 03_transform.sql converts '' to NULL and casts.  The three key
--  columns are the exception: they are never empty, and typing them lets
--  the PRIMARY KEY serve the first-pitch / last-pitch lookups that build
--  at_bat.
-- =====================================================================
USE statcast;

DROP TABLE IF EXISTS stg_pitch;
CREATE TABLE stg_pitch (
    game_pk            INT               NOT NULL,
    at_bat_number      SMALLINT UNSIGNED NOT NULL,
    pitch_number       TINYINT  UNSIGNED NOT NULL,

    -- game
    game_date          VARCHAR(10),
    game_year          VARCHAR(8),
    game_type          VARCHAR(2),
    home_team          VARCHAR(4),
    away_team          VARCHAR(4),
    post_home_score    VARCHAR(8),
    post_away_score    VARCHAR(8),

    -- participants
    pitcher            VARCHAR(12),
    batter             VARCHAR(12),
    player_name        VARCHAR(80),       -- pitcher's name, fallback for the lookup
    stand              VARCHAR(2),
    p_throws           VARCHAR(2),
    on_1b              VARCHAR(12),
    on_2b              VARCHAR(12),
    on_3b              VARCHAR(12),

    -- situation
    inning             VARCHAR(4),
    inning_topbot      VARCHAR(4),
    outs_when_up       VARCHAR(4),
    events             VARCHAR(40),
    bat_score          VARCHAR(8),
    fld_score          VARCHAR(8),
    if_fielding_alignment VARCHAR(20),
    of_fielding_alignment VARCHAR(20),

    -- pitch
    pitch_type         VARCHAR(4),
    pitch_name         VARCHAR(32),
    release_speed      VARCHAR(24),
    effective_speed    VARCHAR(24),
    release_spin_rate  VARCHAR(24),
    release_extension  VARCHAR(24),
    release_pos_x      VARCHAR(24),
    release_pos_z      VARCHAR(24),
    spin_axis          VARCHAR(24),
    arm_angle          VARCHAR(24),
    pfx_x              VARCHAR(24),
    pfx_z              VARCHAR(24),
    plate_x            VARCHAR(24),
    plate_z            VARCHAR(24),
    zone               VARCHAR(8),
    sz_top             VARCHAR(24),
    sz_bot             VARCHAR(24),
    balls              VARCHAR(4),
    strikes            VARCHAR(4),
    description        VARCHAR(40),
    type               VARCHAR(2),
    launch_speed       VARCHAR(24),
    launch_angle       VARCHAR(24),
    hit_distance_sc    VARCHAR(24),
    bb_type            VARCHAR(20),
    estimated_woba_using_speedangle VARCHAR(24),
    bat_speed          VARCHAR(24),
    swing_length       VARCHAR(24),
    delta_run_exp      VARCHAR(24),

    PRIMARY KEY (game_pk, at_bat_number, pitch_number)
) ENGINE=InnoDB;


-- Handedness seen for each player, accumulated across every season loaded
-- (role 'B' = batting side from `stand`, 'P' = throwing arm from
-- `p_throws`).  Finalized into player.bats / player.throws after the last
-- season: a batter seen on both sides is a switch-hitter, 'S'.
CREATE TABLE IF NOT EXISTS stg_hand (
    player_id  INT      NOT NULL,
    role       CHAR(1)  NOT NULL,
    side       CHAR(1)  NOT NULL,
    PRIMARY KEY (player_id, role, side)
) ENGINE=InnoDB;
