import sys
from pathlib import Path

import nbformat as nbf

out = sys.argv[1]
findings_path = Path(sys.argv[2]) if len(sys.argv) > 2 else None
nb = nbf.v4.new_notebook()
cells = []
md = lambda s: cells.append(nbf.v4.new_markdown_cell(s.strip()))
code = lambda s: cells.append(nbf.v4.new_code_cell(s.strip()))

md("""
# Manual Positioning Tasks Tier 1: Buildots' forecast vs hours worked, and our own forecast

**Ticket:** [FDE-5565](https://cloudfactory.atlassian.net/browse/FDE-5565) follow-up · **Builds on:** `02_weekly_forecast_vs_actual.ipynb`

**Why this notebook exists.** Buildots send CloudFactory a weekly forecast of the work they will need, and CloudFactory plans its workforce from it. Our experience is that the forecast is inaccurate and usually too low. This notebook tests that for one tier, *Manual Positioning Tasks Tier 1*, and answers two questions:

1. **Variance analysis (Part 1).** Week by week, how far is Buildots' forecast from the hours CloudFactory actually worked, and in which direction?
2. **A better forecast (Part 2).** Can a forecast built from CloudFactory's own actuals predict those hours accurately, and how does it work?

The answers are summarised in the findings below; the sections after them show the evidence.

**The comparison.**

| Buildots' forecast | CloudFactory's actuals |
|---|---|
| Tier *Manual Positioning Tasks Tier 1* | Task codes IM + MM + AP + LA, summed |
| Scheduled person-hours per week | Hours worked per week |

**Where these terms come from in the input files:**

* **Forecast tier** *Manual Positioning Tasks Tier 1*: a row label in the `WorkShifts` sheet of Buildots' weekly workbooks, `offline_task_predictor_<Monday>.xlsx`. Each row reads `<Tier> (<Measure>)`.
* **Scheduled person-hours:** the `WorkShifts` rows with measure `Scheduled Hourly` give the number of people Buildots schedule for each hour. Summing those hours over a week gives person-hours.
* **Task codes IM, MM, AP, LA:** the `Task` column of the `Positioner - Throughput` tab in CloudFactory's `Buildots - Throughput Tracker.xlsx`. The file has only the codes, with no legend. Slack threads with Buildots give IM = Improve Mikumator (correcting the automatically computed walking path of a 360° site video), MM = Manual Major (placing anchor points that pin the video to the floor plan) and LA = Level Attachment (assigning the video to the right floor). AP isn't defined anywhere we found.
* **Hours worked:** the `Hours worked` column of the same tab. There is one row per worker per week per task code. It is time spent on tasks, derived from throughput, so it is lower than shift time (notebook 02, caveat 1).
* **Week label:** the `Date` column of the same tab. It holds one date per week, a Sunday up to early August 2026 and a Saturday after. Notebook 02, section 2 explains how both are mapped to Sunday-Saturday weeks.

**Two assumptions to confirm** (both in [`OPEN_QUESTIONS.md`](../OPEN_QUESTIONS.md)):

* **The mapping.** The four task codes are taken to be the work behind this tier. Buildots' own workbooks support three of them: the `Predictions-Manpower` sheet, which splits each tier into task types, lists *Improve Mikumator*, *Manual Majors* and *Level Attachment* under this tier in all 27 workbooks. That matches IM, MM and LA. **AP is not listed**, so it may belong elsewhere. Section 2 shows the variance with and without AP. Part 1 depends on the mapping. Part 2 forecasts CloudFactory's own hours, so it holds whatever the mapping.
* **The measures.** Scheduled person-hours are compared directly with hours worked, without rescaling. Hours worked count only time on tasks, so if Buildots' scheduled hours are meant to cover whole shifts, the real shortfall is larger than shown here.
""")

code("""
import os
import sys
import warnings
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from statsmodels.tsa.holtwinters import ExponentialSmoothing

REPO = Path.cwd().resolve().parent if Path.cwd().name == "notebooks" else Path.cwd().resolve()
sys.path.insert(0, str(REPO / "src"))

from buildots_forecasting import actuals as A
from buildots_forecasting.ingest import load_all
from buildots_forecasting.model import LAG_WEEKS, MIN_HISTORY, clean_history
from buildots_forecasting.plotting import REFERENCE, SERIES, TEXT_SECONDARY, apply_style, tier_color

apply_style()
pd.set_option("display.width", 180)
pd.set_option("display.max_columns", 30)
warnings.filterwarnings("ignore", module="statsmodels")

RAW_DIR = Path(os.environ.get("BUILDOTS_RAW_DIR", REPO / "data" / "raw"))
ACTUALS_DIR = Path(os.environ.get("BUILDOTS_ACTUALS_DIR", REPO / "data" / "actuals"))
CACHE = REPO / "data" / "interim"
CACHE.mkdir(parents=True, exist_ok=True)

TIER = "Manual Positioning Tasks Tier 1"
# Actual streams summed for the tier. Keys are "<source> | <stream>": the source is the tracker tab
# ("Positioner - Throughput" -> "Positioner"), the stream is that tab's Task code.
# See src/buildots_forecasting/actuals.py.
COMPONENTS = ["Positioner | IM", "Positioner | MM", "Positioner | AP", "Positioner | LA"]
COLOR = tier_color(TIER)
OURS_COLOR, NAIVE_COLOR = SERIES[6], SERIES[2]
""")

md("""
# Part 1: Variance analysis

## 1. The data

**Buildots' forecast:** weekly scheduled person-hours for the tier, from the 27 workbooks in `data/raw/`, one per Monday from 27 April 2026 (same derivation as notebook 02, section 1). The weekly totals are cached in `data/interim/`.

**Actuals:** weekly hours worked, the sum of the four task codes, from the full tracker history. The cache in `data/interim/` is shared with notebook 02.
""")

code("""
# Reading the 27 workbooks is slow, so the weekly totals are cached, keyed on the workbook files.
raw_files = sorted(RAW_DIR.glob("offline_task_predictor_*.xlsx"))
fc_cache, fc_stamp = CACHE / "forecast_weekly.pkl", CACHE / "forecast_weekly.stamp"
fc_key = "|".join(f"{p.name}:{p.stat().st_mtime_ns}" for p in raw_files)
if fc_cache.exists() and fc_stamp.exists() and fc_stamp.read_text() == fc_key:
    fc_all = pd.read_pickle(fc_cache)
else:
    dm = load_all(RAW_DIR)["demand"]
    dm = dm[dm["measure"] == "Scheduled Hourly"].copy()
    dm["day"] = dm["ts_local"].dt.tz_localize(None).dt.normalize()
    dm = dm[(dm["day"] >= dm["week"] + pd.Timedelta(days=6)) & (dm["day"] <= dm["week"] + pd.Timedelta(days=12))]
    dm["week_start"] = dm["week"] + pd.Timedelta(days=6)
    fc_all = dm.groupby(["week_start", "tier"])["value"].sum().unstack()
    fc_all.to_pickle(fc_cache)
    fc_stamp.write_text(fc_key)
WEEKS = pd.date_range(fc_all.index.min(), fc_all.index.max(), freq="7D")
bld = fc_all.reindex(WEEKS)[TIER]

src_files = [ACTUALS_DIR / A.TRACKER, ACTUALS_DIR / A.DU_GOAL]
cache, stamp = CACHE / "actual_rows.pkl", CACHE / "actual_rows.stamp"
key = "|".join(f"{p.name}:{p.stat().st_mtime_ns}" for p in src_files)
if cache.exists() and stamp.exists() and stamp.read_text() == key:
    rows = pd.read_pickle(cache)
else:
    rows = A.load_rows(ACTUALS_DIR)
    rows.to_pickle(cache)
    stamp.write_text(key)

HIST_START = WEEKS[0] - pd.Timedelta(weeks=(WEEKS[0] - pd.Timestamp("2024-03-31")).days // 7)
wk = A.split_two_week_labels(A.weekly(rows[rows["source"] == "Positioner"], HIST_START, rows["week_start"].max()))
wk["key"] = wk["source"] + " | " + wk["stream"]
comp = wk.pivot(index="week_start", columns="key", values="hours")
status = wk.pivot(index="week_start", columns="key", values="status")

y = comp[COMPONENTS].sum(axis=1, min_count=1)
split = (status[COMPONENTS] == "split").any(axis=1)

# Weeks excluded from scoring, judged on the comparison window as in notebook 02.
pa = y.reindex(WEEKS)
pex = split.reindex(WEEKS).fillna(False).astype(bool) | A.flag_anomalies(pa)
LATEST = max(w for w in WEEKS if pd.notna(bld[w]) and pd.notna(pa[w]))

pd.Series({
    "actual history from": y.first_valid_index().date(),
    "actual weeks": int(y.loc[y.first_valid_index():].notna().sum()),
    "Buildots weeks": int(bld.notna().sum()),
    "mean actual hours worked, comparison window": round(pa.mean()),
    "mean Buildots scheduled hours": round(bld.mean()),
}, name=TIER).to_frame()
""")

