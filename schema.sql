-- =====================================================================
--  DSCI 551 Course Project — MLB Statcast Pitch Database
--  Preliminary relational schema (MySQL 8 / InnoDB)
--
--  Column widths below were chosen from an observed sample of 27,876
--  pitches (2025-07-01 .. 2025-07-07).  Re-validate the ranges after the
--  full three-season load before treating them as final.
-- =====================================================================

CREATE DATABASE IF NOT EXISTS statcast
  CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE statcast;


-- ---------------------------------------------------------------------
-- 1. team  — 30 rows.  Statcast carries only the 3-letter code, so the
--    descriptive columns come from a small hand-built lookup.
-- ---------------------------------------------------------------------
CREATE TABLE team (
    team_code   CHAR(3)      NOT NULL,
    team_name   VARCHAR(40)  NOT NULL,
    league      CHAR(2)      NOT NULL,          -- 'AL' / 'NL'
    division    VARCHAR(10)  NOT NULL,          -- 'East' / 'Central' / 'West'
    PRIMARY KEY (team_code)
) ENGINE=InnoDB;


-- ---------------------------------------------------------------------
-- 2. player — ~1,900 rows over three seasons.  player_id is the MLBAM id
--    that appears in the raw feed as `pitcher` and `batter`.
--    Names are resolved separately via playerid_reverse_lookup(), because
--    the raw `player_name` column holds only the PITCHER's name.
-- ---------------------------------------------------------------------
CREATE TABLE player (
    player_id   INT          NOT NULL,
    full_name   VARCHAR(80)  NOT NULL,
    bats        CHAR(1)      NULL,              -- L / R / S
    throws      CHAR(1)      NULL,              -- L / R
    PRIMARY KEY (player_id)
) ENGINE=InnoDB;


-- ---------------------------------------------------------------------
-- 3. pitch_type — 15 rows.  Lifted out of the fact table: the feed
--    repeats a 15-character pitch_name on every row, and 2.1 M copies of
--    that string is roughly 30 MB that a 2-byte FK replaces.
-- ---------------------------------------------------------------------
CREATE TABLE pitch_type (
    pitch_code  CHAR(2)      NOT NULL,          -- FF, SI, SL, CH, ...
    pitch_name  VARCHAR(24)  NOT NULL,          -- '4-Seam Fastball', ...
    PRIMARY KEY (pitch_code)
) ENGINE=InnoDB;


-- ---------------------------------------------------------------------
-- 4. game — ~2,430 rows per season.
-- ---------------------------------------------------------------------
CREATE TABLE game (
    game_pk           INT              NOT NULL,
    game_date         DATE             NOT NULL,
    game_year         SMALLINT         NOT NULL,
    game_type         CHAR(1)          NOT NULL,   -- 'R' regular, 'F/D/L/W' postseason
    home_team         CHAR(3)          NOT NULL,
    away_team         CHAR(3)          NOT NULL,
    final_home_score  TINYINT UNSIGNED NULL,
    final_away_score  TINYINT UNSIGNED NULL,
    PRIMARY KEY (game_pk),
    CONSTRAINT fk_game_home FOREIGN KEY (home_team) REFERENCES team (team_code),
    CONSTRAINT fk_game_away FOREIGN KEY (away_team) REFERENCES team (team_code)
) ENGINE=InnoDB;


