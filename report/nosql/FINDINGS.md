# MySQL vs MongoDB: findings

## The two representations

**MySQL** stores the data in the six normalized tables. `pitch` (2.14 M rows)
references `at_bat` (550 K), which references `game`, and `player` is
referenced twice per at-bat.

**MongoDB** (7.0, WiredTiger) holds one document per plate appearance in
`statcast.at_bats`, with the pitches embedded as an ordered array:

```
{ game_pk, at_bat_number,
  game:    { date, season, home_team, away_team },         copied from game
  pitcher: { id, name, throws },  batter: { id, name, bats, stand },
                                                           copied from player
  inning, inning_topbot, outs_when_up, events, runners: {...}, ...
  pitches: [ { pitch_number, pitcher_id, pitch_code, release_speed, ... 23 fields }, ... ] }
```

It holds the same data as MySQL: 550,519 documents with 2,141,219 embedded
pitches, built from MySQL by `nosql/build_mongo.py` in 1.5 minutes. NULL
columns are left out of the documents rather than stored. Both systems
returned the same answer for every comparison (`same_answer` in
`results.csv`).

**Method.** Both databases ran on the same machine (Docker, 12 CPUs,
in-memory). Each case was run 3 times to warm up, then timed 3 times and the
median taken, from Python (PyMySQL / PyMongo), so the times include each
driver's decoding. Reproduce with `python nosql/compare.py`.

## Results

| case | MySQL | MongoDB | faster |
|---|---:|---:|---|
| fetch one complete at-bat (avg of 500) | 1.04 ms (5-way PK join) | **0.70 ms** (1 document) | Mongo, 1.5× |
| fetch one complete game (avg of 50) | 12.3 ms | **4.3 ms** | Mongo, 2.9× |
| Q4 whiff rate by pitch type, as written | 3,851 ms | 3,489 ms | Mongo, 1.1× |
| Q4 rewritten to group first, then join | **1,382 ms** | (3,489 ms) | MySQL, 2.5× |
| Q5 batter hand vs pitcher hand | **1,128 ms** (2 joins) | 1,285 ms (no join) | MySQL, 1.1× |
| Q2, no secondary index | **470 ms** | 527 ms | MySQL, 1.1× |
| Q2, with an index | **1.3 ms**, 54 rows read | 3.0 ms, 357 documents read | MySQL, 2.3× |

| storage | MySQL | MongoDB |
|---|---:|---:|
| data | 262.8 MB (InnoDB pages, uncompressed) | 1,223 MB as BSON; **343 MB on disk** (snappy-compressed) |
| indexes | 65.9 MB (PKs + at_bat/game FK indexes) | 10.3 MB (`_id` + `(game_pk, at_bat_number)`) |
| Q2 index | 48.6 MB `pitch(pitcher_id, release_speed)` | 6.6 MB `{pitches.pitcher_id, game.date}` |

## Where each model helps and hurts

**1. Reading a whole unit: documents win.** A complete at-bat is one index
lookup and one contiguous document in Mongo. In MySQL it is a join across
five tables (at_bat, game, the player table twice, and pitch), all by primary
key. Mongo is 1.5× faster for one at-bat and 2.9× faster for a whole game,
where MySQL also sends the at-bat, game and player columns again on every
pitch row of the join result. This is the advantage the proposal predicted:
the data is stored in the shape the application reads it.

**2. Aggregating over the embedded array: `$unwind` costs, but the first
result is misleading.** Mongo first appeared to win Q4 (3.5 s vs 3.9 s). The
reason is in the plans: the Mongo pipeline groups the 2.14 M pitches into 18
groups and then `$lookup`s the 18 pitch names, while the SQL joins every one
of the 2.13 M rows to `pitch_type` and then groups (the nested loop studied
in E4). Written the same way, grouping first and then joining, MySQL takes
**1.38 s, 2.5× faster than Mongo**. Mongo has to read 550 K documents, about
1.2 GB of BSON, and `$unwind` them into 2.14 M intermediate documents. MySQL
scans fixed-width rows of about 107 bytes. For "every pitch" questions, the
flat relational table is the more natural shape.

**3. Copying parent fields removes joins, but every query then reads the
whole document.** Q5 needs no join in Mongo, since the batter's and
pitcher's hands are copied into each document, yet it is still 14 % slower
than MySQL's two joins. Q5 only needs four small fields per at-bat, but
Mongo reads each whole 2.3 KB document, embedded pitches included. MySQL
scans the narrow `at_bat` table (about 80 bytes per row) and does 1.1 M
in-memory primary-key lookups into a 2,075-row `player` table, which is
cheap. Embedding pitches makes at-bat-level questions pay for data they
do not use.

**4. Indexes on array fields work, but cannot provide sort order inside the
array.** A multikey index on `pitches.pitcher_id` (plus `game.date`) finds
the 357 at-bats Misiorowski pitched in the window. Then every pitch in them
has to be unwound, filtered (a mid-at-bat pitching change can put two
pitchers in one array) and sorted. MySQL's `(pitcher_id, release_speed)`
index returns pitches already in velocity order and stops after 20 matches,
54 rows in total (see E2/E3). The Mongo index is 7× smaller (6.6 vs 48.6
MB), because it has one entry per at-bat rather than per pitch and uses
prefix compression. The same per-document granularity is what limits it.

**5. Storage: the flexible schema repeats field names, and compression
makes up for it.** Each pitch stores its 23 field names next to its values,
so the uncompressed BSON is 4.7× the size of MySQL's table data (1,223 vs
263 MB). WiredTiger compresses that repetition well, and on disk the
collection is 343 MB, about the size of MySQL's data plus indexes (329 MB).
Shorter field names would shrink the BSON at the cost of readable
queries. MySQL's types are fixed and narrow (DECIMAL(4,1) = 3 bytes), and
its NULLs cost a bit in the row header. Mongo saves space by leaving NULL
fields out of documents entirely, which matters because batted-ball fields
are missing on two thirds of pitches.

## Takeaways for the report

- **Use documents when the application reads whole units**: show me this
  at-bat, replay this game. One read, no join, 1.5–3× faster here.
- **Use relational tables when queries cut across units**: every pitch of a
  type, a pitcher's pitches across games, aggregates over the whole fact
  table. Narrow rows, composite indexes that provide order, and a join
  optimizer beat `$unwind` over embedded arrays (2.3–2.5× here, once the SQL
  is written to aggregate before joining).
- **The comparison depends on how each query is written.** The SQL Q4 was
  first slower than Mongo only because of where the join sat in the plan.
  Each system has to be given the strategy the other used before the
  results can be compared.
- **Duplication has a cost in Mongo too:** player names and teams are copied
  into 550 K documents. Renaming a player means updating every one of their
  at-bats, which is one row in MySQL. That is the update-anomaly argument
  for normalization, here as a measurable write cost.