md("""
**What the total is made of.** The tier's actual is the sum of four task codes, and work moves between them: LA drops to almost nothing in October 2025 as IM and MM grow, and AP appears in 2026. Forecasting the sum avoids having to predict those moves. The sum still has real dips, such as late May and early June 2026, when AP is empty and the total falls to about 1,100 h.
""")

code("""
start = y.first_valid_index()
fig, ax = plt.subplots(figsize=(14, 4.6))
for i, k in enumerate(COMPONENTS):
    s = comp[k].loc[start:]
    ax.plot(s.index, s, color=SERIES[i], lw=1.3, label=k.split(" | ")[1])
ax.plot(y.loc[start:].index, y.loc[start:], color="#191919", lw=1.8, label="Sum (the forecast target)")
ax.set_title("Task codes and their sum")
ax.set_ylabel("Hours worked per week")
ax.set_ylim(bottom=0)
ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=5, fontsize=8.5)
ax.tick_params(axis="x", labelrotation=45)
fig.tight_layout()
""")

md("""
## 2. Variance: Buildots' forecast against hours worked

For each target week, **variance = hours worked − Buildots' scheduled hours**. A positive variance means Buildots' forecast was **too low**. It is also shown as a % of hours worked, the share of the work the forecast missed.

The comparison covers the 27 Buildots workbooks, target weeks 3 May to 8 Nov 2026 (the week of 27 Sep has no workbook). Weeks whose actual is unreliable are marked as excluded and left out of the summary; section 5 explains the two reasons. The summary is shown for all weeks too, to show the exclusions don't change the answer.
""")

code("""
var = pd.DataFrame({"Buildots scheduled (h)": bld, "hours worked (h)": pa})
var["variance (h)"] = var["hours worked (h)"] - var["Buildots scheduled (h)"]
var["variance, % of worked"] = 100 * var["variance (h)"] / var["hours worked (h)"]
var["excluded"] = pex
var = var.dropna(subset=["Buildots scheduled (h)", "hours worked (h)"])

fig, axes = plt.subplots(2, 1, figsize=(14, 7), sharex=True, gridspec_kw={"height_ratios": [2, 1.2]})
ax = axes[0]
x, b_, a_ = var.index, var["Buildots scheduled (h)"], var["hours worked (h)"]
ax.fill_between(x, b_, a_, where=a_ >= b_, interpolate=True, color=COLOR, alpha=0.15, lw=0, label="Buildots too low")
ax.fill_between(x, b_, a_, where=a_ < b_, interpolate=True, color=REFERENCE, alpha=0.3, lw=0, label="Buildots too high")
ax.plot(bld.index, bld, color=REFERENCE, ls="--", lw=1.6, marker="o", ms=3, label="Buildots scheduled hours")
ax.plot(pa.index, pa.where(~pex), color=COLOR, marker="o", ms=3.5, lw=1.6, label="Hours worked")
ax.plot(pa.index[pex], pa[pex], ls="none", marker="o", ms=8, mfc="white", mec=COLOR, mew=1.5, label="Excluded week")
ax.set_ylabel("Hours per week")
ax.set_ylim(bottom=0)
ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.16), ncol=5, fontsize=8.5)
ax = axes[1]
v = var["variance, % of worked"].where(~var["excluded"])
ax.bar(v.index, v, width=5, color=[COLOR if z >= 0 else REFERENCE for z in v.fillna(0)])
ax.axhline(0, color=TEXT_SECONDARY, lw=0.8)
ax.set_ylabel("Variance, % of worked")
ax.tick_params(axis="x", labelrotation=45)
fig.tight_layout()

def variance_summary(d):
    return {"weeks compared": len(d),
            "weeks Buildots too low": int((d["variance (h)"] > 0).sum()),
            "Buildots scheduled, total (h)": round(d["Buildots scheduled (h)"].sum()),
            "hours worked, total (h)": round(d["hours worked (h)"].sum()),
            "shortfall, total (h)": round(d["variance (h)"].sum()),
            "shortfall, % of hours worked": round(100 * d["variance (h)"].sum() / d["hours worked (h)"].sum(), 1),
            "median weekly variance, % of worked": round(d["variance, % of worked"].median(), 1),
            "median ratio worked / scheduled": round((d["hours worked (h)"] / d["Buildots scheduled (h)"]).median(), 2)}

pd.DataFrame({"clean weeks": variance_summary(var[~var["excluded"]]), "all weeks": variance_summary(var)})
""")

md("""
**Without AP.** Buildots' workbooks list only Improve Mikumator, Manual Majors and Level Attachment under this tier (see the introduction). If AP is excluded from the actuals, the shortfall is smaller but the direction is the same:
""")

code("""
C3 = [k for k in COMPONENTS if k != "Positioner | AP"]
y3 = comp[C3].sum(axis=1, min_count=1).reindex(WEEKS)
v3 = pd.DataFrame({"Buildots scheduled (h)": bld, "hours worked (h)": y3})
v3["variance (h)"] = v3["hours worked (h)"] - v3["Buildots scheduled (h)"]
v3["variance, % of worked"] = 100 * v3["variance (h)"] / v3["hours worked (h)"]
ex3 = split.reindex(WEEKS).fillna(False).astype(bool) | A.flag_anomalies(y3)
v3 = v3[~ex3].dropna()
pd.DataFrame({"IM + MM + AP + LA": variance_summary(var[~var["excluded"]]), "IM + MM + LA (no AP)": variance_summary(v3)})
""")

md("""
**Week by week.** The full table behind the chart.
""")

code("""
t = var.copy()
t.index = t.index.strftime("%d %b %Y")
t.index.name = "week starting"
t.round(0)
""")

md("""
# Part 2: Our forecast from actual data

Part 1 shows Buildots' forecast can't be used as it is. Part 2 builds a forecast from CloudFactory's own weekly hours worked, in four steps:

1. **What is known when, and cleaning** (sections 3 and 4): the rules every forecast follows.
2. **Candidates** (section 5): single models and ensembles (averages of several models), each tested in two ways, and the best one **selected** with a fixed rule.
3. **How the selected model works** (section 6).
4. **Results for the selected model** (sections 7 to 10): training and validation, walk-forward accuracy against Buildots, whether Buildots' forecast adds anything, and a forecast for the coming weeks.
""")

md("""
## 3. Timing: what is known when

Buildots' workbook dated Monday *M* (the date in its file name, `offline_task_predictor_<M>.xlsx`) forecasts the Sunday-Saturday week starting *M* + 6 days. On that Monday, the latest **complete** week of actuals is the one that ended two days earlier, which started 14 days before the target week. The week in between is still in progress.

So every forecast compared with Buildots, ours and the naive baseline, uses actuals up to **target week − 2** only, and forecasts two steps ahead from there. (The one-fit test in section 5 is the exception: it deliberately forecasts the whole validation period from a single fit.) The chart shows this for the latest week that has both a Buildots forecast and actuals.
""")

code("""
issue = LATEST - pd.Timedelta(days=6)
cutoff = LATEST - pd.Timedelta(weeks=LAG_WEEKS)
fig, ax = plt.subplots(figsize=(13, 2.4))
blocks = [
    (cutoff - pd.Timedelta(weeks=3), 3, "#cce3fd", "Earlier actuals (used)"),
    (cutoff, 1, "#6aabf1", f"Last week used\\n{cutoff:%d}-{cutoff + pd.Timedelta(days=6):%d %b}"),
    (cutoff + pd.Timedelta(weeks=1), 1, "#efefef", "In progress at issue:\\nnot used"),
    (LATEST, 1, OURS_COLOR, f"Target week\\n{LATEST:%d}-{LATEST + pd.Timedelta(days=6):%d %b}"),
]
for start_, n, colr, lab in blocks:
    ax.broken_barh([(start_, pd.Timedelta(weeks=n) - pd.Timedelta(hours=8))], (0, 1), color=colr)
    ax.text(start_ + pd.Timedelta(weeks=n) / 2, 0.5, lab, ha="center", va="center", fontsize=9,
            color="white" if colr in (OURS_COLOR, "#6aabf1") else "#191919")
ax.axvline(issue, color="#191919", lw=1.4)
ax.text(issue, 1.12, f"Buildots workbook issued Mon {issue:%d %b}", ha="center", fontsize=9)
ax.set_ylim(0, 1.35)
ax.set_yticks([])
ax.grid(False)
ax.set_title("Information available for the latest forecast", pad=18)
fig.tight_layout()
""")

