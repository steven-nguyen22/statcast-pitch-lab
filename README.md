# MLB Statcast Pitch Database (DSCI 551)

Three regular seasons of MLB Statcast data (2024-2026, 2,141,219 pitches) loaded into a normalized
six-table MySQL database, with a ten-query analyst workload, six physical-design experiments measured
with `EXPLAIN ANALYZE`, a MongoDB comparison, and a React web interface (**Pitch Lab**) that queries
both databases live.

The full write-up is in [report/DSCI551_Final_Report.pdf](report/DSCI551_Final_Report.pdf).

## Main results

- MySQL used `idx(pitch_code)` for four-seam fastballs (31% of rows), where a full scan was faster. The measured break-even is about 16% selectivity.
- The index `(pitcher_id, release_speed)` answers Q2 in about 1.3 ms, reading 54 rows with no sort step. With no index the query reads 2.14 M rows in about 480 ms.
- A hash join beat MySQL's nested-loop choice by 26% (Q4) and 31% (Q5).
- Clustering on the natural composite key makes one game's pitches 127x faster to fetch than a surrogate key, at a cost of 3.5 bytes per entry in every secondary index.
- MongoDB is faster for reading a whole at-bat or game. MySQL is faster for queries that cut across at-bats.

## Repository layout

| Path | Contents |
| --- | --- |
| `sql/01_schema.sql` | Schema: six tables, primary and foreign keys |
| `sql/02_staging.sql`, `03_transform.sql`, `03_finalize.sql` | Staging table and the transform into the normalized tables |
| `sql/04_experiment_baseline.sql` | Drops the foreign-key indexes InnoDB adds to `pitch`, so experiments start from primary keys only |
| `sql/lookups/` | The 30 teams and 18 pitch types |
| `sql/queries/q01.sql` ... `q10.sql` | The workload. Each header gives the question, operations and selectivity |
| `etl/fetch.py` | Downloads Statcast data month by month with `pybaseball` |
| `etl/load.py` | Rebuilds the database from the CSVs and prints a verification report |
| `workload.py` | Shared helpers: loads the query files, binds parameters, parses plan features |
| `bench/` | `experiments.py` defines the indexes and queries; `run_experiment.py` measures them; `run_workload.py` runs the baseline |
| `nosql/` | `build_mongo.py` builds one document per at-bat; `compare.py` runs the MySQL vs MongoDB cases |
| `app/api.py` | FastAPI server. The browser never sends SQL, only a query name and parameters |
| `app/web/` | React + TypeScript interface |
| `report/` | Final report PDF, experiment results (`experiments/FINDINGS.md`), MongoDB results (`nosql/FINDINGS.md`) and baseline plans (`workload/`) |

## Requirements

- Docker Desktop
- Python 3.11 or newer
- Node.js 18 or newer

```
py -m pip install -r requirements.txt
npm install --prefix app/web
```

Use `python` instead of `py` on macOS or Linux.

## Build the data (one time)

1. Start MySQL 8.4 and MongoDB 7:
```
docker compose up -d
```

2. Download the three seasons (about an hour; an interrupted run resumes):
```
py etl/fetch.py
```

3. Load MySQL and verify it:
```
py etl/load.py
```

4. Drop the foreign-key indexes on `pitch` for the experiments:
```
docker exec -i statcast-mysql mysql -uroot -pstatcast < sql/04_experiment_baseline.sql
```

5. Build the MongoDB collection:
```
py nosql/build_mongo.py
```

Connection settings are in `config.py`. The database credentials are for the local Docker containers only.

## Run the web app

Start the databases (skip if already up):
```
docker compose up -d
```

Start the API (leave this terminal open):
```
py -m uvicorn api:app --app-dir app --port 8000
```

Start the website (in a second terminal):
```
npm run dev --prefix app/web
```

Open http://localhost:5173.

## Re-run the measurements

```
py bench/run_workload.py
py bench/run_experiment.py --all
py nosql/compare.py
```

`run_experiment.py` takes about 10 minutes and overwrites `report/experiments/`. It can also run one experiment (`e1` to `e6`). Timings vary a little between runs.

## Data source

MLB Statcast, published by Baseball Savant and retrieved with [pybaseball](https://github.com/jldbc/pybaseball). Used for coursework.
