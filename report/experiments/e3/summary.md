# E3: Sorting: index-provided order and in-memory vs external sort

When does 'Sort' disappear from the plan, and when does a sort spill to disk?

## Runs

- **idx_pitcher**: setup CREATE INDEX x_pitcher ON pitch (pitcher_id). filter by index, sort explicitly
- **idx_pitcher_speed**: setup CREATE INDEX x_pitcher_speed ON pitch (pitcher_id, release_speed). rows arrive already ordered
- **sort_buffer**: setup none. no index; default sort_buffer_size is 256 KB

## Results

3 warm-up runs, then median of 3 timed runs (client side). rows_read = all Handler_read_* for one execution: full_scan_reads (Handler_read_rnd_next), index_reads (next/prev), key_lookups (Handler_read_key).

| run               | case         |   median_ms |   explain_ms |   rows_returned |   rows_read |   full_scan_reads |   index_reads |   key_lookups | table_scans   | indexes_used    | sort   | hash_join   |   sort_merge_passes | sort_algorithm   |   sort_peak_memory |   sort_chunks_spilled | result_ok   |
|:------------------|:-------------|------------:|-------------:|----------------:|------------:|------------------:|--------------:|--------------:|:--------------|:----------------|:-------|:------------|--------------------:|:-----------------|-------------------:|----------------------:|:------------|
| idx_pitcher       | topn_fast    |         5   |       3.94   |              20 |        3815 |                 0 |          3814 |             1 | -             | x_pitcher       | True   | False       |                   0 | nan              |      nan           |                   nan | True        |
| idx_pitcher       | topn_slow    |         6.3 |       5.49   |              20 |        5101 |                 0 |          5100 |             1 | -             | x_pitcher       | True   | False       |                   0 | nan              |      nan           |                   nan | True        |
| idx_pitcher       | all_fast     |         5.2 |       5.13   |               1 |        7630 |              3815 |          3814 |             1 | s             | x_pitcher       | True   | False       |                   0 | nan              |      nan           |                   nan | True        |
| idx_pitcher_speed | topn_fast    |         0.9 |       0.073  |              20 |          20 |                 0 |            19 |             1 | -             | x_pitcher_speed | False  | False       |                   0 | nan              |      nan           |                   nan | True        |
| idx_pitcher_speed | topn_slow    |         0.9 |       0.0803 |              20 |          20 |                 0 |            19 |             1 | -             | x_pitcher_speed | False  | False       |                   0 | nan              |      nan           |                   nan | True        |
| idx_pitcher_speed | all_fast     |         1.7 |       1.54   |               1 |        7630 |              3815 |          3814 |             1 | s             | x_pitcher_speed | False  | False       |                   0 | nan              |      nan           |                   nan | True        |
| sort_buffer       | sort_32KB    |       964.1 |    1065      |               1 |     2141222 |           2141220 |             0 |             1 | pitch         | -               | True   | False       |                 247 | std::stable_sort |    33552           |                  1483 | True        |
| sort_buffer       | sort_256KB   |       916.3 |    1063      |               1 |     2141222 |           2141220 |             0 |             1 | pitch         | -               | True   | False       |                  32 | std::stable_sort |   262144           |                   191 | True        |
| sort_buffer       | sort_2048KB  |       914.1 |    1025      |               1 |     2141222 |           2141220 |             0 |             1 | pitch         | -               | True   | False       |                   4 | std::stable_sort |        2.0975e+06  |                    24 | True        |
| sort_buffer       | sort_16384KB |       932.5 |    1076      |               1 |     2141222 |           2141220 |             0 |             1 | pitch         | -               | True   | False       |                   1 | std::stable_sort |        1.67799e+07 |                     3 | True        |
| sort_buffer       | sort_65536KB |       985.1 |    1146      |               1 |     2141222 |           2141220 |             0 |             1 | pitch         | -               | True   | False       |                   0 | std::stable_sort |        4.50002e+07 |                     0 | True        |

## Index sizes (after ANALYZE TABLE)

| run               | table   | index           |    rows |   pages |   leaf_pages |   size_mb |   bytes_per_row |
|:------------------|:--------|:----------------|--------:|--------:|-------------:|----------:|----------------:|
| idx_pitcher       | pitch   | PRIMARY         | 2141219 |   14004 |        13971 |     218.8 |           107.2 |
| idx_pitcher       | pitch   | x_pitcher       | 2141219 |    2532 |         2177 |      39.6 |            19.4 |
| idx_pitcher_speed | pitch   | x_pitcher_speed | 2141219 |    3110 |         2702 |      48.6 |            23.8 |