md("""
## 4. Cleaning the history

Before each fit, the history up to the cutoff is cleaned ([`clean_history`](../src/buildots_forecasting/model.py)):

1. A week is **blanked** if it is missing or zero, or outside **0.6-1.6×** the median of the four weeks either side of it (itself excluded). Near the cutoff there are fewer than four weeks on the right, so the median uses what there is. Nothing after the cutoff is looked at.
2. Leading gaps are trimmed, and blanked weeks inside the history are **linearly interpolated**, because the models need an unbroken weekly series.

The chart shows the cleaning for the latest forecast. The band is the accepted range around each week's neighbour median.
""")

code("""
def anomaly_band(s, window=9):
    vals, h = s.to_numpy(float), window // 2
    med = []
    for i in range(len(vals)):
        n = np.r_[vals[max(0, i - h):i], vals[i + 1:i + 1 + h]]
        n = n[~np.isnan(n)]
        med.append(np.median(n) if len(n) else np.nan)
    return pd.Series(med, index=s.index)

def cleaned_at(series, cut):
    h = clean_history(series.loc[:cut]).dropna()
    return h.asfreq("7D").interpolate()

fig, ax = plt.subplots(figsize=(14, 4.6))
raw = y.loc[:cutoff]
raw = raw.loc[raw.first_valid_index():]
med = anomaly_band(raw)
bad = A.flag_anomalies(raw)
cleaned = clean_history(y.loc[:cutoff])
ax.fill_between(med.index, 0.6 * med, 1.6 * med, color="#efefef", lw=0, label="Accepted range (0.6-1.6x neighbour median)")
ax.plot(cleaned.index, cleaned, color=OURS_COLOR, lw=1.6, label="Cleaned history the model sees")
ax.plot(raw.index, raw.where(~bad), ls="none", marker="o", ms=4, color=COLOR, label="Actual, kept")
ax.plot(raw.index[bad & raw.notna()], raw[bad & raw.notna()], ls="none", marker="o", ms=8, mfc="white", mec=COLOR, mew=1.5, label="Actual, blanked")
for w in raw.index[raw.isna()]:
    ax.axvline(w, color="#f2a600", lw=0.8, alpha=0.6)
ax.set_title(f"History at the cutoff ({cutoff:%d %b})")
ax.set_ylabel("Hours worked per week")
ax.set_ylim(bottom=0)
ax.tick_params(axis="x", labelrotation=45)
handles, _ = ax.get_legend_handles_labels()
handles.append(Line2D([], [], color="#f2a600", lw=0.8, label="Missing week"))
ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=5, fontsize=8.5)
fig.tight_layout()
print(f"{len(raw)} weeks, blanked {int((bad & raw.notna()).sum())}, missing {int(raw.isna().sum())}:",
      ", ".join(f"{w:%d %b %y}" for w in raw.index[bad]))
""")

md("""
## 5. Candidates: models and ensembles

Every candidate gets the same cleaned history and works on **log** weekly hours, so growth is in % terms and forecasts stay positive. Forecasts are converted back to hours before averaging and scoring.

**Models**: statistical forecasting models, each fitted to the history:

| Model | What it does |
|---|---|
| Damped-trend ETS | Level + trend that fades out (exponential smoothing) |
| Holt linear trend | Level + trend that doesn't fade |
| Simple exponential smoothing (SES) | Level only: a flat forecast at a weighted average of recent weeks, with the weights fitted to the data |
| Log-linear regression | A straight line through the log of all history, by least squares |
| ARIMA(1,1,1) | Models each week's change from the previous change and the previous surprise |
| Theta | Standard benchmark that blends a long-run trend line with simple exponential smoothing |

**Ensembles**, each the average of its members' forecasts in hours:

| Ensemble | Members |
|---|---|
| SES + Holt + damped (S-H-D) | The three exponential smoothing models; a standard benchmark combination from forecasting competitions |
| Level + damped trend | SES and damped-trend ETS, half each |
| Mean of all models | All six models |
| Median of all models | Middle value of the six, so less pulled by one extreme model |

**Baselines**: simple rules, not models. They are scored alongside the candidates as a reference point, but can't be selected or included in an ensemble. A model is only worth using if it beats them.

| Baseline | What it does |
|---|---|
| Naive (last week) | Repeats the last known week |
| Mean of last 4 weeks | Repeats the average of the last four known weeks |

**Two tests**

1. **Training and validation (one fit), split 80/20.** The weekly actuals are split by number of weeks: the first **80%** are the training set and the last **20%** the validation set. Each candidate is fitted once on the training weeks and forecasts every validation week with no refitting. This shows how a model holds up over several weeks without new data.
2. **Walk-forward, two weeks ahead.** For every target week in the Buildots comparison window, cut the history at target − 2, clean it, refit and forecast two steps. There is no fixed split: each forecast trains on all weeks before its cutoff and is validated on one week. This matches how a weekly forecast would actually be issued, and is the test against Buildots, so it covers all weeks Buildots forecast.

**Error %** = (forecast − hours worked) / hours worked. Above zero means the forecast is too high. **MAPE** is the mean of its absolute value (lower is better); **bias** is the plain mean.

**Excluded weeks** aren't scored, for one of two reasons:

* **Split two-week label:** sometimes the tracker has no `Date` label for one week and about twice the normal hours under the next label, because two weeks were reported as one. Those hours are split evenly across both weeks (notebook 02, section 3), so neither week's actual is known exactly.
* **Anomaly:** the actual is outside 0.6-1.6× the median of the four weeks either side of it, the same rule as the cleaning in section 4.
""")

md("""
**Example of a split two-week label.** The table shows each split in the comparison window with two weeks either side. `Date label in tracker` is the tracker's `Date` value(s) whose rows fall in that week (blank = no rows). `Hours under label` is the IM + MM + AP + LA total as the tracker reports it; `Hours after split` is what the analysis uses.
""")

code("""
raw_y = (A.weekly(rows[rows["source"] == "Positioner"], HIST_START, rows["week_start"].max())
         .assign(key=lambda d: d["source"] + " | " + d["stream"])
         .pivot(index="week_start", columns="key", values="hours")[COMPONENTS].sum(axis=1, min_count=1))
labels = (rows[(rows["source"] == "Positioner") & rows["stream"].isin([c.split(" | ")[1] for c in COMPONENTS])]
          .groupby("week_start")["label_date"].agg(lambda d: ", ".join(sorted({x.strftime("%d %b %Y") for x in d}))))
split_weeks = [w for w in WEEKS if split.get(w, False)]
show = pd.date_range(split_weeks[0] - pd.Timedelta(weeks=2), split_weeks[-1] + pd.Timedelta(weeks=2), freq="7D") if split_weeks else []
pd.DataFrame({
    "week starting": [w.strftime("%d %b %Y") for w in show],
    "Date label in tracker": [labels.get(w, "") for w in show],
    "Hours under label": raw_y.reindex(show).round(0).values,
    "Hours after split": y.reindex(show).round(0).values,
    "split": ["yes" if split.get(w, False) else "" for w in show],
}).set_index("week starting").fillna("—")
""")

