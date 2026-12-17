# data/

Client data is **never committed**. `data/raw/` is gitignored.

## Buildots prediction history (FDE-5565)

Put the weekly `offline_task_predictor_<YYYY-MM-DD>.xlsx` workbooks in `data/raw/`.
The set received on 9 Nov 2026 has 27 files (weeks 2026-04-27 → 2026-11-02, with 2026-09-21 missing).

To read them from somewhere else, set `BUILDOTS_RAW_DIR`:

```sh
BUILDOTS_RAW_DIR=/path/to/workbooks jupyter lab
```

The sheet layout and parsing rules are documented in `src/buildots_forecasting/ingest.py`.

## CloudFactory throughput actuals

Download the ops team's two Google Sheets as **xlsx** (File → Download → Microsoft Excel) into `data/actuals/`, keeping their names:

* `Buildots - Throughput Tracker.xlsx` (tabs used: `Positioner - Throughput`, `Repo- Throughput`, and the summary tabs for checks)
* `DU Goal Copy.xlsx` (tab used: `ES- Throughput 2026`)

They contain staff emails and performance notes: keep them local. `*.xlsx` and `*.csv` are gitignored.
Override the folder with `BUILDOTS_ACTUALS_DIR`. Parsed rows are cached in `data/interim/` and rebuilt when either file changes.
Loading rules, including the week-label rule, are documented in `src/buildots_forecasting/actuals.py`.
