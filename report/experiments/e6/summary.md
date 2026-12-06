# E6: Normalized vs denormalized access

What do pitch.game_date and pitch.pitcher_id buy over joining through at_bat and game?

## Runs

- **baseline**: setup none. at_bat(pitcher_id) exists as an FK index
- **best_indexes**: setup CREATE INDEX x_pitcher_date_speed ON pitch (pitcher_id, game_date, release_speed); CREATE INDEX x_game_date ON game (game_date). best denormalized index on pitch + date index on game

## Results

3 warm-up runs, then median of 3 timed runs (client side). rows_read = all Handler_read_* for one execution: full_scan_reads (Handler_read_rnd_next), index_reads (next/prev), key_lookups (Handler_read_key).

| run          | case       |   median_ms |   explain_ms |   rows_returned |   rows_read |   full_scan_reads |   index_reads |   key_lookups | table_scans   | indexes_used          | sort   | hash_join   | result_ok   |
|:-------------|:-----------|------------:|-------------:|----------------:|------------:|------------------:|--------------:|--------------:|:--------------|:----------------------|:-------|:------------|:------------|
| baseline     | q02_denorm |       478.4 |      584     |              20 |     2141222 |           2141220 |             0 |             1 | pitch         | -                     | True   | False       | True        |
| baseline     | q02_norm   |         2.8 |        2.13  |              20 |        2721 |                 0 |          2319 |           402 | -             | PRIMARY fk_ab_pitcher | True   | False       | True        |
| baseline     | q09_denorm |      1002.6 |     1245     |              30 |     2508187 |           2141251 |             0 |        366935 | p             | PRIMARY temporary     | True   | False       | True        |
| baseline     | q09_norm   |       573.7 |      734     |              30 |     1091048 |              7320 |        716792 |        366935 | g             | PRIMARY temporary     | True   | False       | True        |
| best_indexes | q02_denorm |         1.7 |        0.945 |              20 |        1383 |                 0 |          1382 |             1 | -             | x_pitcher_date_speed  | True   | False       | True        |
| best_indexes | q02_norm   |         2.9 |        1.84  |              20 |        2721 |                 0 |          2319 |           402 | -             | PRIMARY fk_ab_pitcher | True   | False       | True        |
| best_indexes | q09_denorm |      1016.8 |     1239     |              30 |     2520334 |              7320 |       2141219 |        371794 | g             | PRIMARY temporary     | True   | False       | True        |
| best_indexes | q09_norm   |       575.5 |      732     |              30 |     1091048 |              7320 |        716792 |        366935 | g             | PRIMARY temporary     | True   | False       | True        |

## Index sizes (after ANALYZE TABLE)

| run          | table   | index                |    rows |   pages |   leaf_pages |   size_mb |   bytes_per_row |
|:-------------|:--------|:---------------------|--------:|--------:|-------------:|----------:|----------------:|
| baseline     | pitch   | PRIMARY              | 2141219 |   14004 |        13971 |     218.8 |           107.2 |
| best_indexes | pitch   | x_pitcher_date_speed | 2141219 |    3559 |         3098 |      55.6 |            27.2 |
| best_indexes | game    | PRIMARY              |    7288 |      21 |           20 |       0.3 |            47.2 |
| best_indexes | game    | fk_game_away         |    7288 |      10 |            9 |       0.2 |            22.5 |
| best_indexes | game    | fk_game_home         |    7288 |      11 |           10 |       0.2 |            24.7 |
| best_indexes | game    | x_game_date          |    7288 |       7 |            6 |       0.1 |            15.7 |
