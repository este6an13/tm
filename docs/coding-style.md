# Coding Style

The conventions this codebase was written with, while it was written by hand. New code (human or AI generated) should follow them so the repo keeps reading as one voice. They're a baseline, not a constraint: a better pattern can replace one of these, but then it should replace it everywhere and be recorded here.

## Language and tooling

- Python 3.13, managed with `uv`. Run scripts as modules from the repo root: `uv run python -m src.eda.day_type`.
- Formatting follows `black`/`ruff` defaults: 88 columns, double quotes, trailing commas in multi-line calls.
- Imports are sorted in three blocks: standard library, third party, local. Local imports are always absolute from `src.`.
- Prefer `from module import name` over module aliases: `from numpy import median, percentile`, `from pandas import DataFrame, read_csv`, `from scipy.spatial.distance import cdist, pdist`. The exceptions are conventional ones: `import matplotlib.pyplot as plt`, `import logging`.

## Structure: small functions, no classes

- The code is procedural. Logic lives in small, top-level functions that each do one step, and bigger steps are compositions of them (`post_processing` calls `standardize_columns`, `split_station_column`, `rename_columns`, `drop_columns`).
- Classes are only used where a library expects them: SQLAlchemy models, repositories, a `logging.Formatter`.
- **Private core, public wrapper.** The pure computation goes in an `_underscore` function; the public function with the same name adds the side effects (database, logging, files):
  - `_sample_dates` / `sample_dates`
  - `_sample_stations` / `sample_stations`
  - `_analyze_time_series` / `analyze_time_series`
  - `_make_sg_profile_plot` (builds and returns the figure) / `sg_profile_plot` (saves it and records the artifact)
- Every runnable script ends with a single entry point, `run()` for the data pipeline and `analysis()` for EDA scripts, and the guard:

  ```python
  if __name__ == "__main__":
      analysis()
  ```

## Parameters, seeds and reproducibility

- Parameters of a run are `UPPER_CASE` locals at the top of the entry point, grouped under a comment, with a note when they should eventually become configuration:

  ```python
  # analysis params
  TIME_MIN = 400
  TIME_MAX = 2300
  WINDOW_MINUTES = 15
  ```

- Fixed module-level constants are also `UPPER_CASE`: paths, URLs, `BOOTSTRAP_ITER`, column lists, `CORE_TIME_MIN`.
- Every source of randomness has a named seed in `src/utils/seeds.py`, one per purpose (`SEED_SAMPLING_DATES`, `SEED_BOOTSTRAP_SG_TIME_SERIES`, `GENERIC_SEED` for presentation-only randomness such as plot jitter). Never seed with a literal in place.
- Anything that produces results records the parameters that produced it:
  - sampling runs are stored as rows (`DateSamplingRun`, `StationSamplingRun`) with a unique constraint on their parameters;
  - analyses build a `params_dict` with every input that changes the output (including the station-date list and seeds), hash it with `hash_params`, and every artifact is recorded with that hash and saved with `params_hash[:7]` as a filename prefix.
- Steps are idempotent: skip work already done (`file_exists`, `is_processed`), upsert instead of insert, warn on "already exists" instead of failing. A `redownload` / `repopulate` flag forces the work.

## Naming

- `snake_case` for functions and variables, `PascalCase` for classes, `UPPER_CASE` for constants.
- DataFrames end in `_df` (`counts_df`, `station_df`, `day_type_df`); loops over groups name the key and the frame: `for station_id, station_df in counts_df.groupby("station_id"):`.
- Domain abbreviations, used consistently across code and artifact names:

  | Abbreviation | Meaning |
  |---|---|
  | `g` | day type (group) |
  | `WD`, `SA`, `SH` | weekday, Saturday, Sunday/holiday |
  | `s` | station, used as a prefix: `sg` = station × day type, `sm` = station × month, `swd` = station × weekday |
  | `ti_<time>`, `to_<time>` | check-in and check-out count columns for a time window (`ti_415`) |
  | `ins`, `outs` | the two directions |
  | `time_int` | time as `HHMM` integer (`445` = 04:45) |
  | `dsrun`, `ssrun` | date and station sampling runs |
  | `R`, `w`, `b` | between/within ratio, within distances, between distances |

- Artifact names read scope, content, kind and direction: `sg_r_ci_table_ins`, `g_mr_ci_p_table_outs`, `sg_profile_plot`, `sg_dist_matrix_anomalies`.
- A list that accumulates rows for an artifact gets the artifact's name with a leading underscore: `_sg_r_ci_table_ins.append((...))`.

## Comments

- Comments are lowercase, conversational and explain **why**, often in the first person plural: "we deduplicate by code: the same station can change its name through time, but not its code".
- A short comment goes above a function instead of a docstring; docstrings are rare (used for module-level notes or the station id legend in `analysis()`).
- Known limitations and accepted trade-offs are written down where they happen ("we may end up with an old name for a station, that's a limitation we're gonna accept").
- When a value has a non-obvious shape, document it inline: `# results are of the form {'WD': (observed R, (lo, hi)), ...}`.

## Types

- Type hints on signatures where they clarify the contract, mostly in the data layer: `Path`, `list[date]`, `tuple[int, str] | None`, `Literal["INS", "OUTS"]`.
- Domain enums are `Literal` aliases plus `Final` constants (`type DayType = Literal["WD", "SA", "SH"]`).
- Analysis code is lighter on hints; don't add them for their own sake.

## Data handling

- pandas for loading and reshaping, numpy/scipy for the math. Matrices come out of frames with `.values` after selecting the time columns.
- Select columns by inclusion (`time_series_columns`) rather than `drop`, so new metadata columns can't leak into a computation.
- Results are passed around as plain tuples and dicts, not custom objects.
- Medians and percentiles over means when summarizing count data.

## Logging and errors

- Console output goes through `src/utils/logging.py`: `success`, `info`, `warning`, `error`. Messages are f-strings, start with an emoji that hints at the event, and are lowercase: `success(f"✅ file {csv_fname} successfully downloaded")`.
- Validate inputs early and raise the specific built-in exception (`ValueError`, `TypeError`); `match` is fine for mapping enumerated inputs.
- In loops over files, a recoverable failure is logged with `error(...)` and skipped with `continue`; an unrecoverable one is logged and raised (`RuntimeError`).

## Plots

- One function builds the figure (`_make_*`, returns `fig`), another saves it (`fig.savefig(path, dpi=200, bbox_inches="tight")`) and calls `record_artifact`.
- Colors live in `src/utils/plotting.py` and are reused across figures (`DAY_TYPES_COLORS`, `MONTHS_COLORS`, `WD_COLORS`).
- Time axes use minutes since midnight (`time_int_to_minutes`) so windows are evenly spaced, with `HH:MM` tick labels.
- Title on the figure (`suptitle`), short left-aligned panel titles, top and right spines removed, light grid.

## Commits

- Short, lowercase, imperative subject: `add rain cloud plot for distances distributions`, `move artifact generation to the bottom`. `fix:` prefix for bug fixes.
- One logical change per commit.
