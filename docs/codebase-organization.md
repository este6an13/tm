# Codebase Organization

How the repo is laid out today and how data moves through it. It documents the current state, not an ideal one; the last section lists the known rough edges worth refactoring when they start to hurt.

## Layout

```
tm/
├── src/
│   ├── data/                 # data pipeline: download, sample, persist, load
│   │   ├── pipeline.py       #   entry point: run() executes the whole pipeline
│   │   ├── sampling/
│   │   │   ├── dates.py      #   stratified date sampling (year, month, day type)
│   │   │   └── stations.py   #   station sampling from downloaded files
│   │   ├── download.py       #   download, unzip and post-process daily CSVs
│   │   ├── populate.py       #   aggregate events into window counts, upsert to DB
│   │   ├── load.py           #   read counts back as one row per (date, station)
│   │   ├── files.py, utils.py
│   ├── db/                   # persistence
│   │   ├── models.py         #   SQLAlchemy models
│   │   ├── repo.py           #   one repository class per model
│   │   └── session.py        #   engine, SessionLocal, tm.db location
│   ├── eda/                  # exploratory analyses, one script per question
│   │   ├── day_type.py       #   are WD / SA / SH profiles different?
│   │   ├── seasonality.py    #   do weekday profiles change across months?
│   │   ├── clusters.py       #   can stations be grouped by profile shape?
│   │   ├── utils.py          #   shared time-series helpers (profiles, columns)
│   │   └── artifacts/        #   everything an analysis writes to disk
│   │       ├── plots.py      #     figure builders and savers
│   │       ├── tables.py     #     CSV table writers
│   │       ├── load.py       #     read artifacts back (e.g. for later plots)
│   │       └── utils.py      #     record_artifact: register an artifact in the DB
│   └── utils/                # domain and cross-cutting helpers
│       ├── day_types.py      #   WD / SA / SH and get_day_type
│       ├── co_holidays.py    #   Colombian holidays
│       ├── seeds.py          #   every random seed, by purpose
│       ├── hash.py           #   hash_params for artifact provenance
│       ├── times.py          #   HHMM ↔ minutes
│       ├── plotting.py       #   shared color palettes
│       └── logging.py        #   success / info / warning / error console helpers
├── alembic/, alembic.ini     # schema migrations
├── data/                     # downloaded CSVs (check_ins/daily, check_outs/daily); folders tracked, files ignored
├── artifacts/eda/            # analysis outputs (CSV, JPG); folders tracked, files ignored
├── docs/                     # this file and the coding style guide
└── tm.db                     # SQLite database, git-ignored
```

## The three layers

**1. Data pipeline (`src/data`).** `pipeline.run()` runs it end to end:

1. `sample_dates`: stratified sample of dates, `STRATUM_SIZE` per (year, month, day type). The run is stored as a `DateSamplingRun`.
2. `get_files`: download check-in and check-out ZIPs from the TransMilenio open data bucket for those dates, unzip, and post-process each CSV down to `time`, `station_code`, `station_name` (plus `events` for check-outs).
3. `sample_stations`: read stations from a few files, deduplicate by code, sample `N_STATIONS`. Stored as a `StationSamplingRun`.
4. `populate_counts`: for each sampled date and station, aggregate events into `WINDOW_MINUTES` windows between `TIME_MIN` and `TIME_MAX` and upsert them into `counts`. Processed files are tracked so reruns skip them.

**2. Persistence (`src/db`).** SQLite through SQLAlchemy 2. Scripts never query models directly; they go through repositories (`CountsRepo`, `StationRepo`, `ArtifactRepo`, ...), which share `get_by`, `exists`, `get_all_by` and `add` from `BaseRepo`.

| Table | One row per | Notes |
|---|---|---|
| `counts` | station × date × time window | `count_in`, `count_out`, `day_type`, `day_of_week`, `window_minutes`; time as `HHMM` int |
| `stations` | station | unique `code`, `name` |
| `processed_files` | file × process type | makes the populate step idempotent |
| `date_sampling_runs`, `station_sampling_runs` | sampling run | parameters, seed and result, unique on parameters |
| `artifacts` | artifact × params hash | provenance of everything in `artifacts/` |

**3. Analyses (`src/eda`).** Each script answers one question and follows the same shape:

```
analysis()
  ├─ params (UPPER_CASE locals) → params_dict → hash_params
  ├─ get_complete_dates(...)      → (date, station_id) pairs that pass completeness
  ├─ load_counts(station_dates=…) → one row per (date, station), ti_/to_ columns
  ├─ per station: analyze_station(...) → statistics (+ per-station artifacts)
  └─ global artifacts: tables.*, plots.*
```

## Shared data shape

`load_counts` pivots the long `counts` table into one row per (date, station):

```
year, month, day, time, day_type, day_of_week, station_id, station_code, station_name,
ti_400, to_400, ti_415, to_415, ..., ti_2300, to_2300
```

`src/eda/utils.py` turns that into what analyses consume:
- `station_time_series` → two frames (check-ins, check-outs) with the prefix columns plus that direction's time columns, missing windows filled with 0.
- `station_median_profile` / `station_normalized_profile` → median weekday profile per direction, and its shape version (each direction sums to 1, concatenated).

**Completeness.** `get_complete_dates` keeps a (date, station) only if at least 90% of the core-hours windows (06:00–19:45) have data. Windows with no trips have no row in the source, so quiet early-morning and late-night windows are zeros, not gaps; only gaps during core hours indicate an outage.

## Artifacts

- Files are written to `artifacts/eda/day_type/` as `<hash7>_<name>.<csv|jpg>`, and each one is registered with `record_artifact(name, params_str, params_hash)`, so any file can be traced back to the exact parameters that produced it. Station-level artifacts add the station id: `<hash7>_<station_id>_<name>`.
- The catalogue of artifact names and what each shows lives in the README ("Artifacts Reference").

## Adding a new analysis

1. Create `src/eda/<question>.py` with an `analysis()` entry point following the shape above.
2. Put every input that changes the output in `params_dict` (including the station-date list and seeds), so the hash changes when the result can change.
3. Write figures in `artifacts/plots.py` (`_make_<name>` + `<name>`) and tables in `artifacts/tables.py`, both ending in `record_artifact`.
4. Move helpers to `src/eda/utils.py` only once a second analysis needs them.
5. Add the new artifacts to the README reference.

## Known rough edges

Left as they are for now; worth fixing when they get in the way.

- **Artifact folder.** All analyses write to `artifacts/eda/day_type/`, including seasonality and clusters. A folder per analysis would be clearer.
- **Seasonality results aren't persisted.** `seasonality.py` prints its monthly R values instead of writing a table artifact.
- **Duplicated code across analyses.** `sample_with_replacement`, the bootstrap loop and the within/between distance functions are copied between `day_type.py` and `seasonality.py`.
- **`load_counts` pivot is quadratic.** `t_counts_dataframe` searches its list linearly for every row; a dict keyed by (date, station) would make it linear.
- **Figures aren't always closed.** Some plot functions don't call `plt.close`, which triggers matplotlib's "too many figures" warning on big runs.
- **Schema management is split.** `session.py` calls `create_all` on import while `alembic/` holds migrations; changes to models should go through alembic.
- **Small leftovers.** `main.py` is the `uv init` placeholder, the `pyproject.toml` description is the default, the dendrogram artifact is spelled `dendogram`, and `get_complete_dates` takes `time_min`/`time_max` that are clipped to core hours internally.
- **Configuration.** Pipeline and analysis parameters are hardcoded in `run()` / `analysis()`; the comments already flag them as future configuration.