code("""
from statsmodels.tsa.arima.model import ARIMA
from statsmodels.tsa.forecasting.theta import ThetaModel

def single_forecasts(hist, steps):
    # Forecast `steps` weeks past the end of a cleaned weekly history with each single model (in hours).
    lg = pd.Series(np.log(hist.to_numpy(float)), index=pd.date_range(hist.index[0], periods=len(hist), freq="7D"))
    v = lg.to_numpy()
    out = {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        out["Damped-trend ETS"] = ExponentialSmoothing(v, trend="add", damped_trend=True, initialization_method="estimated").fit().forecast(steps)
        out["Holt linear trend"] = ExponentialSmoothing(v, trend="add", initialization_method="estimated").fit().forecast(steps)
        out["Simple exponential smoothing"] = ExponentialSmoothing(v, initialization_method="estimated").fit().forecast(steps)
        out["Naive (last week)"] = np.repeat(v[-1], steps)
        out["Mean of last 4 weeks"] = np.repeat(np.log(np.exp(v[-4:]).mean()), steps)
        b, a = np.polyfit(np.arange(len(v)), v, 1)
        out["Log-linear regression"] = a + b * np.arange(len(v), len(v) + steps)
        out["ARIMA(1,1,1)"] = ARIMA(lg, order=(1, 1, 1)).fit().forecast(steps).to_numpy()
        out["Theta"] = ThetaModel(lg, period=1, deseasonalize=False).fit().forecast(steps).to_numpy()
    return {k: np.exp(np.asarray(f, float)) for k, f in out.items()}


MODELS = ["Damped-trend ETS", "Holt linear trend", "Simple exponential smoothing", "Log-linear regression",
          "ARIMA(1,1,1)", "Theta"]
BASELINES = ["Naive (last week)", "Mean of last 4 weeks"]  # reference only: never selected or ensembled
ENSEMBLES = {
    "Ensemble: SES + Holt + damped (S-H-D)": ["Simple exponential smoothing", "Holt linear trend", "Damped-trend ETS"],
    "Ensemble: level + damped trend": ["Simple exponential smoothing", "Damped-trend ETS"],
    "Ensemble: mean of all models": MODELS,
    "Ensemble: median of all models": MODELS,
}
CANDIDATES = MODELS + list(ENSEMBLES)
METHODS = CANDIDATES + BASELINES

def all_forecasts(hist, steps):
    f = single_forecasts(hist, steps)
    for name, members in ENSEMBLES.items():
        agg = np.median if "median" in name else np.mean
        f[name] = agg([f[m] for m in members], axis=0)
    return f

def members_of(name):
    return ENSEMBLES.get(name, [name])

def short(name):
    return name.replace("Ensemble: ", "Ens.: ") + (" (baseline)" if name in BASELINES else "")


# Training and validation split.
# 80/20 split by number of weeks: the first 80% of the actual history trains, the last 20% validates.
TRAIN_SHARE = 0.8
all_weeks = pd.date_range(y.first_valid_index(), y.last_valid_index(), freq="7D")
train_end = all_weeks[int(round(TRAIN_SHARE * len(all_weeks))) - 1]
tr_raw = y.loc[:train_end].dropna()
tr_removed = A.flag_anomalies(tr_raw).reindex(tr_raw.index).fillna(False).astype(bool)  # the weeks clean_history blanks
tr_hist = cleaned_at(y, train_end)
val_idx = pd.date_range(train_end + pd.Timedelta(weeks=1), y.last_valid_index(), freq="7D")
val_act = y.reindex(val_idx)
val_ex = (split.reindex(val_idx).fillna(False).astype(bool) | A.flag_anomalies(y).reindex(val_idx).fillna(False))
val_ex.loc[pex.index.intersection(val_idx)] = pex.reindex(val_idx).dropna().astype(bool)

def val_error(fc):
    return (100 * (fc - val_act) / val_act).where(~val_ex)

def holdout_summary(fc):
    e = val_error(fc).dropna()
    return {"training weeks": len(tr_raw), "validation weeks scored": len(e),
            "MAPE % (validation)": e.abs().mean(), "bias % (validation)": e.mean(),
            "weeks forecast too high": int((e > 0).sum())}

def score(fcs):
    # Walk-forward scores on the weeks where every forecast in `fcs` exists and the actual isn't excluded.
    m = ~pex & pa.notna()
    for v in fcs.values():
        m &= v.notna()
    a = pa[m]
    rows_ = []
    for k, v in fcs.items():
        e = (v[m] - a) / a
        rows_.append({"forecast": k, "weeks": int(m.sum()), "MAPE %": 100 * e.abs().mean(), "bias %": 100 * e.mean(),
                      "weeks too low": int((v[m] < a).sum()), "mean variance (h)": (a - v[m]).mean(),
                      "mean absolute variance (h)": (a - v[m]).abs().mean()})
    return pd.DataFrame(rows_).set_index("forecast")

# Test 1: one fit on the training weeks, forecast the whole validation period.
hold = {k: pd.Series(v, index=val_idx) for k, v in all_forecasts(tr_hist, len(val_idx)).items()}
hold_tab = pd.DataFrame({k: holdout_summary(hold[k]) for k in METHODS}).T

# Test 2: walk-forward. Refit for every target week; keep the 4-step path, score step 2.
wf_paths = {}
for target in WEEKS:
    h_ = cleaned_at(y, target - pd.Timedelta(weeks=LAG_WEEKS))
    if len(h_) >= MIN_HISTORY:
        wf_paths[target] = (h_.index[-1], all_forecasts(h_, 4))
wf = pd.DataFrame({t: {k: v[LAG_WEEKS - 1] for k, v in f.items()} for t, (_, f) in wf_paths.items()}).T.reindex(WEEKS)
wf_tab = score({**{k: wf[k] for k in METHODS}, "Buildots scheduled": bld})
print(f"One-fit split: training {len(all_weeks[all_weeks <= train_end])} weeks ({all_weeks[0]:%d %b %Y} to {train_end:%d %b %Y}), "
      f"validation {len(val_idx)} weeks ({val_idx[0]:%d %b %Y} to {val_idx[-1]:%d %b %Y}), "
      f"{100 * len(val_idx) / len(all_weeks):.0f}% of {len(all_weeks)} weeks; {int(hold_tab['validation weeks scored'].iloc[0])} validation weeks scored. "
      f"Walk-forward: {int(wf_tab['weeks'].iloc[0])} scored weeks.")
""")

md("""
**Selection rule.** A model is only useful if it is accurate for the weekly two-week-ahead forecast *and* doesn't drift badly when the pattern changes. So each candidate (model or ensemble) is ranked on the **mean of its two MAPEs** (walk-forward and one-fit), and the lowest is selected. The table is sorted by that score. Baselines are shown for comparison but can't be selected; Buildots is shown for reference (walk-forward only).

*Caveats:*

* The same weeks are used to select the model and to report its accuracy, so the selected model's scores are slightly optimistic. There is too little data for a separate test period.
* **The selection depends on the split.** With the 80/20 split the validation set is only 14 weeks (about 12 scored), from September to early December 2026, when hours were flat and then fell. That favours flat models. With an earlier version of this notebook, which trained only up to 26 Apr 2026 and validated on 31 weeks of mostly growth, the S-H-D ensemble was selected instead.
* The differences between the top candidates are small, and every candidate beats Buildots by a wide margin, so the conclusion doesn't depend on the choice.
""")

code("""
summary = pd.DataFrame({
    "walk-forward MAPE %": wf_tab["MAPE %"],
    "walk-forward bias %": wf_tab["bias %"],
    "one-fit MAPE %": hold_tab["MAPE % (validation)"].astype(float),
    "one-fit bias %": hold_tab["bias % (validation)"].astype(float),
})
summary["selection score"] = summary[["walk-forward MAPE %", "one-fit MAPE %"]].mean(axis=1)
summary.insert(0, "role", ["candidate" if k in CANDIDATES else "baseline" if k in BASELINES else "reference" for k in summary.index])
summary = summary.sort_values("selection score", na_position="last")
BEST = summary.index[summary["role"] == "candidate"][0]
OURS = f"Our forecast ({short(BEST)})"
print(f"Selected: {BEST}")

order = [m for m in summary.index if m in METHODS]
fig, ax = plt.subplots(figsize=(11, 0.42 * len(order) + 1.4))
yy = np.arange(len(order))[::-1]
ax.barh(yy + 0.18, summary.loc[order, "walk-forward MAPE %"], height=0.34, color=OURS_COLOR, label="Walk-forward, 2 weeks ahead")
ax.barh(yy - 0.18, summary.loc[order, "one-fit MAPE %"], height=0.34, color=SERIES[3], label=f"One fit, 80/20 split ({len(val_idx)} validation weeks)")
ax.axvline(summary.loc["Buildots scheduled", "walk-forward MAPE %"], color=REFERENCE, ls="--", lw=1.2, label="Buildots, walk-forward")
ax.set_yticks(yy, [short(m) for m in order])
for lbl in ax.get_yticklabels():
    if lbl.get_text() == short(BEST):
        lbl.set_fontweight("semibold")
ax.grid(axis="y", visible=False)
ax.set_xlabel("MAPE % (lower is better)")
ax.set_title("Candidates, ordered by selection score (mean of the two MAPEs)")
ax.legend(fontsize=8.5, loc="lower right")
fig.tight_layout()
plt.show()
summary.round(1)
""")

md("""
**One fit, model by model.** Each panel shows all training weeks (80%, blue) and the validation weeks (20%, grey band), with that candidate's single-fit forecast. The panel title gives its one-fit MAPE. Panels follow the selection order.
""")

