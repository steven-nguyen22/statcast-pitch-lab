-- =====================================================================
--  Experiment baseline: run AFTER the load has been verified.
--
--  InnoDB requires an index on every foreign-key column and creates one
--  silently if none exists.  On pitch that means pitcher_id and pitch_code
--  are already indexed — exactly the columns Experiments 1 and 2 need to
--  measure WITHOUT an index.
--
--  The FKs did their job during the load (every row was validated on
--  insert, and etl/load.py runs orphan checks), so for the experiments we
--  drop those two constraints and the indexes InnoDB attached to them.
--  fk_pitch_ab stays: it is served by the PRIMARY KEY prefix
--  (game_pk, at_bat_number) and adds no secondary index.
--
--  Afterwards pitch has exactly one index: PRIMARY.
-- =====================================================================
USE statcast;

ALTER TABLE pitch
  DROP FOREIGN KEY fk_pitch_pitcher,
  DROP FOREIGN KEY fk_pitch_type;

ALTER TABLE pitch
  DROP INDEX fk_pitch_pitcher,
  DROP INDEX fk_pitch_type;

ANALYZE TABLE pitch;
