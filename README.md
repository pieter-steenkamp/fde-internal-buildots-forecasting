# fde-internal-buildots-forecasting

Internal FDE engagement: **Buildots Forecasting**.

Buildots send CloudFactory a weekly forecast of the work they will need, and
CloudFactory plans its workforce from it. Our experience is that the forecast is
inaccurate and usually too low. This project has two goals:

1. **Variance analysis.** Show, week by week, the difference between Buildots'
   forecast (scheduled person-hours per tier) and the hours CloudFactory
   actually worked.
2. **Accurate predictions.** Build our own forecast from CloudFactory's actual
   hours worked, and show that it predicts them better than Buildots' forecast.

Current result for *Manual Positioning Tasks Tier 1* (notebook 03, target weeks
3 May - 8 Nov 2026):

- Buildots' forecast was too low in 22 of 25 weeks, with a total shortfall of
  15,213 h (31.5% of hours worked).
- Our forecast (simple exponential smoothing, selected from 10 candidate models and ensembles on an 80/20 training/validation split) has an average error of 15.5%, against 33.1% for Buildots'.

The variance figures depend on how Buildots' tiers are mapped to CloudFactory's
task codes, and on comparing scheduled hours with hours worked. Both still need
confirming: see [`OPEN_QUESTIONS.md`](OPEN_QUESTIONS.md).

> Temporary home. This repo moves to `cloudfactory/fde-internal-buildots-forecasting`
> (from `cloudfactory/fde-engagement-template`) once GitHub org access is granted.

## Anchors

- Jira Epic: [FDE-5222](https://cloudfactory.atlassian.net/browse/FDE-5222)
- Confluence (canonical for scope, specs, decisions): [Buildots Forecasting — November 2026–TBD](https://cloudfactory.atlassian.net/wiki/spaces/FD/pages/4919820291)

Specs live in Confluence, not here. This repo holds code, ADRs (`/decisions/`) and pointers.

## Getting started

```sh
conda create -n buildots-forecasting python=3.12 pip
conda activate buildots-forecasting
pip install -r requirements.txt
python -m ipykernel install --user --name buildots-forecasting --display-name "buildots forecasting"
# put the Buildots workbooks in data/raw/ and the ops trackers in data/actuals/ (see data/README.md)
jupyter lab notebooks/
```

Notebooks use the **buildots forecasting** kernel. Run one end to end without opening it:

```sh
jupyter nbconvert --to notebook --execute --inplace notebooks/01_predictions_feed_eda.ipynb
```

## Layout

| Path | What |
|---|---|
| `notebooks/01_predictions_feed_eda.ipynb` | FDE-5565: EDA of Buildots prediction history |
| `notebooks/02_weekly_forecast_vs_actual.ipynb` | Weekly Buildots forecast vs CloudFactory actuals, and our own forecast vs Buildots |
| `notebooks/03_tier1_forecast_deep_dive.ipynb` | Manual Positioning Tasks Tier 1: variance analysis (Buildots' forecast vs hours worked) and our own forecast (10 candidate models and ensembles tested against simple baselines, the best selected, then its accuracy, uncertainty and forecast for the coming weeks) |
| `src/buildots_forecasting/ingest.py` | Loads the weekly workbooks into tidy frames |
| `src/buildots_forecasting/actuals.py` | Loads the ops throughput trackers into weekly actuals |
| `src/buildots_forecasting/model.py` | Weekly walk-forward forecast from CF actuals (damped-trend ETS) |
| `src/buildots_forecasting/plotting.py` | Shared chart style |
| `tools/build_nb02.py` | Regenerates notebook 02 (`python tools/build_nb02.py notebooks/02_weekly_forecast_vs_actual.ipynb tools/nb02_findings.md tools/nb02_model_findings.md`, then execute) |
| `tools/build_nb03.py` | Regenerates notebook 03 (`python tools/build_nb03.py notebooks/03_tier1_forecast_deep_dive.ipynb tools/nb03_findings.md`, then execute) |
| `OPEN_QUESTIONS.md` | Questions to confirm with Buildots and ops: the tier-to-task mapping and how it's implemented, task code AP, the measures, and how the workbooks were produced |
| `data/` | Local data only (gitignored), see `data/README.md` |
