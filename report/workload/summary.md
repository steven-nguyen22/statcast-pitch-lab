Secondary indexes: at_bat.fk_ab_batter(batter_id), at_bat.fk_ab_on1b(on_1b), at_bat.fk_ab_on2b(on_2b), at_bat.fk_ab_on3b(on_3b), at_bat.fk_ab_pitcher(pitcher_id), game.fk_game_away(away_team), game.fk_game_home(home_team)

3 warm-up runs, median of 3 timed runs (client side, includes fetch); explain_ms is the root 'actual time' from EXPLAIN ANALYZE.

| query   | title                                            |   rows_returned |   median_ms |   explain_ms | table_scans   | indexes_used      | filesort   | hash_join   | temp_table   |
|:--------|:-------------------------------------------------|----------------:|------------:|-------------:|:--------------|:------------------|:-----------|:------------|:-------------|
| Q01     | Hardest average fastball                         |              20 |       776.1 |          868 | p             | PRIMARY temporary | True       | False       | True         |
| Q02     | A pitcher's fastest pitches in a date range      |              20 |       517.8 |          553 | pitch         | -                 | True       | False       | False        |
| Q03     | A starter's velocity by inning                   |               9 |       622.3 |          677 | p             | PRIMARY           | True       | False       | False        |
| Q04     | Swing-and-miss rate by pitch type                |              14 |      4146.1 |         4704 | p             | PRIMARY temporary | True       | False       | True         |
| Q05     | Batter hand vs pitcher hand                      |               6 |      1123.9 |         1488 | a             | PRIMARY temporary | True       | False       | True         |
| Q06     | Pitch selection by count                         |              12 |      2307.1 |         2523 | pitch         | temporary         | True       | False       | True         |
| Q07     | Highest average exit velocity                    |              20 |      1060.5 |         1129 | p             | PRIMARY temporary | True       | False       | True         |
| Q08     | Who throws a rare pitch type, and how well       |              11 |       750.7 |          805 | p             | PRIMARY temporary | True       | False       | True         |
| Q09     | Home vs road fastball velocity by pitching staff |              30 |      1024.7 |         1233 | g             | PRIMARY temporary | True       | False       | True         |
| Q10     | League fastball velocity by month                |              21 |       715.1 |          814 | pitch         | temporary         | True       | False       | True         |
