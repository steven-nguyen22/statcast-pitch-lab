# E4: Join algorithms and join order

Nested loop with index lookups vs hash join, and forcing the other join order.

## Runs

- **baseline**: setup none. pitch has only PRIMARY
- **idx_pitch_code**: setup CREATE INDEX x_pitch_code ON pitch (pitch_code). lets pitch_type drive the join into pitch

## Results

3 warm-up runs, then median of 3 timed runs (client side). rows_read = all Handler_read_* for one execution: full_scan_reads (Handler_read_rnd_next), index_reads (next/prev), key_lookups (Handler_read_key).

| run            | case            |   median_ms |   explain_ms |   rows_returned |   rows_read |   full_scan_reads |   index_reads |   key_lookups | table_scans   | indexes_used           | sort   | hash_join   | result_ok   |
|:---------------|:----------------|------------:|-------------:|----------------:|------------:|------------------:|--------------:|--------------:|:--------------|:-----------------------|:-------|:------------|:------------|
| baseline       | q04_nlj         |      3804.9 |         4387 |              14 |     5710132 |           2141239 |             0 |       3568892 | p             | PRIMARY temporary      | True   | False       | True        |
| baseline       | q04_hash        |      2810.4 |         2987 |              14 |     4274513 |           2141258 |             0 |       2133253 | p pt          | temporary              | True   | True        | True        |
| baseline       | q05_nlj         |      1124.3 |         1326 |               6 |     1793090 |            550527 |             0 |       1242562 | a             | PRIMARY temporary      | True   | False       | True        |
| baseline       | q05_hash        |       776.4 |          879 |               6 |     1103909 |            554679 |             0 |        549227 | pt b a        | temporary              | True   | True        | True        |
| baseline       | q09_game_first  |       977.9 |         1160 |              30 |     2520334 |              7320 |       2141219 |        371794 | g             | PRIMARY temporary      | True   | False       | True        |
| baseline       | q09_pitch_first |       971.5 |         1180 |              30 |     2508187 |           2141251 |             0 |        366935 | p             | PRIMARY temporary      | True   | False       | True        |
| idx_pitch_code | q04_nlj         |      4437.8 |         4595 |              14 |     4266560 |                38 |       2133251 |       2133270 | pt            | temporary x_pitch_code | True   | False       | True        |
| idx_pitch_code | q04_type_first  |      4445.4 |         4596 |              14 |     4266560 |                38 |       2133251 |       2133270 | pt            | temporary x_pitch_code | True   | False       | True        |

## Index sizes (after ANALYZE TABLE)

| run            | table   | index        |    rows |   pages |   leaf_pages |   size_mb |   bytes_per_row |
|:---------------|:--------|:-------------|--------:|--------:|-------------:|----------:|----------------:|
| baseline       | pitch   | PRIMARY      | 2141219 |   14004 |        13971 |     218.8 |           107.2 |
| idx_pitch_code | pitch   | x_pitch_code | 2141219 |    2532 |         2175 |      39.6 |            19.4 |