code("""
ncol = 3
nrow = int(np.ceil(len(order) / ncol))
fig, axes = plt.subplots(nrow, ncol, figsize=(15, 2.9 * nrow), sharex=True, sharey=True)
ctx = tr_raw  # the full training set, so the panels show the 80/20 proportion
for ax, name in zip(axes.flat, order):
    ax.axvspan(val_idx[0] - pd.Timedelta(days=3.5), val_idx[-1] + pd.Timedelta(days=3.5), color="#f2f2f2", lw=0)
    ax.plot(ctx.index, ctx, color=COLOR, lw=1, marker="o", ms=2)
    ax.plot(val_idx, val_act.where(~val_ex), color=COLOR, lw=1, marker="o", ms=2.5)
    ax.plot(val_idx, hold[name], color=OURS_COLOR, lw=2)
    ax.axvline(train_end + pd.Timedelta(days=3.5), color="#191919", lw=0.8)
    ax.set_title(f"{short(name)}  ·  MAPE {summary.loc[name, 'one-fit MAPE %']:.1f}%", fontsize=9.5,
                 fontweight="bold" if name == BEST else "normal")
    ax.tick_params(axis="x", labelrotation=45, labelsize=8)
for ax in list(axes.flat)[len(order):]:
    ax.set_visible(False)
axes.flat[0].set_ylim(bottom=0)
for r in range(nrow):
    axes[r, 0].set_ylabel("Hours / week")
fig.legend(handles=[Line2D([], [], color=COLOR, marker="o", ms=3, lw=1, label="Hours worked"),
                    Patch(color="#f2f2f2", label="Validation weeks (last 20%)"),
                    Line2D([], [], color=OURS_COLOR, lw=2, label="Forecast from one fit on the training weeks")],
           loc="upper center", ncol=3, fontsize=9, frameon=False, bbox_to_anchor=(0.5, 1.02))
fig.tight_layout()
""")

md("""
**One-fit error % by week and candidate.** Each row is a candidate and each column a validation week. Red means the forecast was too high, blue too low; the darker the colour, the bigger the miss (capped at ±60%). Blank columns are excluded weeks.
""")

code("""
from matplotlib.colors import TwoSlopeNorm
err_mat = pd.DataFrame({k: val_error(hold[k]) for k in order}).T
fig, ax = plt.subplots(figsize=(15, 0.42 * len(order) + 1.6))
im = ax.imshow(err_mat.to_numpy(float), aspect="auto", cmap="RdBu_r", norm=TwoSlopeNorm(vcenter=0, vmin=-60, vmax=60))
ax.set_yticks(range(len(order)), [short(n) for n in order], fontsize=9)
ax.set_xticks(range(len(val_idx)), [w.strftime("%d %b") for w in val_idx], rotation=60, fontsize=8)
ax.grid(False)
cb = fig.colorbar(im, ax=ax, pad=0.01)
cb.set_label("Error %: (forecast − worked) / worked")
fig.tight_layout()
""")

md("""
**What the candidates show**

* **Two weeks ahead, the candidates are close.** Most are within a point or two of each other, which is within noise over about 25 weeks. Flat models (SES, ARIMA, naive) do worst, because hours were growing over most of the period.
* **When growth stops, trend models drift.** In the 80/20 validation weeks (September to early December 2026) hours were flat and then fell. Flat models (mean of last 4 weeks, SES, ARIMA) score best there, about 11%. Holt and log-linear regression keep rising and overshoot (about 22%). Ensembles sit in between.
* **No candidate catches the dips** (3 May, 31 May, 4 Oct, November): every row of the heatmap is red in those weeks. That's a limit of the data, not of the model choice ([`OPEN_QUESTIONS.md`](../OPEN_QUESTIONS.md), question 5).
""")

md("""
## 6. How the selected model works

The selected model is printed below, with what it does and which models it averages (if it is an ensemble). The candidates fall into three families, all working on log weekly hours:

* **Flat forecasts** predict the same value for every week ahead: *naive* (the last week), *mean of last 4 weeks*, *SES* (a weighted average of recent weeks that gives more weight to the latest) and, in practice here, *ARIMA(1,1,1)*. They react to the latest level but assume no growth.
* **Trend forecasts** carry a growth rate forward: *Holt* keeps it constant, *damped-trend ETS* lets it fade, *log-linear regression* fits one straight line through all history, and *Theta* blends a trend line with SES. They follow growth but overshoot when it stops.
* **Ensembles** average flat and trend forecasts, so neither assumption dominates.

The exponential smoothing members, with *x* = log hours, level ℓ and trend *b*:

| Member | Update each week | Forecast *h* weeks past the last week *T* |
|---|---|---|
| **SES** (level only) | ℓ<sub>t</sub> = α·x<sub>t</sub> + (1 − α)·ℓ<sub>t−1</sub> | ℓ<sub>T</sub>: flat |
| **Holt** (linear trend) | ℓ<sub>t</sub> = α·x<sub>t</sub> + (1 − α)·(ℓ<sub>t−1</sub> + b<sub>t−1</sub>); b<sub>t</sub> = β·(ℓ<sub>t</sub> − ℓ<sub>t−1</sub>) + (1 − β)·b<sub>t−1</sub> | ℓ<sub>T</sub> + h·b<sub>T</sub>: keeps rising |
| **Damped trend** | as Holt, but the trend is multiplied by φ (< 1) each week | ℓ<sub>T</sub> + (φ + … + φ<sup>h</sup>)·b<sub>T</sub>: rise fades |

α, β, φ and the starting values are fitted by minimising the one-step-ahead squared error over the cleaned history. No candidate has a seasonal term: with about 16 months of history, yearly seasonality can't be estimated.

Every forecast in sections 7 and 8 is made this way, from its own cutoff: clean the history up to that cutoff, fit, and forecast ahead. The forecast paths in section 8 show the first four weeks from each cutoff.
""")

code("""
DESCRIBE = {
    "Damped-trend ETS": "level + a trend that fades out",
    "Holt linear trend": "level + a constant trend",
    "Simple exponential smoothing": "a flat forecast at a weighted average of recent weeks, most weight on the latest",
    "Naive (last week)": "a flat forecast at the last known week",
    "Mean of last 4 weeks": "a flat forecast at the average of the last four known (cleaned) weeks",
    "Log-linear regression": "one straight line through the log of all history",
    "ARIMA(1,1,1)": "each week's change modelled from the previous change and the previous surprise",
    "Theta": "a long-run trend line blended with simple exponential smoothing",
    "Ensemble: SES + Holt + damped (S-H-D)": "the average of SES, Holt and damped-trend ETS",
    "Ensemble: level + damped trend": "the average of SES and damped-trend ETS",
    "Ensemble: mean of all models": "the average of all six models",
    "Ensemble: median of all models": "the middle value of all six models",
}
print(f"Selected: {BEST}: {DESCRIBE[BEST]}.")
if BEST in ENSEMBLES:
    print("Members:", ", ".join(ENSEMBLES[BEST]))
""")

md("""
## 7. Results: training and validation

The selected model on the 80/20 split, shown two ways:

* **Rolling forecast, two weeks ahead (solid line, error bars).** This is how the forecast would be used: reissued every week with the latest actuals. Each validation week is forecast from a fit on all actuals up to that week − 2, the same timing as Buildots' forecast. So the forecast follows the actuals with a two-week delay, but it never sees the week it forecasts.
* **One fit (dashed line).** Fitted once on the training weeks and extended through all validation weeks with no new data (test 1 in section 5). A single fit can only carry forward a level (and a trend, if the model has one), so it is a smooth line. No candidate has a seasonal term or outside inputs that could add ups and downs.

* **Training:** the first 80% of the weekly actuals. Weeks removed by the cleaning are open circles.
* **Validation:** the last 20%, up to the last actual week. Excluded weeks are open circles and aren't scored.
* **Error %** in the lower panel, for the rolling forecast: above zero, the forecast is too high.

The table compares both with damped-trend ETS on its own, the model used in earlier versions of this notebook.
""")

