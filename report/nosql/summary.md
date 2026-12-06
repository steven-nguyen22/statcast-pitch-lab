# MySQL vs MongoDB: measurements

3 warm-up runs, median of 3 timed runs, client side. examined = Handler_read_* rows (MySQL) or totalDocsExamined (Mongo).

| case         | system   | config      |   median_ms |   per_op_ms |         examined |   keys_examined | access                                  | same_answer   | note   |
|:-------------|:---------|:------------|------------:|------------:|-----------------:|----------------:|:----------------------------------------|:--------------|:-------|
| at_bat_fetch | mysql    | baseline    |       519.6 |       1.039 |    nan           |             nan | 5-way PK join                           | True          |        |
| at_bat_fetch | mongo    | baseline    |       352.4 |       0.705 |    nan           |             nan | 1 doc via index                         | True          |        |
| game_fetch   | mysql    | baseline    |       617.1 |      12.341 |    nan           |             nan | PK ranges + joins                       | True          |        |
| game_fetch   | mongo    | baseline    |       213.9 |       4.278 |    nan           |             nan | index range                             | True          |        |
| q04          | mysql    | baseline    |      3851   |     nan     |      5.71013e+06 |             nan | scan pitch + NLJ pitch_type             | True          |        |
| q04          | mongo    | baseline    |      3488.6 |     nan     | 550533           |              14 | COLLSCAN + $unwind                      | True          |        |
| q04          | mysql    | group_first |      1382.1 |     nan     |      4.27454e+06 |             nan | scan pitch, GROUP BY, then join 18 rows | True          |        |
| q05          | mysql    | baseline    |      1127.5 |     nan     |      1.79309e+06 |             nan | scan at_bat + 2x PK into player         | True          |        |
| q05          | mongo    | baseline    |      1285.4 |     nan     | 550519           |               0 | COLLSCAN, no join                       | True          |        |
| q02          | mysql    | baseline    |       470.3 |     nan     |      2.14122e+06 |             nan | full scan                               | True          |        |
| q02          | mongo    | baseline    |       526.5 |     nan     | 550519           |               0 | COLLSCAN                                | True          |        |
| q02          | mysql    | indexed     |         1.3 |     nan     |     54           |             nan | x_pitcher_speed (reverse)               | True          |        |
| q02          | mongo    | indexed     |         3   |     nan     |    357           |             357 | IXSCAN                                  | True          |        |

## Storage

| system   | object                       |   data_mb |   index_mb |
|:---------|:-----------------------------|----------:|-----------:|
| mysql    | at_bat                       |      43.6 |       65.6 |
| mysql    | game                         |       0.3 |        0.3 |
| mysql    | pitch                        |     218.8 |        0   |
| mysql    | player                       |       0.1 |        0   |
| mongo    | at_bats (BSON, uncompressed) |    1223.3 |       10.3 |
| mongo    | at_bats (on disk, snappy)    |     342.8 |       10.3 |
