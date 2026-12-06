# E2: Single-column vs composite indexes, and column order (Q2)

Which index design serves 'one pitcher, a date window, fastest first'?

## Runs

- **no_index**: setup none
- **idx_speed**: setup CREATE INDEX x_speed ON pitch (release_speed). helps ORDER BY only; the pitcher filter is checked row by row
- **idx_pitcher**: setup CREATE INDEX x_pitcher ON pitch (pitcher_id)
- **idx_pitcher_date**: setup CREATE INDEX x_pitcher_date ON pitch (pitcher_id, game_date)
- **idx_pitcher_date_speed**: setup CREATE INDEX x_pitcher_date_speed ON pitch (pitcher_id, game_date, release_speed). covering
- **idx_date_pitcher**: setup CREATE INDEX x_date_pitcher ON pitch (game_date, pitcher_id). leading column reversed: date range first
- **idx_pitcher_speed**: setup CREATE INDEX x_pitcher_speed ON pitch (pitcher_id, release_speed). equality then sort column: can supply ORDER BY

## Results

3 warm-up runs, then median of 3 timed runs (client side). rows_read = all Handler_read_* for one execution: full_scan_reads (Handler_read_rnd_next), index_reads (next/prev), key_lookups (Handler_read_key).

| run                    | case              |   median_ms |   explain_ms |   rows_returned |   rows_read |   full_scan_reads |   index_reads |   key_lookups | table_scans   | indexes_used         | sort   | hash_join   | result_ok   |
|:-----------------------|:------------------|------------:|-------------:|----------------:|------------:|------------------:|--------------:|--------------:|:--------------|:---------------------|:-------|:------------|:------------|
| no_index               | q02_fast          |       487.3 |     650      |              20 |     2141222 |           2141220 |             0 |             1 | pitch         | -                    | True   | False       | True        |
| no_index               | q02_slow          |       477.2 |     600      |              20 |     2141222 |           2141220 |             0 |             1 | pitch         | -                    | True   | False       | True        |
| no_index               | q02_fast_3seasons |       490.5 |     562      |              20 |     2141222 |           2141220 |             0 |             1 | pitch         | -                    | True   | False       | True        |
| idx_speed              | q02_fast          |         1   |       0.176  |              20 |         109 |                 0 |           107 |             1 | -             | x_speed              | False  | False       | True        |
| idx_speed              | q02_slow          |      1345.1 |    1164      |              20 |      549080 |                 0 |        549078 |             1 | -             | x_speed              | False  | False       | True        |
| idx_speed              | q02_fast_3seasons |         1.3 |       0.0637 |              20 |          43 |                 0 |            41 |             1 | -             | x_speed              | False  | False       | True        |
| idx_pitcher            | q02_fast          |         5.1 |       4.32   |              20 |        3815 |                 0 |          3814 |             1 | -             | x_pitcher            | True   | False       | True        |
| idx_pitcher            | q02_slow          |         6.6 |       5.75   |              20 |        5101 |                 0 |          5100 |             1 | -             | x_pitcher            | True   | False       | True        |
| idx_pitcher            | q02_fast_3seasons |         5.5 |       4.83   |              20 |        3815 |                 0 |          3814 |             1 | -             | x_pitcher            | True   | False       | True        |
| idx_pitcher_date       | q02_fast          |         3   |       2.15   |              20 |        1383 |                 0 |          1382 |             1 | -             | x_pitcher_date       | True   | False       | True        |
| idx_pitcher_date       | q02_slow          |         3   |       2.13   |              20 |        1374 |                 0 |          1373 |             1 | -             | x_pitcher_date       | True   | False       | True        |
| idx_pitcher_date       | q02_fast_3seasons |         6.6 |       5.34   |              20 |        3815 |                 0 |          3814 |             1 | -             | x_pitcher_date       | True   | False       | True        |
| idx_pitcher_date_speed | q02_fast          |         1.8 |       0.765  |              20 |        1383 |                 0 |          1382 |             1 | -             | x_pitcher_date_speed | True   | False       | True        |
| idx_pitcher_date_speed | q02_slow          |         1.8 |       0.748  |              20 |        1374 |                 0 |          1373 |             1 | -             | x_pitcher_date_speed | True   | False       | True        |
| idx_pitcher_date_speed | q02_fast_3seasons |         3   |       2.1    |              20 |        3815 |                 0 |          3814 |             1 | -             | x_pitcher_date_speed | True   | False       | True        |
| idx_date_pitcher       | q02_fast          |       489.6 |     572      |              20 |     2141222 |           2141220 |             0 |             1 | pitch         | -                    | True   | False       | True        |
| idx_date_pitcher       | q02_slow          |       485.5 |     582      |              20 |     2141222 |           2141220 |             0 |             1 | pitch         | -                    | True   | False       | True        |
| idx_date_pitcher       | q02_fast_3seasons |       501.9 |     556      |              20 |     2141222 |           2141220 |             0 |             1 | pitch         | -                    | True   | False       | True        |
| idx_pitcher_speed      | q02_fast          |         1.3 |       0.402  |              20 |          54 |                 0 |            53 |             1 | -             | x_pitcher_speed      | False  | False       | True        |
| idx_pitcher_speed      | q02_slow          |         1.5 |       0.644  |              20 |         115 |                 0 |           114 |             1 | -             | x_pitcher_speed      | False  | False       | True        |
| idx_pitcher_speed      | q02_fast_3seasons |         1.3 |       0.387  |              20 |          20 |                 0 |            19 |             1 | -             | x_pitcher_speed      | False  | False       | True        |

## Index sizes (after ANALYZE TABLE)

| run                    | table   | index                |    rows |   pages |   leaf_pages |   size_mb |   bytes_per_row |
|:-----------------------|:--------|:---------------------|--------:|--------:|-------------:|----------:|----------------:|
| no_index               | pitch   | PRIMARY              | 2141219 |   14004 |        13971 |     218.8 |           107.2 |
| idx_speed              | pitch   | x_speed              | 2141219 |    2532 |         2175 |      39.6 |            19.4 |
| idx_pitcher            | pitch   | x_pitcher            | 2141219 |    2532 |         2177 |      39.6 |            19.4 |
| idx_pitcher_date       | pitch   | x_pitcher_date       | 2141219 |    2981 |         2571 |      46.6 |            22.8 |
| idx_pitcher_date_speed | pitch   | x_pitcher_date_speed | 2141219 |    3559 |         3098 |      55.6 |            27.2 |
| idx_date_pitcher       | pitch   | x_date_pitcher       | 2141219 |    2981 |         2571 |      46.6 |            22.8 |
| idx_pitcher_speed      | pitch   | x_pitcher_speed      | 2141219 |    3110 |         2702 |      48.6 |            23.8 |