code("""
def plot_train_val(fc, label, title=None, rolling=None, rolling_label=None):
    # Training actuals, validation actuals and the forecast(s) (top); error % per validation week (bottom).
    # With `rolling`, the rolling forecast is the main line and the error bars; `fc` is drawn dashed.
    err = val_error(rolling if rolling is not None else fc)
    fig, axes = plt.subplots(2, 1, figsize=(14, 7), sharex=True, gridspec_kw={"height_ratios": [2.2, 1]})
    ax = axes[0]
    ax.axvspan(val_idx[0] - pd.Timedelta(days=3.5), val_idx[-1] + pd.Timedelta(days=3.5), color="#f2f2f2", lw=0)
    both = pd.concat([tr_raw, val_act])
    both_ex = pd.concat([tr_removed, val_ex])
    ax.plot(both.index, both.where(~both_ex), color=COLOR, marker="o", ms=3.5, lw=1.4, label="Hours worked")
    ax.plot(both.index[both_ex], both[both_ex], ls="none", marker="o", ms=7, mfc="white", mec=COLOR, mew=1.4,
            label="Removed or excluded week")
    if rolling is not None:
        ax.plot(val_idx, fc, color=OURS_COLOR, lw=1.3, ls="--", alpha=0.8, label=label)
        ax.plot(val_idx, rolling, color=OURS_COLOR, lw=2, marker="D", ms=4, label=rolling_label)
    else:
        ax.plot(val_idx, fc, color=OURS_COLOR, lw=2, label=label)
    ax.axvline(train_end + pd.Timedelta(days=3.5), color="#191919", lw=1.2)
    ax.set_ylim(0, max(np.nanmax(fc.to_numpy()), np.nanmax(y.to_numpy())) * 1.08)
    ax.text(train_end, ax.get_ylim()[1] * 0.97, "training  ", ha="right", va="top", fontsize=9.5)
    ax.text(val_idx[0], ax.get_ylim()[1] * 0.97, "  validation", ha="left", va="top", fontsize=9.5)
    ax.set_ylabel("Hours worked per week")
    if title:
        ax.set_title(title)
    ax.legend(loc="lower left", fontsize=8.5)
    ax = axes[1]
    ax.axvspan(val_idx[0] - pd.Timedelta(days=3.5), val_idx[-1] + pd.Timedelta(days=3.5), color="#f2f2f2", lw=0)
    ax.bar(err.index, err, width=5, color=OURS_COLOR)
    ax.axhline(0, color=TEXT_SECONDARY, lw=0.8)
    ax.axvline(train_end + pd.Timedelta(days=3.5), color="#191919", lw=1.2)
    ax.set_ylabel("Error %")
    ax.tick_params(axis="x", labelrotation=45)
    fig.tight_layout()
    plt.show()

def rolling_val(name):
    # Two-weeks-ahead forecast for each validation week, from a fit on all actuals up to that week - 2.
    return pd.Series({w: all_forecasts(cleaned_at(y, w - pd.Timedelta(weeks=LAG_WEEKS)), LAG_WEEKS)[name][-1]
                      for w in val_idx})

roll_best, roll_damped = rolling_val(BEST), rolling_val("Damped-trend ETS")
plot_train_val(hold[BEST], label="One fit on training weeks (no new data)", title=OURS,
               rolling=roll_best, rolling_label=f"{OURS}, rolling 2 weeks ahead")
tab7 = pd.DataFrame({f"{OURS}, rolling": holdout_summary(roll_best),
                     f"{OURS}, one fit": holdout_summary(hold[BEST]),
                     "Damped-trend ETS, rolling": holdout_summary(roll_damped),
                     "Damped-trend ETS, one fit": holdout_summary(hold["Damped-trend ETS"])})
tab7.round(1)
""")

md("""
## 8. Results: walk-forward accuracy against Buildots

This is the test of goal 2: on the same target weeks, is our forecast closer to the hours worked than Buildots'? For every target week the selected model is refitted on the history up to target − 2 and forecasts two steps ahead (test 2 in section 5). The model is never shown the week it is scored on.

**Forecast paths.** Each thin line starts at a cutoff and shows that fit's forecast for the next four weeks. The point two steps out is the one scored.
""")

code("""
fig, ax = plt.subplots(figsize=(14, 4.8))
a = y.loc[WEEKS[0] - pd.Timedelta(weeks=6):]
bad = pd.Series(False, index=a.index)
bad.loc[pex.index] = pex
ax.plot(a.index, a.where(~bad), color=COLOR, marker="o", ms=3.5, lw=1.4, label="Actual hours worked")
ax.plot(a.index[bad], a[bad], ls="none", marker="o", ms=8, mfc="white", mec=COLOR, mew=1.5, label="Excluded week")
for target, (origin, f) in wf_paths.items():
    wks = pd.date_range(origin + pd.Timedelta(weeks=1), periods=4, freq="7D")
    y0 = y.get(origin) if pd.notna(y.get(origin)) else f[BEST][0]
    ax.plot([origin] + list(wks), [y0] + list(f[BEST]), color=OURS_COLOR, lw=0.8, alpha=0.45)
    ax.plot(wks[LAG_WEEKS - 1], f[BEST][LAG_WEEKS - 1], ls="none", marker="D", ms=3.5, color=OURS_COLOR)
ax.set_ylabel("Hours worked per week")
ax.set_ylim(bottom=0)
ax.tick_params(axis="x", labelrotation=45)
handles, _ = ax.get_legend_handles_labels()
handles += [Line2D([], [], color=OURS_COLOR, lw=0.8, label="Forecast path from each cutoff (4 weeks)"),
            Line2D([], [], color=OURS_COLOR, ls="none", marker="D", ms=4, label="Scored point (2 weeks ahead)")]
ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=4, fontsize=8.5)
fig.tight_layout()
""")

md("""
**Accuracy.** Three forecasts for each target week, all compared with actual hours worked:

* **Ours**: the selected model, walk-forward.
* **Buildots**: scheduled hours as delivered.
* **Naive**: the actual from two weeks earlier, the last week known at issue time. It doesn't exist when that week was excluded, so this table scores slightly fewer weeks than section 5.

**Variance** uses the same sign as Part 1: hours worked − forecast.
""")

code("""
clean_y = y.where(~(split.reindex(y.index).fillna(False).astype(bool) | A.flag_anomalies(y)))
ours = wf[BEST]
naive = clean_y.shift(LAG_WEEKS).reindex(WEEKS)
FC = {OURS: ours, "Buildots scheduled": bld, "Naive (T-2)": naive}
sc = score(FC)
sc.round(1)
""")

code("""
fig, axes = plt.subplots(2, 1, figsize=(14, 7), sharex=True, gridspec_kw={"height_ratios": [2, 1.2]})
styles = {OURS: dict(color=OURS_COLOR, lw=1.8), "Buildots scheduled": dict(color=REFERENCE, ls="--", lw=1.6),
          "Naive (T-2)": dict(color=NAIVE_COLOR, lw=1.1)}
ax = axes[0]
for k, v in FC.items():
    ax.plot(v.index, v, label=k, **styles[k])
ax.plot(pa.index, pa.where(~pex), color=COLOR, marker="o", ms=3.5, lw=1.4, label="Actual hours worked")
ax.plot(pa.index[pex], pa[pex], ls="none", marker="o", ms=8, mfc="white", mec=COLOR, mew=1.5, label="Excluded week")
ax.set_ylabel("Hours per week")
ax.set_ylim(bottom=0)
ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.16), ncol=5, fontsize=8.5)
ax = axes[1]
for k, v in FC.items():
    e = 100 * ((v - pa) / pa).where(~pex)
    ax.plot(e.index, e, marker="o", ms=3, **styles[k])
ax.axhline(0, color=TEXT_SECONDARY, lw=0.8)
ax.set_ylabel("Error, % of actual")
ax.tick_params(axis="x", labelrotation=45)
fig.tight_layout()
""")

md("""
**How uncertain is our forecast?** An ensemble has no built-in prediction interval, so the interval is built from the model's own walk-forward errors. For each week, the 10th and 90th percentiles of the log errors in **all other** scored weeks are applied to that week's forecast, giving an **80% interval**. Leaving the week itself out keeps the coverage check honest: if the intervals are right, about 80% of clean actuals land inside them.
""")

