# E1: Selectivity and the optimizer's index decision

Same query, same index, different constant: when does MySQL use idx(pitch_code), and is it right?

## Runs

- **no_index**: setup none
- **idx_pitch_code**: setup CREATE INDEX x_pitch_code ON pitch (pitch_code). optimizer chooses between index and full scan
- **idx_pitch_code_forced**: setup CREATE INDEX x_pitch_code ON pitch (pitch_code). index forced for every constant: what the optimizer avoided
- **idx_pitch_code_speed**: setup CREATE INDEX x_pitch_code_speed ON pitch (pitch_code, release_speed). covering for avg_*: no clustered-row lookups at all

## Results

3 warm-up runs, then median of 3 timed runs (client side). rows_read = all Handler_read_* for one execution: full_scan_reads (Handler_read_rnd_next), index_reads (next/prev), key_lookups (Handler_read_key).

| run                   | case   |   median_ms |   explain_ms |   rows_returned |   rows_read |   full_scan_reads |   index_reads |   key_lookups | table_scans   | indexes_used                         | sort   | hash_join   | result_ok   |
|:----------------------|:-------|------------:|-------------:|----------------:|------------:|------------------:|--------------:|--------------:|:--------------|:-------------------------------------|:-------|:------------|:------------|
| no_index              | avg_CS |       405.7 |      499     |               1 |     2141222 |           2141220 |             0 |             1 | pitch         | -                                    | False  | False       | True        |
| no_index              | avg_FO |       425   |      494     |               1 |     2141222 |           2141220 |             0 |             1 | pitch         | -                                    | False  | False       | True        |
| no_index              | avg_SV |       407.8 |      485     |               1 |     2141222 |           2141220 |             0 |             1 | pitch         | -                                    | False  | False       | True        |
| no_index              | avg_KC |       418.5 |      479     |               1 |     2141222 |           2141220 |             0 |             1 | pitch         | -                                    | False  | False       | True        |
| no_index              | avg_FS |       414.6 |      509     |               1 |     2141222 |           2141220 |             0 |             1 | pitch         | -                                    | False  | False       | True        |
| no_index              | avg_CU |       413   |      493     |               1 |     2141222 |           2141220 |             0 |             1 | pitch         | -                                    | False  | False       | True        |
| no_index              | avg_CH |       414.2 |      522     |               1 |     2141222 |           2141220 |             0 |             1 | pitch         | -                                    | False  | False       | True        |
| no_index              | avg_SI |       425   |      525     |               1 |     2141222 |           2141220 |             0 |             1 | pitch         | -                                    | False  | False       | True        |
| no_index              | avg_FF |       449.7 |      558     |               1 |     2141222 |           2141220 |             0 |             1 | pitch         | -                                    | False  | False       | True        |
| no_index              | q08_CS |       741.3 |      818     |              11 |     2142033 |           2141247 |             0 |           785 | p             | PRIMARY temporary                    | True   | False       | True        |
| no_index              | q08_FF |      1548.1 |     1750     |            1086 |     2926980 |           2142364 |             0 |        784615 | p             | PRIMARY temporary                    | True   | False       | True        |
| idx_pitch_code        | avg_CS |         1.4 |        0.718 |               1 |         649 |                 0 |           648 |             1 | -             | x_pitch_code                         | False  | False       | True        |
| idx_pitch_code        | avg_FO |         2.2 |        1.45  |               1 |        1352 |                 0 |          1351 |             1 | -             | x_pitch_code                         | False  | False       | True        |
| idx_pitch_code        | avg_SV |        13.8 |       14.1   |               1 |       10449 |                 0 |         10448 |             1 | -             | x_pitch_code                         | False  | False       | True        |
| idx_pitch_code        | avg_KC |        50.5 |       51.9   |               1 |       37655 |                 0 |         37654 |             1 | -             | x_pitch_code                         | False  | False       | True        |
| idx_pitch_code        | avg_FS |        89.6 |       87     |               1 |       68175 |                 0 |         68174 |             1 | -             | x_pitch_code                         | False  | False       | True        |
| idx_pitch_code        | avg_CU |       176.3 |      183     |               1 |      135669 |                 0 |        135668 |             1 | -             | x_pitch_code                         | False  | False       | True        |
| idx_pitch_code        | avg_CH |       280.8 |      283     |               1 |      225540 |                 0 |        225539 |             1 | -             | x_pitch_code                         | False  | False       | True        |
| idx_pitch_code        | avg_SI |       402.2 |      404     |               1 |      340803 |                 0 |        340802 |             1 | -             | x_pitch_code                         | False  | False       | True        |
| idx_pitch_code        | avg_FF |       733.5 |      767     |               1 |      671502 |                 0 |        671501 |             1 | -             | x_pitch_code                         | False  | False       | True        |
| idx_pitch_code        | q08_CS |         2.7 |        2     |              11 |        1460 |                27 |           648 |           785 | -             | PRIMARY temporary x_pitch_code       | True   | False       | True        |
| idx_pitch_code        | q08_FF |      1651.8 |     1742     |            1086 |     1457260 |              1144 |        671501 |        784615 | -             | PRIMARY temporary x_pitch_code       | True   | False       | True        |
| idx_pitch_code_forced | avg_CS |         1.4 |        0.724 |               1 |         649 |                 0 |           648 |             1 | -             | x_pitch_code                         | False  | False       | True        |
| idx_pitch_code_forced | avg_FO |         2.1 |        1.56  |               1 |        1352 |                 0 |          1351 |             1 | -             | x_pitch_code                         | False  | False       | True        |
| idx_pitch_code_forced | avg_SV |        14.3 |       13.8   |               1 |       10449 |                 0 |         10448 |             1 | -             | x_pitch_code                         | False  | False       | True        |
| idx_pitch_code_forced | avg_KC |        51.1 |       52.6   |               1 |       37655 |                 0 |         37654 |             1 | -             | x_pitch_code                         | False  | False       | True        |
| idx_pitch_code_forced | avg_FS |        91.6 |       89.2   |               1 |       68175 |                 0 |         68174 |             1 | -             | x_pitch_code                         | False  | False       | True        |
| idx_pitch_code_forced | avg_CU |       169.4 |      182     |               1 |      135669 |                 0 |        135668 |             1 | -             | x_pitch_code                         | False  | False       | True        |
| idx_pitch_code_forced | avg_CH |       278.9 |      298     |               1 |      225540 |                 0 |        225539 |             1 | -             | x_pitch_code                         | False  | False       | True        |
| idx_pitch_code_forced | avg_SI |       404.2 |      404     |               1 |      340803 |                 0 |        340802 |             1 | -             | x_pitch_code                         | False  | False       | True        |
| idx_pitch_code_forced | avg_FF |       726.5 |      753     |               1 |      671502 |                 0 |        671501 |             1 | -             | x_pitch_code                         | False  | False       | True        |
| idx_pitch_code_speed  | avg_CS |         0.9 |        0.199 |               1 |         649 |                 0 |           648 |             1 | -             | x_pitch_code_speed                   | False  | False       | True        |
| idx_pitch_code_speed  | avg_FO |         1.1 |        0.394 |               1 |        1352 |                 0 |          1351 |             1 | -             | x_pitch_code_speed                   | False  | False       | True        |
| idx_pitch_code_speed  | avg_SV |         3.4 |        3.06  |               1 |       10449 |                 0 |         10448 |             1 | -             | x_pitch_code_speed                   | False  | False       | True        |
| idx_pitch_code_speed  | avg_KC |        10   |       10.7   |               1 |       37655 |                 0 |         37654 |             1 | -             | x_pitch_code_speed                   | False  | False       | True        |
| idx_pitch_code_speed  | avg_FS |        16.3 |       19.6   |               1 |       68175 |                 0 |         68174 |             1 | -             | x_pitch_code_speed                   | False  | False       | True        |
| idx_pitch_code_speed  | avg_CU |        31.1 |       40.7   |               1 |      135669 |                 0 |        135668 |             1 | -             | x_pitch_code_speed                   | False  | False       | True        |
| idx_pitch_code_speed  | avg_CH |        51   |       64.8   |               1 |      225540 |                 0 |        225539 |             1 | -             | x_pitch_code_speed                   | False  | False       | True        |
| idx_pitch_code_speed  | avg_SI |        75.4 |      111     |               1 |      340803 |                 0 |        340802 |             1 | -             | x_pitch_code_speed                   | False  | False       | True        |
| idx_pitch_code_speed  | avg_FF |       143.9 |      199     |               1 |      671502 |                 0 |        671501 |             1 | -             | x_pitch_code_speed                   | False  | False       | True        |
| idx_pitch_code_speed  | q08_CS |         3.3 |        1.98  |              11 |        1635 |                27 |           648 |           960 | -             | PRIMARY temporary x_pitch_code_speed | True   | False       | True        |
| idx_pitch_code_speed  | q08_FF |      2577.3 |     2706     |            1086 |     1828944 |              1144 |        671501 |       1156299 | -             | PRIMARY temporary x_pitch_code_speed | True   | False       | True        |

## Index sizes (after ANALYZE TABLE)

| run                  | table   | index              |    rows |   pages |   leaf_pages |   size_mb |   bytes_per_row |
|:---------------------|:--------|:-------------------|--------:|--------:|-------------:|----------:|----------------:|
| no_index             | pitch   | PRIMARY            | 2141219 |   14004 |        13971 |     218.8 |           107.2 |
| idx_pitch_code       | pitch   | x_pitch_code       | 2141219 |    2532 |         2175 |      39.6 |            19.4 |
| idx_pitch_code_speed | pitch   | x_pitch_code_speed | 2141219 |    2981 |         2568 |      46.6 |            22.8 |
