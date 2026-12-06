# E5: Clustered-index side effects

What does clustering pitch on (game_pk, at_bat_number, pitch_number) buy, and what does the 7-byte PK cost every secondary index?

## Runs

- **baseline**: setup none
- **idx_pitcher**: setup CREATE INDEX x_pitcher ON pitch (pitcher_id)
- **surrogate_pk**: setup CREATE TABLE x_pitch_surrogate LIKE pitch; ALTER TABLE x_pitch_surrogate DROP PRIMARY KEY, ADD COLUMN id INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY; INSERT INTO x_pitch_surrogate SELECT p.*, NULL FROM pitch p ORDER BY game_pk, at_bat_number, pitch_number; CREATE INDEX x_s_pitcher ON x_pitch_surrogate (pitcher_id); CREATE INDEX x_pitcher ON pitch (pitcher_id). same rows, 4-byte surrogate PK: no game clustering key, smaller row pointer

## Results

3 warm-up runs, then median of 3 timed runs (client side). rows_read = all Handler_read_* for one execution: full_scan_reads (Handler_read_rnd_next), index_reads (next/prev), key_lookups (Handler_read_key).

| run          | case        |   median_ms |   explain_ms |   rows_returned |   rows_read |   full_scan_reads |   index_reads |   key_lookups | table_scans       | indexes_used   | sort   | hash_join   | result_ok   |
|:-------------|:------------|------------:|-------------:|----------------:|------------:|------------------:|--------------:|--------------:|:------------------|:---------------|:-------|:------------|:------------|
| baseline     | one_game    |         6.1 |        0.122 |             310 |         311 |                 0 |           310 |             1 | -                 | PRIMARY        | False  | False       | True        |
| baseline     | one_pitcher |       765.2 |      838     |            3814 |     2141222 |           2141220 |             0 |             1 | pitch             | -              | False  | False       | True        |
| idx_pitcher  | one_game    |         5.7 |        0.123 |             310 |         311 |                 0 |           310 |             1 | -                 | PRIMARY        | False  | False       | True        |
| idx_pitcher  | one_pitcher |        50.7 |        4.33  |            3814 |        3815 |                 0 |          3814 |             1 | -                 | x_pitcher      | False  | False       | True        |
| surrogate_pk | one_game    |       772.2 |      841     |             310 |     2141222 |           2141220 |             0 |             1 | x_pitch_surrogate | -              | False  | False       | True        |
| surrogate_pk | one_pitcher |        48.1 |        4.3   |            3814 |        3815 |                 0 |          3814 |             1 | -                 | x_s_pitcher    | False  | False       | True        |

## Index sizes (after ANALYZE TABLE)

| run          | table             | index       |    rows |   pages |   leaf_pages |   size_mb |   bytes_per_row |
|:-------------|:------------------|:------------|--------:|--------:|-------------:|----------:|----------------:|
| baseline     | pitch             | PRIMARY     | 2141219 |   14004 |        13971 |     218.8 |           107.2 |
| idx_pitcher  | pitch             | x_pitcher   | 2141219 |    2532 |         2177 |      39.6 |            19.4 |
| surrogate_pk | x_pitch_surrogate | PRIMARY     | 2141219 |   14578 |        14535 |     227.8 |           111.5 |
| surrogate_pk | x_pitch_surrogate | x_s_pitcher | 2141219 |    2083 |         1782 |      32.5 |            15.9 |