code("""
log_err = np.log(pa / ours).where(~pex).dropna()

def loo_interval(fc, errs, q=(0.1, 0.9)):
    lo, hi = {}, {}
    for w, v in fc.dropna().items():
        e = errs.drop(w, errors="ignore")
        lo[w], hi[w] = v * np.exp(np.quantile(e, q[0])), v * np.exp(np.quantile(e, q[1]))
    return pd.Series(lo), pd.Series(hi)

lo80, hi80 = loo_interval(ours, log_err)
fig, ax = plt.subplots(figsize=(14, 4.6))
ax.fill_between(lo80.index, lo80, hi80, color=OURS_COLOR, alpha=0.15, lw=0, label="80% interval (ours)")
ax.plot(ours.index, ours, color=OURS_COLOR, lw=1.6, label=OURS)
ax.plot(pa.index, pa.where(~pex), color=COLOR, marker="o", ms=3.5, lw=1.4, label="Actual hours worked")
ax.plot(pa.index[pex], pa[pex], ls="none", marker="o", ms=8, mfc="white", mec=COLOR, mew=1.5, label="Excluded week")
ax.plot(bld.index, bld, color=REFERENCE, ls="--", lw=1.4, label="Buildots scheduled")
ax.set_ylabel("Hours per week")
ax.set_ylim(bottom=0)
ax.tick_params(axis="x", labelrotation=45)
ax.legend(fontsize=8.5, loc="lower right")
fig.tight_layout()
ok = log_err.index
inside = ((pa[ok] >= lo80[ok]) & (pa[ok] <= hi80[ok]))
pd.Series({"scored weeks": len(ok), "inside 80% interval": f"{100 * inside.mean():.0f}%",
           "median interval width, % of forecast": round((100 * (hi80 - lo80) / ours).median(), 1)},
          name="value").to_frame()
""")

md("""
**Lead time.** The comparison with Buildots forecasts two weeks ahead. If CloudFactory forecast for itself, how much does accuracy change with lead time? The selected model is rerun with the cutoff 1 to 6 weeks before the target, and scored on the same weeks for every lead.
""")

code("""
LEADS = range(1, 7)
lead_fc = {}
for L in LEADS:
    vals = {}
    for target in WEEKS:
        h_ = cleaned_at(y, target - pd.Timedelta(weeks=L))
        if len(h_) >= MIN_HISTORY:
            vals[target] = all_forecasts(h_, L)[BEST][-1]
    lead_fc[L] = pd.Series(vals).reindex(WEEKS)
lead_naive = {L: clean_y.shift(L).reindex(WEEKS) for L in LEADS}
common = ~pex & pa.notna()
for L in LEADS:
    common &= lead_fc[L].notna() & lead_naive[L].notna()
a = pa[common]
lead = pd.DataFrame([{"lead (weeks)": L,
                      "ours": 100 * ((lead_fc[L][common] - a).abs() / a).mean(),
                      "naive": 100 * ((lead_naive[L][common] - a).abs() / a).mean()} for L in LEADS]).set_index("lead (weeks)")

fig, ax = plt.subplots(figsize=(8, 3.8))
ax.plot(lead.index, lead["ours"], color=OURS_COLOR, marker="o", lw=1.8, label=OURS)
ax.plot(lead.index, lead["naive"], color=NAIVE_COLOR, marker="o", lw=1.2, label="Naive (actual L weeks earlier)")
ax.axvline(LAG_WEEKS, color=TEXT_SECONDARY, ls=":", lw=1)
ax.set_title(f"Error by lead time ({int(common.sum())} weeks)")
ax.set_xlabel("Weeks between last actual used and target week")
ax.set_ylabel("Mean absolute % error")
ax.set_ylim(bottom=0)
ax.legend(fontsize=8.5)
fig.tight_layout()
lead.round(1)
""")

md("""
**Consistency checks.** The same forecast for a given week is computed in several places: the rolling forecast in section 7, the walk-forward in section 8 and the lead-time test above (lead time 2). Each comes from a fit on the cleaned history up to target − 2, so they must agree exactly. Each check compares the numbers on the weeks the two share.
""")

code("""
def max_gap(a, b):
    common_w = a.dropna().index.intersection(b.dropna().index)
    return len(common_w), float((a[common_w] - b[common_w]).abs().max()) if len(common_w) else np.nan

checks = {
    "Section 7 rolling vs section 8 walk-forward": max_gap(roll_best, wf[BEST]),
    f"Lead time {LAG_WEEKS} vs section 8 walk-forward": max_gap(lead_fc[LAG_WEEKS], wf[BEST]),
}
chk = pd.DataFrame(checks, index=["weeks compared", "largest difference"]).T
chk["consistent"] = np.where(chk["largest difference"] < 1e-6, "yes", "NO")
assert (chk["consistent"] == "yes").all(), chk
chk
""")

md("""
## 9. Could Buildots' forecast improve ours?

Buildots' scheduled hours are on a different level from hours worked, so as a forecast they lose (sections 2 and 8). But they could still carry a useful **signal**: if Buildots expects a week to be busier than the previous one, is the actual week also busier than our model expects?

Test: correlate our forecast error, log(actual / ours), with the change in Buildots' forecast that is known at issue time, log(Buildots for *T* / Buildots for *T* − 2). A clear positive correlation would mean Buildots' changes predict what our model misses, and are worth adding as an input. There are only about 20 weeks, so only a strong correlation means much.
""")

code("""
err = np.log(pa / ours).where(~pex)
d_b = np.log(bld / bld.shift(2))
d_b1 = np.log(bld / bld.shift(1))
m = err.notna() & d_b.notna()
fig, ax = plt.subplots(figsize=(7.5, 4.6))
ax.scatter(100 * d_b[m], 100 * err[m], s=28, color=COLOR, edgecolor="white", lw=0.8, zorder=3)
k, c0 = np.polyfit(d_b[m], err[m], 1)
xs = np.linspace(d_b[m].min(), d_b[m].max(), 10)
ax.plot(100 * xs, 100 * (c0 + k * xs), color=TEXT_SECONDARY, lw=1)
ax.axhline(0, color=TEXT_SECONDARY, lw=0.8)
ax.axvline(0, color=TEXT_SECONDARY, lw=0.8)
ax.set_xlabel("Change in Buildots forecast vs 2 weeks earlier, %")
ax.set_ylabel("Our error: actual vs ours, %")
fig.tight_layout()
m1 = err.notna() & d_b1.notna()
pd.Series({"weeks": int(m.sum()), "r (2-week change)": err[m].corr(d_b[m]), "r (1-week change)": err[m1].corr(d_b1[m1]),
           "r (actual's own 2-week change)": err[m].corr(np.log(pa / pa.shift(2))[m])}, name="value").round(2).to_frame()
""")

md("""
The last row is a sanity check, not a usable signal: the actual's own change over the same two weeks isn't known at issue time. It shows how strongly the errors are tied to movements the model can't foresee.
""")

md("""
## 10. Our forecast for the coming weeks

The selected model, fitted on all actuals up to the latest week in the tracker, forecasts the next four weeks. The chart is laid out like section 7:

* **Past weeks:** the forecast that would have been issued for each of the last 26 weeks, two weeks ahead (the rolling forecast of section 7). It moves with the actuals because each point comes from a new fit that has seen one more week of data. The lower panel shows its error %.
* **Coming weeks:** the forecast from the latest fit. No future actuals exist yet, so the model can only carry forward what it knows. For a model without a trend that is the same value every week; for a trend model, a smooth line. A model only forecasts ups and downs it has a reason for.
* **Holiday adjustment:** the one reason in our data so far is last year's calendar. If the same week a year earlier (52 weeks back) was blanked as a **low** anomaly, the forecast is multiplied by that week's ratio to the median of its neighbours (the same eight-week median as the cleaning in section 4). Today this applies only to the week starting 27 Dec 2026, matched to the week starting 28 Dec 2025. It rests on a single year, so treat it as a rough guide. A holiday calendar (question 5) would replace it.

The 80% interval for step *k* uses the 10th and 90th percentiles of the walk-forward log errors at lead time *k* (section 8), so it widens with the horizon. Where the holiday adjustment applies, the interval is scaled with it.
""")