-- ---------------------------------------------------------------------
-- 5. at_bat — ~184,000 rows per season (7,181 observed in 95 games).
--    Natural composite key; at_bat_number is unique only within a game.
-- ---------------------------------------------------------------------
CREATE TABLE at_bat (
    game_pk          INT               NOT NULL,
    at_bat_number    SMALLINT UNSIGNED NOT NULL,
    pitcher_id       INT               NOT NULL,
    batter_id        INT               NOT NULL,
    stand            CHAR(1)           NOT NULL,   -- batter side L/R
    p_throws         CHAR(1)           NOT NULL,
    inning           TINYINT UNSIGNED  NOT NULL,
    inning_topbot    CHAR(3)           NOT NULL,   -- 'Top' / 'Bot'
    outs_when_up     TINYINT UNSIGNED  NOT NULL,
    events           VARCHAR(32)       NULL,       -- outcome; NULL mid-at-bat
    on_1b            INT               NULL,
    on_2b            INT               NULL,
    on_3b            INT               NULL,
    bat_score        TINYINT UNSIGNED  NULL,
    fld_score        TINYINT UNSIGNED  NULL,
    if_alignment     VARCHAR(16)       NULL,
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
--    game_date is DENORMALIZED from game on purpose.  Most of the
--    analytical queries filter by pitcher and date range and then sort by
--    a measure; keeping the date here makes that a single-table composite
--    index instead of a three-table join.  Both versions are built and
--    compared in the physical-design section of the report.
--
--    NULL rates measured on the sample: tracking columns ~0.5 %,
--    bat_speed / swing_length ~53 %, batted-ball columns ~67 %
--    (they only exist when the ball is actually put in play).
-- ---------------------------------------------------------------------
CREATE TABLE pitch (
    game_pk            INT               NOT NULL,
    at_bat_number      SMALLINT UNSIGNED NOT NULL,
    pitch_number       TINYINT  UNSIGNED NOT NULL,

    game_date          DATE              NOT NULL,   -- denormalized, see note
    pitch_code         CHAR(2)           NULL,       -- NULL ~0.5 % (untracked)

    -- release / flight
    release_speed      DECIMAL(4,1)      NULL,       -- 33.6 .. 103.7 mph
    effective_speed    DECIMAL(4,1)      NULL,
    release_spin_rate  SMALLINT UNSIGNED NULL,       -- 440 .. 3,459 rpm
    release_extension  DECIMAL(4,2)      NULL,
    release_pos_x      DECIMAL(4,2)      NULL,
    release_pos_z      DECIMAL(4,2)      NULL,
    spin_axis          SMALLINT UNSIGNED NULL,       -- 1 .. 359 degrees
    arm_angle          DECIMAL(4,1)      NULL,
    pfx_x              DECIMAL(4,2)      NULL,
    pfx_z              DECIMAL(4,2)      NULL,

    -- location at the plate
    plate_x            DECIMAL(6,3)      NULL,
    plate_z            DECIMAL(6,3)      NULL,
    zone               TINYINT UNSIGNED  NULL,       -- 1 .. 14
    sz_top             DECIMAL(4,2)      NULL,
    sz_bot             DECIMAL(4,2)      NULL,

    -- count and result
    balls              TINYINT UNSIGNED  NOT NULL,   -- 0 .. 3
    strikes            TINYINT UNSIGNED  NOT NULL,   -- 0 .. 2
    description        VARCHAR(32)       NOT NULL,   -- 15 distinct values
    pitch_result       CHAR(1)           NULL,       -- B / S / X

    -- batted ball (NULL unless contact)
    launch_speed       DECIMAL(4,1)      NULL,
    launch_angle       SMALLINT          NULL,       -- -89 .. 89
    hit_distance_sc    SMALLINT UNSIGNED NULL,
    bb_type            VARCHAR(16)       NULL,
    est_woba           DECIMAL(5,4)      NULL,

    -- swing tracking (2024+ only)
    bat_speed          DECIMAL(4,1)      NULL,
    swing_length       DECIMAL(4,2)      NULL,

    delta_run_exp      DECIMAL(5,3)      NULL,

    PRIMARY KEY (game_pk, at_bat_number, pitch_number),
    CONSTRAINT fk_pitch_ab   FOREIGN KEY (game_pk, at_bat_number)
                             REFERENCES at_bat (game_pk, at_bat_number),
    CONSTRAINT fk_pitch_type FOREIGN KEY (pitch_code)
                             REFERENCES pitch_type (pitch_code)
) ENGINE=InnoDB;


-- =====================================================================
--  Columns deliberately DROPPED from the raw 119-column feed
--
--  100 % NULL in the sample, and deprecated upstream:
--      spin_dir, spin_rate_deprecated, break_angle_deprecated,
--      break_length_deprecated, tfs_deprecated, tfs_zulu_deprecated,
--      umpire, sv_id
--
--  Derivable or redundant, so excluded to keep the fact table narrow:
--      player_name          (pitcher name -> player table)
--      home_score/away_score and the post_* score family
--                           (recomputable from at_bat + game)
--      woba_value, babip_value, iso_value, launch_speed_angle
--      age_pit, age_bat     (derivable from player DOB + game_date)
--      fielder_2 .. fielder_9, hc_x, hc_y, hit_location
--                           (out of scope for the stated query workload)
-- =====================================================================


-- =====================================================================
--  LOADING PLAN
--
--  1.  Land each season's CSV in a wide, all-VARCHAR staging table via
--      LOAD DATA LOCAL INFILE (fast, tolerant of the feed's empty cells).
--  2.  Populate team and pitch_type from fixed lookups.
--  3.  INSERT ... SELECT DISTINCT into player, then game, then at_bat,
--      then pitch — parent-first so the FKs validate.
--  4.  Convert '' to NULL during step 3 with NULLIF(col,'').
--
--  Load the baseline schema with PK/FK only; every index below is added
--  afterwards so the before/after timings are measured on identical data.
-- =====================================================================


-- =====================================================================
--  PHYSICAL DESIGN EXPERIMENTS
--  Run each with EXPLAIN ANALYZE, before and after, 3 warm runs.
-- =====================================================================

-- --- Experiment 1: selectivity and the optimizer's index decision -----
-- Same query shape, same index, two very different constants.
-- Observed frequencies in the sample: FF 31.8 %, SI 15.3 %, SL 15.2 %,
-- ... SV 0.58 %, EP 0.13 %, CS 0.05 %.  A ~600x spread in one column.
CREATE INDEX idx_pitch_code ON pitch (pitch_code);
--   SELECT AVG(release_speed) FROM pitch WHERE pitch_code = 'CS';  -- rare -> index
--   SELECT AVG(release_speed) FROM pitch WHERE pitch_code = 'FF';  -- common -> likely full scan
-- Expect the optimizer to ignore the index for 'FF': ~670,000 random
-- lookups plus the PK-clustered row fetches cost more than one scan.

-- --- Experiment 2: composite index, column order, covering ------------
-- Workload: one pitcher, a date window, ordered by velocity.
CREATE INDEX idx_pitcher_date     ON pitch (game_pk, game_date);          -- poor: leading col too coarse
CREATE INDEX idx_date_speed       ON pitch (game_date, release_speed);
-- The real test needs pitcher_id, which lives on at_bat.  Two variants:
--   (a) normalized  : join pitch -> at_bat, index at_bat (pitcher_id)
--   (b) denormalized: carry pitcher_id onto pitch, index (pitcher_id, game_date, release_speed)
-- Compare plan shape, rows examined, and the storage each variant costs.

-- --- Experiment 3: sorting -------------------------------------------
-- ORDER BY release_speed DESC LIMIT 20 with and without the trailing
-- index column; look for "Using filesort" disappearing from the plan.

-- --- Experiment 4: join algorithms ------------------------------------
-- pitch (2.1 M) joined to player (1,900) is the textbook small/large
-- case.  Force variants with STRAIGHT_JOIN and compare against MySQL's
-- own choice; relate the result to hash join vs nested-loop from class.

-- --- Experiment 5: clustered-index side effects -----------------------
-- InnoDB clusters rows on (game_pk, at_bat_number, pitch_number), so
--   (i)  "every pitch in one game" is already a cheap range scan, and
--   (ii) every secondary index silently carries that 7-byte key as its
--        row pointer, which inflates secondary index size.
-- Measure both with INFORMATION_SCHEMA.TABLES / innodb_index_stats.
