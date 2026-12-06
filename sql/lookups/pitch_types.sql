-- Pitch classification codes observed in the 2024 regular season.
-- The load step also inserts any code that shows up in a later season but
-- is missing here (INSERT IGNORE from staging), so this list is a seed, not
-- a whitelist.
--
-- Share = share of the 711,899 regular-season 2024 pitches
-- (pitch_type is NULL on another 0.38 %, i.e. untracked).
USE statcast;

INSERT INTO pitch_type (pitch_code, pitch_name) VALUES
  ('FF', '4-Seam Fastball'),   -- 31.85 %
  ('SI', 'Sinker'),            -- 15.78 %
  ('SL', 'Slider'),            -- 14.69 %
  ('CH', 'Changeup'),          -- 10.22 %
  ('FC', 'Cutter'),            --  8.15 %
  ('ST', 'Sweeper'),           --  7.41 %
  ('CU', 'Curveball'),         --  6.13 %
  ('FS', 'Split-Finger'),      --  3.09 %
  ('KC', 'Knuckle Curve'),     --  1.78 %
  ('SV', 'Slurve'),            --  0.52 %
  ('KN', 'Knuckleball'),       --  0.15 %
  ('FA', 'Other'),             --  0.09 %  (mostly position players pitching)
  ('EP', 'Eephus'),            --  0.08 %
  ('SC', 'Screwball'),         --  0.02 %
  ('FO', 'Forkball'),          --  0.02 %
  ('CS', 'Slow Curve'),        --  0.009 %
  ('PO', 'Pitch Out'),         --  0.008 %
  ('UN', 'Unknown');           --  < 0.001 %