code("""
last = y.last_valid_index()
h = cleaned_at(y, last)
f_now = all_forecasts(h, 4)[BEST]
q = {L: np.log(pa / lead_fc[L]).where(~pex).dropna().quantile([0.1, 0.9]).to_numpy() for L in range(1, 5)}
fut = pd.date_range(last + pd.Timedelta(weeks=1), periods=4, freq="7D")

# Holiday factor: same week last year, if it was a low anomaly, as a ratio to its neighbour median.
nb_med = anomaly_band(y)
low_last_year = A.flag_anomalies(y) & (y < nb_med)
factor = pd.Series(1.0, index=fut)
for w in fut:
    w0 = w - pd.Timedelta(weeks=52)
    if bool(low_last_year.get(w0, False)):
        factor[w] = float(y[w0] / nb_med[w0])

ahead = pd.DataFrame({"model forecast (h)": f_now, "holiday factor": factor.to_numpy()}, index=fut)
ahead["forecast (h)"] = ahead["model forecast (h)"] * ahead["holiday factor"]
ahead["80% low (h)"] = [ahead["forecast (h)"].iloc[k - 1] * np.exp(q[k][0]) for k in range(1, 5)]
ahead["80% high (h)"] = [ahead["forecast (h)"].iloc[k - 1] * np.exp(q[k][1]) for k in range(1, 5)]

# Past 26 weeks: the two-weeks-ahead forecast that would have been issued for each week.
past_idx = pd.date_range(last - pd.Timedelta(weeks=25), last, freq="7D")
past_fc = pd.Series({w: all_forecasts(cleaned_at(y, w - pd.Timedelta(weeks=LAG_WEEKS)), LAG_WEEKS)[BEST][-1] for w in past_idx})
past_act = y.reindex(past_idx)
past_ex = (split | A.flag_anomalies(y)).reindex(past_idx).fillna(False).astype(bool)
past_err = (100 * (past_fc - past_act) / past_act).where(~past_ex)

fig, axes = plt.subplots(2, 1, figsize=(14, 7), sharex=True, gridspec_kw={"height_ratios": [2.2, 1]})
ax = axes[0]
ax.axvspan(fut[0] - pd.Timedelta(days=3.5), fut[-1] + pd.Timedelta(days=3.5), color="#f2f2f2", lw=0)
ax.plot(past_idx, past_act.where(~past_ex), color=COLOR, marker="o", ms=3.5, lw=1.4, label="Hours worked")
ax.plot(past_idx[past_ex], past_act[past_ex], ls="none", marker="o", ms=7, mfc="white", mec=COLOR, mew=1.4, label="Excluded week")
ax.plot(past_idx, bld.reindex(past_idx), color=REFERENCE, ls="--", lw=1.2, label="Buildots scheduled (past weeks)")
ax.plot(past_idx, past_fc, color=OURS_COLOR, lw=2, marker="D", ms=4, label=f"{OURS}: issued 2 weeks ahead (past weeks)")
ax.fill_between(fut, ahead["80% low (h)"], ahead["80% high (h)"], color=OURS_COLOR, alpha=0.15, lw=0, label="80% interval (coming weeks)")
ax.plot(fut, ahead["model forecast (h)"], color=OURS_COLOR, lw=1.3, ls="--", alpha=0.8, label="Model forecast, before holiday adjustment")
ax.plot(fut, ahead["forecast (h)"], color=OURS_COLOR, lw=2, marker="D", ms=6, mfc="white", mew=1.6, label=f"{OURS}: coming weeks")
for w, f_ in factor.items():
    if f_ != 1.0:
        ax.annotate(f"holiday week:\\n×{f_:.2f} (as {w - pd.Timedelta(weeks=52):%d %b %Y})", (w, ahead.loc[w, "forecast (h)"]),
                    xytext=(-12, -38), textcoords="offset points", ha="right", fontsize=8.5, color=TEXT_SECONDARY)
ax.axvline(last + pd.Timedelta(days=3.5), color="#191919", lw=1.2)
ax.set_ylim(0, max(np.nanmax(past_act.to_numpy()), ahead["80% high (h)"].max()) * 1.08)
ax.text(last, ax.get_ylim()[1] * 0.97, "past  ", ha="right", va="top", fontsize=9.5)
ax.text(fut[0], ax.get_ylim()[1] * 0.97, "  coming weeks", ha="left", va="top", fontsize=9.5)
ax.set_ylabel("Hours per week")
ax.set_title(f"{OURS}: fitted up to {last:%d %b %Y}")
ax.legend(loc="lower left", fontsize=8, ncol=2)
ax = axes[1]
ax.axvspan(fut[0] - pd.Timedelta(days=3.5), fut[-1] + pd.Timedelta(days=3.5), color="#f2f2f2", lw=0)
ax.bar(past_err.index, past_err, width=5, color=OURS_COLOR)
ax.axhline(0, color=TEXT_SECONDARY, lw=0.8)
ax.axvline(last + pd.Timedelta(days=3.5), color="#191919", lw=1.2)
ax.set_ylabel("Error % (past weeks)")
ax.tick_params(axis="x", labelrotation=45)
fig.tight_layout()
plt.show()
print(f"Latest actual week in the tracker starts {last:%d %b %Y}.")
print("Last year's holiday weeks:", ", ".join(f"{w:%d %b %y}: {v:,.0f} h" for w, v in y.loc["2025-12-07":"2026-01-11"].items()))
t = ahead.round({"model forecast (h)": 0, "holiday factor": 2, "forecast (h)": 0, "80% low (h)": 0, "80% high (h)": 0})
t.index = t.index.strftime("%d %b %Y")
t.index.name = "week starting"
t
""")

md("""
## Conclusion: answers to the two questions

### 1. How far is Buildots' forecast from the hours CloudFactory actually worked, and in which direction?

**Too low, almost every week, by about a third.** Over the 25 clean target weeks from 3 May to 8 Nov 2026, Buildots scheduled 33,047 h for *Manual Positioning Tasks Tier 1*. CloudFactory worked 48,260 h. That's a shortfall of **15,213 h, or 31.5% of the hours worked**.

* The forecast was too low in **22 of 25 weeks**. In a typical week CloudFactory worked **1.6×** the hours scheduled.
* It was too high only in three weeks (3 May, 31 May, 8 Nov). All three were dips in hours worked, not good forecasts.
* The answer holds if the two excluded weeks are counted (24 of 27 too low, 31.2% shortfall). It also holds if task code AP is left out (22 of 25 too low, 21.7% shortfall).
* The gap narrowed in November, when Buildots raised the forecast. It's too early to say whether that lasts.

This answer depends on two things to confirm with Buildots and ops ([`OPEN_QUESTIONS.md`](../OPEN_QUESTIONS.md), questions 1-4):

* that IM + MM + AP + LA is the work behind this tier;
* that scheduled hours can be compared with hours worked.

If anything, the second point understates the gap: hours worked count only task time.

### 2. Can a forecast built from CloudFactory's own actuals predict those hours accurately?

**Yes. Its error is less than half of Buildots', using only information available when Buildots issues its forecast.** With the 80/20 split, the selected model is **simple exponential smoothing (SES)**: a weighted average of recent weeks, with the weights fitted to the data, carried forward as a flat forecast. Forecasting each week two weeks ahead, from actuals up to target − 2:

| | Ours (SES) | Buildots |
|---|---|---|
| Mean error | **15.5%** | 33.1% |
| Bias | −0.9% (unbiased) | −29.4% (too low) |
| Mean miss per week | **258 h** | 644 h |

* **The result doesn't hinge on the model choice.** All 10 candidates (models and ensembles) beat Buildots two weeks ahead: 12.8-16.9% error, against 32.7%.
* **Which one is "best" depends on the period it is judged on.** Flat forecasts win when hours level off, as in the 80/20 validation weeks (September to early December 2026). Trend models and ensembles win when hours grow: they have the lowest walk-forward error (12.8-14.4%) but overshoot once growth stops.
* **No model clearly beats the simple baseline.** The mean of the last four weeks scores as well as or better than every model (14.5% walk-forward, 10.9% one-fit). So with 16 months of history, the models add structure but not accuracy.
* **Further ahead, accuracy drops.** The error rises from 14.0% at one week ahead to 18.2% at six.
* **Use the range, not just the point.** The 80% interval is about half the forecast wide, and caught 73% of actuals, so it is still somewhat too narrow.
* **Buildots' forecast adds nothing to it.** Changes in Buildots' numbers don't explain our errors.
* **Its limit: it can't foresee dips.** The weeks with the largest errors (early and late May, early October, November) are drops in hours worked: fewer people, or fewer hours per person. Nothing in the current data explains them. Holiday, leave, rostered-capacity and work-supply data (question 5) is the most direct way to improve it.

**In short:** Buildots' forecast consistently underestimates the work. A forecast from CloudFactory's own hours is about twice as accurate, whichever model is used, and is a better basis for workforce planning. Section 10 adds a first, rough holiday adjustment from last year's Christmas week. Better accuracy now depends on new data (a holiday calendar, leave, capacity, work supply), not on a more complex model.
""")

if findings_path and findings_path.exists():
    cells.insert(1, nbf.v4.new_markdown_cell(findings_path.read_text().strip()))

nb.cells = cells
nb.metadata["kernelspec"] = {"name": "buildots-forecasting", "display_name": "buildots forecasting", "language": "python"}
nb.metadata["language_info"] = {"name": "python"}
nbf.write(nb, out)
print("wrote", out, len(cells), "cells")
