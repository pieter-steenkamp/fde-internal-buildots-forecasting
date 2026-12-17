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
# Weekly comparison: Buildots forecast vs CloudFactory actuals

**Ticket:** [FDE-5565](https://cloudfactory.atlassian.net/browse/FDE-5565) follow-up · **Epic:** [FDE-5222](https://cloudfactory.atlassian.net/browse/FDE-5222) · **Builds on:** `01_predictions_feed_eda.ipynb`

This notebook asks one question: **week by week, does the Buildots forecast track the hours CloudFactory actually worked?**

| | Forecast (Buildots) | Actual (CloudFactory) |
|---|---|---|
| Source | `offline_task_predictor_<Monday>.xlsx`, `WorkShifts` sheet, measure **Scheduled Hourly** | Ops throughput trackers: `Positioner - Throughput`, `Repo- Throughput` (Throughput Tracker), `ES- Throughput 2026` (DU Goal) |
| Measures | People needed per hour, summed to **scheduled person-hours** | **Hours worked on tasks**, from throughput |
| Split | 5 tiers with volume | Task code or stream per worker |
| Grain | Hourly, summed here to Sunday-Saturday weeks | One row per worker per week |
| Window | Weeks starting 3 May to 8 Nov 2026 (27 weeks, 1 missing) | Weekly from 2024/2026 to 5 Dec 2026 |

**Read every result with three caveats:**

1. **Different measures.** The forecast is scheduled time. The actuals are time spent on tasks, which excludes idle and break time on shift. The tracker's own `Hours Comparison` tab puts task time at about **51% of reported hours**. Levels should not match one-to-one, so the notebook compares **shape** (correlation, week-on-week changes) and **accuracy after scaling**, not raw levels alone.
2. **Unconfirmed mapping.** No document says which CloudFactory task codes make up which Buildots tier. Section 4 tests candidate mappings against the data and section 5 uses the best-supported ones.
3. **Not true ex-ante forecasts.** All 27 workbooks were written on 5 Nov 2026 (notebook 01). They may be back-filled rather than the forecasts Buildots actually issued each Monday.

**Data:** forecast workbooks in `data/raw/`, ops trackers in `data/actuals/` (both gitignored: the trackers contain staff emails and performance notes). Override with `BUILDOTS_RAW_DIR` / `BUILDOTS_ACTUALS_DIR`.
""")

code("""
import os
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

REPO = Path.cwd().resolve().parent if Path.cwd().name == "notebooks" else Path.cwd().resolve()
sys.path.insert(0, str(REPO / "src"))

from buildots_forecasting import actuals as A
from buildots_forecasting.ingest import load_all
from buildots_forecasting.plotting import DIVERGING, REFERENCE, SERIES, TEXT_SECONDARY, TIER_ORDER, apply_style, tier_color

apply_style()
pd.set_option("display.width", 180)
pd.set_option("display.max_columns", 30)

RAW_DIR = Path(os.environ.get("BUILDOTS_RAW_DIR", REPO / "data" / "raw"))
ACTUALS_DIR = Path(os.environ.get("BUILDOTS_ACTUALS_DIR", REPO / "data" / "actuals"))
CACHE = REPO / "data" / "interim"
CACHE.mkdir(parents=True, exist_ok=True)
print("Forecasts:", RAW_DIR, "| Actuals:", ACTUALS_DIR)
""")

md("""
## 1. Forecast, by week

Each workbook dated Monday *W* has seven **primary days**, Sunday *W*+6 to Saturday *W*+12. They don't overlap from one file to the next (notebook 01, section 2). Summing **Scheduled Hourly** over those days gives the scheduled person-hours for the Sunday-Saturday week starting *W*+6. The forecast is issued about one week before the target week starts.

Annotation Tier 2 is all zero and is dropped. The week starting 27 Sep has no forecast because the 21 Sep workbook is missing.
""")

code("""
frames = load_all(RAW_DIR)
dm = frames["demand"]
dm = dm[dm["measure"] == "Scheduled Hourly"].copy()
dm["day"] = dm["ts_local"].dt.tz_localize(None).dt.normalize()
dm = dm[(dm["day"] >= dm["week"] + pd.Timedelta(days=6)) & (dm["day"] <= dm["week"] + pd.Timedelta(days=12))]
dm["week_start"] = dm["week"] + pd.Timedelta(days=6)

WEEKS = pd.date_range(dm["week_start"].min(), dm["week_start"].max(), freq="7D")
fc = dm.groupby(["week_start", "tier"])["value"].sum().unstack().reindex(WEEKS)
fc = fc[[t for t in TIER_ORDER if t in fc and fc[t].sum() > 0]]
fc.index.name = "week_start"
print(f"{len(WEEKS)} weeks, {WEEKS[0]:%d %b} to {WEEKS[-1]:%d %b %Y}; weeks with no forecast:",
      [f"{w:%d %b}" for w in fc.index[fc.isna().all(axis=1)]])
fc.describe().loc[["mean", "min", "max"]].round(0)
""")

md("""
## 2. Actuals: loading and the week-label rule

The trackers give each worker one row per week, labelled with a single date. Up to early August 2026 that date is a **Sunday**; after that it is a **Saturday**. Getting this wrong shifts the actuals by a week or makes two weeks fall into one bucket. The rule used by [`actuals.py`](../src/buildots_forecasting/actuals.py):

* **Saturday label = the Sunday-Saturday week ending that day.** Checked below against the tracker's own summary tabs.
* **Sunday label = the week ending the day before.** At the switch-over, the Sunday and the following Saturday label hold different hours for the same workers. They correlate no more closely than any two adjacent weeks, so they are separate weeks. This reading is the only one that leaves no gap in the sequence.

Reading the two workbooks takes about two minutes, so the tidy rows are cached in `data/interim/`. The cache is rebuilt when either workbook changes.
""")

code("""
src_files = [ACTUALS_DIR / A.TRACKER, ACTUALS_DIR / A.DU_GOAL]
cache = CACHE / "actual_rows.pkl"
stamp = CACHE / "actual_rows.stamp"
key = "|".join(f"{p.name}:{p.stat().st_mtime_ns}" for p in src_files)
if cache.exists() and stamp.exists() and stamp.read_text() == key:
    rows = pd.read_pickle(cache)
else:
    rows = A.load_rows(ACTUALS_DIR)
    rows.to_pickle(cache)
    stamp.write_text(key)

lab = rows[(rows["label_date"] >= "2026-04-01")]
(lab.assign(month=lab["label_date"].dt.to_period("M"), label_day=lab["label_date"].dt.day_name())
    .drop_duplicates(["source", "label_date"])
    .pivot_table(index="month", columns=["source", "label_day"], values="label_date", aggfunc="count", fill_value=0))
""")

md("""
**Check 1: Saturday labels against the summary tabs.** `Positioner Summary` and `Repo Summary` each show the hours for one *From-To* week. The rows with that `week_end` should add up to the same totals.
""")

code("""
def summary_check(sheet, source, first_task_row=4):
    s = pd.read_excel(ACTUALS_DIR / A.TRACKER, sheet_name=sheet, header=None)
    frm, to = pd.Timestamp(s.iat[1, 0]), pd.Timestamp(s.iat[1, 1])
    block = s.iloc[first_task_row:, :3]
    block = block.iloc[: block[0].isna().to_numpy().argmax()]  # first table only: stop at the first blank row
    block = block[block[0] != "Overall"]
    ours = rows[(rows["source"] == source) & (rows["week_end"] == to)].groupby("stream")["hours"].sum()
    out = pd.DataFrame({"summary_tab_hours": block.set_index(0)[2].astype(float)})
    out["rows_with_week_end"] = ours.reindex(out.index)
    out.insert(0, "week", f"{frm:%d %b}-{to:%d %b}")
    return out.round(1)

pd.concat([summary_check("Positioner Summary", "Positioner"), summary_check("Repo Summary", "Repo")])
""")

md("""
**Check 2: the Sunday-to-Saturday switch-over.** For each source, correlate each worker's hours between adjacent labels. If a Sunday label and the next Saturday label described the same week, that pair would correlate close to 1. It doesn't: the switch-over pair (marked) looks like any other adjacent pair.
""")

code("""
def adjacent_corr(source, start="2026-06-20", end="2026-09-10"):
    r = rows[(rows["source"] == source) & rows["label_date"].between(start, end)]
    w = r.groupby(["user", "label_date"])["hours"].sum().unstack().sort_index(axis=1)
    out = []
    for a, b in zip(w.columns[:-1], w.columns[1:]):
        x = w[[a, b]].dropna()
        out.append({"source": source, "from_label": f"{a:%a %d %b}", "to_label": f"{b:%a %d %b}",
                    "workers": len(x), "corr": round(x.corr().iat[0, 1], 3),
                    "switch_over": "<--" if a.dayofweek == 6 and b.dayofweek == 5 else ""})
    return pd.DataFrame(out)

pd.concat([adjacent_corr(s) for s in ["Positioner", "Repo", "Element Status"]], ignore_index=True)
""")

md("""
## 3. Weekly actuals and data quality

The rows are rolled up to source × stream × week on the forecast's week grid. Two repairs are made, and each one is flagged:

* **Two-week labels are split.** Positioner and Repo have no label for the week ending 17 Oct, and the label for 24 Oct holds about twice a normal week. The two weeks were reported as one, so the hours are split evenly across both and marked `split`.
* **Anomalous weeks are excluded from the metrics.** A week is excluded if its value is missing or zero, or falls outside 0.6-1.6× the median of the four weeks either side. These weeks are reported-hours glitches, such as Element Status reviews missing for 5-11 Jul and three weeks of Advance Review landing on 12-18 Jul. They still appear in the charts, as hollow markers.

* **A bad Element Status week is bad for every task in it.** In the glitch weeks, hours move between tasks. For example, Basic Annotation jumps to 5,300 h in the same week that both review tasks are empty. So if any of the three main Element Status tasks is missing or anomalous in a week, that week is excluded for all three Element Status pairs. Positioner codes behave the same way, with AP empty for five weeks in May-June, but there the pair sums every code, so the moves cancel out.

Element Status's `Task` column is blank for the **360** stream (from late June). For those rows the stream is shown as `360 (ES)`. Element Detection and Error are small and are not mapped to any tier.
""")

code("""
wk = A.weekly(rows, WEEKS[0], WEEKS[-1])
wk = A.split_two_week_labels(wk)
wk["stream"] = np.where((wk["source"] == "Element Status") & (wk["stream"] == "nan"), "360 (ES)", wk["stream"])
act = wk.assign(key=wk["source"] + " | " + wk["stream"]).pivot(index="week_start", columns="key", values="hours")
status = wk.assign(key=wk["source"] + " | " + wk["stream"]).pivot(index="week_start", columns="key", values="status")
act = act.loc[:, act.sum() > 100]          # drop streams with negligible hours in the window (Element Detection)
status = status[act.columns]

flags = pd.DataFrame({k: A.flag_anomalies(act[k]) for k in act})
excluded = flags | (status == "split")
anom = flags & act.notna() & (status != "split")
summary = pd.DataFrame({
    "mean_h_per_week": act.mean().round(0),
    "weeks_present": act.notna().sum(),
    "missing": act.isna().sum(),
    "split": (status == "split").sum(),
    "anomalous": anom.sum(),
    "anomalous_weeks (value)": [", ".join(f"{w:%d %b} ({act.at[w, k]:,.0f})" for w in anom.index[anom[k]]) for k in act],
})
summary
""")

code("""
STREAMS = {
    "Positioner": ["Positioner | IM", "Positioner | MM", "Positioner | AP", "Positioner | LA"],
    "Repo": ["Repo | 360 Repositioning", "Repo | Assessment", "Repo | HQ Assessment", "Repo | Barcode"],
    "Element Status": ["Element Status | Basic Annotation", "Element Status | Basic Review", "Element Status | 360 (ES)", "Element Status | Advance Review"],
}
fig, axes = plt.subplots(1, 3, figsize=(15, 5), sharey=False)
for ax, (src, keys) in zip(axes, STREAMS.items()):
    for i, k in enumerate([k for k in keys if k in act]):
        s, bad = act[k], excluded[k]
        ax.plot(s.index, s.where(~bad), color=SERIES[i], label=k.split(" | ")[1], marker="o", ms=3.5)
        ax.plot(s.index[bad], s[bad], ls="none", marker="o", ms=8, mfc="white", mec=SERIES[i], mew=1.5)
    ax.set_title(src)
    ax.set_ylabel("Task hours per week")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2, fontsize=8.5)
    ax.tick_params(axis="x", labelrotation=45)
    ax.set_ylim(bottom=0)
fig.suptitle("CloudFactory weekly task hours by stream (hollow = excluded from metrics)", x=0.01, ha="left", fontsize=12, fontweight="semibold")
fig.tight_layout()
""")

md("""
## 4. Which actual stream matches which forecast tier?

The names don't give a reliable mapping, so this section tests every actual stream against every tier in two ways, using clean weeks only:

* **Level correlation** of the weekly series. It is high when two series share a trend. Most series here drift upward from September, so on its own a high value is weak evidence.
* **Week-on-week change correlation** (of log changes). It is high only when the two series move up and down **in the same weeks**. This is the stricter test, and what a useful weekly forecast needs.
""")

code("""
clean = act.where(~excluded)
keys = [k for ks in STREAMS.values() for k in ks if k in clean]

def corr_tables(a, f):
    lv = pd.DataFrame({t: {k: a[k].corr(f[t]) for k in keys} for t in f})
    la, lf = np.log(a), np.log(f)
    ch = pd.DataFrame({t: {k: la[k].diff().corr(lf[t].diff()) for k in keys} for t in f})
    n_ch = pd.DataFrame({t: {k: (la[k].diff().notna() & lf[t].diff().notna()).sum() for k in keys} for t in f})
    return lv, ch, n_ch

lv, ch, n_ch = corr_tables(clean, fc)
short = {t: t.replace("Manual Positioning Tasks", "Manual Pos.").replace("Annotation ", "Ann. ") for t in fc}

fig, axes = plt.subplots(1, 2, figsize=(14, 6.2), sharey=True)
for ax, tab, title in [(axes[0], lv, "Level correlation"), (axes[1], ch, "Week-on-week change correlation")]:
    im = ax.imshow(tab.values, cmap=DIVERGING, vmin=-1, vmax=1, aspect="auto")
    for i in range(tab.shape[0]):
        for j in range(tab.shape[1]):
            v = tab.values[i, j]
            ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=8,
                    color="white" if abs(v) > 0.6 else "#191919")
    ax.set_xticks(range(tab.shape[1]), [short[t] for t in tab.columns], rotation=30, ha="right")
    ax.set_yticks(range(tab.shape[0]), tab.index)
    ax.set_title(title)
    ax.grid(False)
fig.colorbar(im, ax=axes, shrink=0.6, label="Pearson r (clean weeks)")
fig.suptitle("Actual stream (rows) vs forecast tier (columns)", x=0.01, ha="left", fontsize=12, fontweight="semibold")
print("Weeks behind each change correlation: min", int(n_ch.values.min()), "max", int(n_ch.values.max()))
""")

md("""
## 5. Candidate pairs, compared week by week

These are the pairings used from here on. Each one is chosen from the names, then checked against the evidence in section 4:

| Forecast tier | Actual stream(s) | Why |
|---|---|---|
| Manual Positioning Tasks Tier 1 | Positioner: IM + MM + AP + LA | Name, and the team's usage ("Positioner"). Unconfirmed. |
| Refinement Tier 1 | Repo: 360 Repositioning | The best level match: r = 0.87 and similar volume. Repo Assessment is the runner-up. Not confirmed by name. |
| Annotation Basic Annotator | Element Status: Basic Annotation | Same name. |
| Annotation Basic Reviewer | Element Status: Basic Review | Same name. |
| Annotation Advanced Reviewer | Element Status: Advance Review | Same name. |
| **All five tiers** | **All of the above** | A total, which cancels out errors in the mapping. |

In each panel, the actual hours use the tier's colour and the forecast is grey and dashed. Both are on the same hours axis. Expect the actual line to sit **below** the forecast, because task time is only part of scheduled time.
""")

code("""
PAIRS = {
    "Manual Positioning Tasks Tier 1": ["Positioner | IM", "Positioner | MM", "Positioner | AP", "Positioner | LA"],
    "Refinement Tier 1": ["Repo | 360 Repositioning"],
    "Annotation Basic Annotator": ["Element Status | Basic Annotation"],
    "Annotation Basic Reviewer": ["Element Status | Basic Review"],
    "Annotation Advanced Reviewer": ["Element Status | Advance Review"],
}
ES_MAIN = ["Element Status | Basic Annotation", "Element Status | Basic Review", "Element Status | Advance Review"]
ES_BAD = excluded[ES_MAIN].any(axis=1)
pa, pf, pex = {}, {}, {}
for tier, ks in PAIRS.items():
    pa[tier] = act[ks].sum(axis=1, min_count=1)
    pf[tier] = fc[tier]
    pex[tier] = (status[ks] == "split").any(axis=1) | A.flag_anomalies(pa[tier])
    if ks[0].startswith("Element Status"):
        pex[tier] |= ES_BAD
pa["All five tiers"] = pd.DataFrame(pa).sum(axis=1, min_count=len(PAIRS))
pf["All five tiers"] = pd.DataFrame(pf).sum(axis=1, min_count=len(PAIRS))
pex["All five tiers"] = pd.DataFrame(pex).any(axis=1)
pa, pf, pex = pd.DataFrame(pa), pd.DataFrame(pf), pd.DataFrame(pex)
TOTAL_COLOR = "#191919"
pcolor = lambda t: TOTAL_COLOR if t == "All five tiers" else tier_color(t)

fig, axes = plt.subplots(2, 3, figsize=(15, 7.5))
for ax, t in zip(axes.flat, pa.columns):
    a, f, bad = pa[t], pf[t], pex[t]
    ax.plot(f.index, f, color=REFERENCE, ls="--", lw=1.6)
    ax.plot(a.index, a.where(~bad), color=pcolor(t), marker="o", ms=3.5)
    ax.plot(a.index[bad], a[bad], ls="none", marker="o", ms=8, mfc="white", mec=pcolor(t), mew=1.5)
    ax.set_title(t, fontsize=10.5)
    ax.set_ylim(bottom=0)
    ax.tick_params(axis="x", labelrotation=45)
    ax.set_ylabel("Hours per week")
handles = [Line2D([], [], color="#4a4a4a", marker="o", ms=3.5, label="Actual: CF task hours (tier colour)"),
           Line2D([], [], color=REFERENCE, ls="--", label="Forecast: Buildots scheduled person-hours"),
           Line2D([], [], ls="none", marker="o", ms=8, mfc="white", mec="#4a4a4a", label="Excluded week")]
fig.legend(handles=handles, loc="lower center", ncol=3, bbox_to_anchor=(0.5, -0.02))
fig.suptitle("Weekly actual vs forecast, per pair", x=0.01, ha="left", fontsize=12, fontweight="semibold")
fig.tight_layout(rect=(0, 0.04, 1, 1))
""")

md("""
**Ratio over time.** If the forecast tracked actual demand and only the units differed, actual ÷ forecast would be a flat line. A drifting or jumpy ratio means the forecast misses real movement.
""")

code("""
ratio = (pa / pf).where(~pex)
fig, ax = plt.subplots(figsize=(12, 4.4))
for t in ratio:
    ax.plot(ratio.index, ratio[t], color=pcolor(t), marker="o", ms=3, lw=2.4 if t == "All five tiers" else 1.6, label=t)
ax.axhline(1, color=TEXT_SECONDARY, lw=0.8)
ax.set_ylabel("Actual task hours / forecast scheduled hours")
ax.set_yscale("log")
ax.set_yticks([0.25, 0.5, 1, 2, 4], ["0.25×", "0.5×", "1×", "2×", "4×"])
ax.set_title("Actual ÷ forecast by week (log scale, clean weeks only)")
ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=3, fontsize=8.5)
fig.tight_layout()
""")

md("""
**Alignment check.** If the week mapping on either side were off by one, the correlations would peak at a lag other than 0. This shifts the actuals by −2 to +2 weeks against the forecast. A positive lag means the actual is compared with the forecast for a **later** week.
""")

code("""
def lag_table(stat):
    out = {}
    for t in pa:
        a = pa[t].where(~pex[t])
        f = pf[t]
        row = {}
        for lag in range(-2, 3):
            fs = f.shift(-lag)
            row[lag] = a.corr(fs) if stat == "level" else np.log(a).diff().corr(np.log(fs).diff())
        out[t] = row
    return pd.DataFrame(out).T.round(2)

print("Level correlation by lag (weeks)"); display(lag_table("level"))
print("Week-on-week change correlation by lag (weeks)"); display(lag_table("change"))
""")

md("""
## 6. Accuracy against a naive baseline

A forecast is useful only if it beats what we could already do without it. In the table below:

* **Scaled forecast.** Because the units differ, the forecast is multiplied by the median actual/forecast ratio of the clean weeks up to two weeks before the target (at least four weeks). Those are the actuals that exist when the forecast is issued, so no week's error uses its own actual. That is the best the forecast could do if a single constant converted scheduled hours to task hours.
* **Naive baseline.** When the forecast for week *T* is issued (Monday, six days before *T* starts), the latest complete actual week is *T* − 2. The naive prediction for *T* is that week's actual.
* Both are scored with **MAPE** on the same weeks: those where the target, the lag-2 actual and the scaled forecast are all clean.
""")

code("""
def scored(t, min_hist=4):
    a, f, ok = pa[t], pf[t], ~pex[t] & pa[t].notna() & pf[t].notna()
    r = (a / f).where(ok)
    scale = r.expanding(min_periods=min_hist).median().shift(2)  # ratios known when the forecast is issued
    fc_scaled = f * scale
    naive = a.where(~pex[t]).shift(2)
    mask = ok & fc_scaled.notna() & naive.notna()
    ape_f = ((fc_scaled - a).abs() / a)[mask]
    ape_n = ((naive - a).abs() / a)[mask]
    la, lf = np.log(a.where(ok)), np.log(f.where(ok))
    return {
        "clean_weeks": int(ok.sum()),
        "actual_mean": a[ok].mean(),
        "forecast_mean": f[ok].mean(),
        "median_ratio": r.median(),
        "ratio_cv": r.std() / r.mean(),
        "level_corr": a[ok].corr(f[ok]),
        "wow_change_corr": la.diff().corr(lf.diff()),
        "scored_weeks": int(mask.sum()),
        "MAPE_scaled_forecast_%": 100 * ape_f.mean(),
        "MAPE_naive_lag2_%": 100 * ape_n.mean(),
        "forecast_beats_naive_weeks_%": 100 * (ape_f < ape_n).mean(),
    }

metrics = pd.DataFrame({t: scored(t) for t in pa}).T
metrics.round({"actual_mean": 0, "forecast_mean": 0, "median_ratio": 2, "ratio_cv": 2, "level_corr": 2, "wow_change_corr": 2,
               "MAPE_scaled_forecast_%": 1, "MAPE_naive_lag2_%": 1, "forecast_beats_naive_weeks_%": 0})
""")

code("""
m = metrics.loc[list(pa.columns)]
fig, ax = plt.subplots(figsize=(11, 3.8))
y = np.arange(len(m))
ax.barh(y + 0.19, m["MAPE_scaled_forecast_%"], height=0.36, color=REFERENCE, label="Scaled Buildots forecast")
ax.barh(y - 0.19, m["MAPE_naive_lag2_%"], height=0.36, color=SERIES[1], label="Naive: actual from 2 weeks earlier")
for yi, (v1, v2) in enumerate(zip(m["MAPE_scaled_forecast_%"], m["MAPE_naive_lag2_%"])):
    ax.text(v1 + 0.4, yi + 0.19, f"{v1:.0f}%", va="center", fontsize=8.5, color=TEXT_SECONDARY)
    ax.text(v2 + 0.4, yi - 0.19, f"{v2:.0f}%", va="center", fontsize=8.5, color=TEXT_SECONDARY)
ax.set_yticks(y, m.index)
ax.invert_yaxis()
ax.grid(axis="y", visible=False)
ax.grid(axis="x", visible=True)
ax.set_axisbelow(True)
ax.set_xlabel("Mean absolute % error on weekly hours (lower is better)")
ax.set_title("Weekly error: scaled forecast vs naive baseline")
ax.legend(loc="lower right")
fig.tight_layout()
""")

if findings_path and findings_path.exists():
    md(findings_path.read_text())

md("""
## 9. Our own forecast from CloudFactory actuals

Can a simple model trained only on CloudFactory's own weekly actuals forecast as well as Buildots, or better?

**Model** ([`model.py`](../src/buildots_forecasting/model.py)): damped-trend exponential smoothing on log weekly hours, one model per pair. It follows the level and the slow drift and damps the trend so it isn't extrapolated for ever. There is no seasonal term, because under two years of weekly history is too little to estimate yearly seasonality. The all-tier total is the sum of the five pair forecasts.

**Same information as Buildots.** Buildots' forecast for week *T* is issued on the Monday before, when the latest complete actual week is *T* − 2. So for each target week the model is refitted on actuals **up to *T* − 2 only**, and forecasts two weeks ahead. Anomalous weeks are blanked and interpolated, and that cleaning also sees nothing after the cutoff. This is a walk-forward backtest: every point plotted below is a genuine out-of-sample forecast.

**Training history** goes back as far as each stream does (table below): Positioner from August 2025, Repo 360 Repositioning from late September 2025, Element Status from late December 2025. An earlier Repo stream, *360 Positions - Repositioning*, ended in May 2025 after a four-month gap, so it isn't joined on. That gives 16-38 weeks of history at the first target week, which is short for the Element Status pairs.

**Training, hold-out and forecast weeks.** The chart below shades three regions:
- **Training only** (light grey, left): all the actual history we have before the comparison window, used only to fit. No forecast is scored there, and Buildots has no forecasts for it (the first workbook covers the week of 3 May). Each tier's actuals start where its stream starts (table below).
- **Backtest** (white): every week is held out from its own forecast. The model is refitted on actuals up to two weeks before, then forecasts that week; the week joins the training data only for later forecasts. These points measure out-of-sample accuracy and are what the error table scores.
- **Forecast week** (darker grey, diamond): the latest week with a Buildots forecast to compare. For it, the model saw actuals only up to the dotted line, two weeks earlier.

**Comparison.** The charts and tables compare the two things we actually have: **Buildots' scheduled hours, as delivered (no rescaling)**, and **CloudFactory's actual hours worked**. Our forecast and the naive lag-2 baseline are in actual hours worked too. All forecasts are scored on the same clean weeks. Section 6 has the rescaled view, which removes Buildots' constant level offset to isolate week-to-week shape.

Caveat: actual task hours partly reflect **staffing**, not only Buildots' demand. When there's more work than people, hours are capped. Any forecast built on these actuals inherits that.
""")

code("""
from buildots_forecasting.model import walk_forward

# Full weekly history on the same Sunday grid as WEEKS.
HIST_START = WEEKS[0] - pd.Timedelta(weeks=(WEEKS[0] - pd.Timestamp("2024-03-31")).days // 7)
HIST_END = rows["week_start"].max()
wk_h = A.split_two_week_labels(A.weekly(rows, HIST_START, HIST_END))
wk_h["stream"] = np.where((wk_h["source"] == "Element Status") & (wk_h["stream"] == "nan"), "360 (ES)", wk_h["stream"])
act_h = wk_h.assign(key=wk_h["source"] + " | " + wk_h["stream"]).pivot(index="week_start", columns="key", values="hours")
hist_pairs = pd.DataFrame({t: act_h[ks].sum(axis=1, min_count=1) for t, ks in PAIRS.items()})

def es_bad_until(cutoff):
    comps = act_h[ES_MAIN].loc[:cutoff]
    return pd.DataFrame({c: A.flag_anomalies(comps[c]) for c in ES_MAIN}).any(axis=1)

ours = {}
runs = {}
for t in PAIRS:
    extra = es_bad_until if PAIRS[t][0].startswith("Element Status") else None
    runs[t] = walk_forward(hist_pairs[t], WEEKS, extra_bad=extra)
    ours[t] = runs[t]["forecast"]
ours = pd.DataFrame(ours)
ours["All five tiers"] = ours[list(PAIRS)].sum(axis=1, min_count=len(PAIRS))

# Comparators, on the same footing as section 6.
bld = pf  # Buildots scheduled person-hours, as delivered
naive = pa.where(~pex).shift(2)

pd.DataFrame({
    "first_history_week": [hist_pairs[t].first_valid_index().date() for t in PAIRS],
    "history_weeks_at_first_target": [int(runs[t]["history_weeks"].iloc[0]) for t in PAIRS],
    "steps_ahead (usual)": [int(runs[t]["steps"].mode().iloc[0]) for t in PAIRS],
}, index=list(PAIRS))
""")

code("""
OURS_COLOR = SERIES[6]  # violet: not used by any tier
LATEST = max(w for w in WEEKS if pd.notna(pf.at[w, "All five tiers"]) and pd.notna(pa.at[w, "All five tiers"]))

SHOW_FROM = min(hist_pairs[t].first_valid_index() for t in PAIRS)  # all training history we have
CUTOFF = LATEST - pd.Timedelta(weeks=2)   # last actual week the latest-week forecast was allowed to see
half = pd.Timedelta(days=3.5)
TRAIN_SHADE, FC_SHADE = "#f4f4f4", "#dcdcdc"

hist_all = hist_pairs.assign(**{"All five tiers": hist_pairs[list(PAIRS)].sum(axis=1, min_count=len(PAIRS))})

def draw_panel(ax, t, show_naive=False):
    # Actual (training-only history + backtest window), our forecast, Buildots scheduled hours, regions.
    pre = hist_all[t].loc[SHOW_FROM:WEEKS[0] - pd.Timedelta(weeks=1)]
    pre_bad = A.flag_anomalies(hist_all[t]).reindex(pre.index).fillna(False).astype(bool)
    a = pd.concat([pre, pa[t]])
    bad = pd.concat([pre_bad, pex[t]])
    ax.axvspan(SHOW_FROM - half, WEEKS[0] - half, color=TRAIN_SHADE, zorder=0)
    ax.axvspan(LATEST - half, LATEST + half, color=FC_SHADE, zorder=0)
    ax.axvline(CUTOFF + half, color="#4a4a4a", ls=":", lw=1.1, zorder=1)
    if show_naive:
        ax.plot(naive.index, naive[t], color=SERIES[1], lw=1.1, alpha=0.9)
    ax.plot(bld.index, bld[t], color=REFERENCE, ls="--", lw=1.6)
    ax.plot(ours.index, ours[t], color=OURS_COLOR, lw=1.8)
    ax.plot([LATEST], [ours.at[LATEST, t]], color=OURS_COLOR, marker="D", ms=6, ls="none")
    ax.plot(a.index, a.where(~bad), color=pcolor(t), marker="o", ms=3.5, lw=1.4)
    ax.plot(a.index[bad], a[bad], ls="none", marker="o", ms=8, mfc="white", mec=pcolor(t), mew=1.5)
    ax.set_xlim(SHOW_FROM - half, LATEST + half)
    ax.set_ylim(bottom=0)
    ax.tick_params(axis="x", labelrotation=45)
    ax.set_ylabel("Hours per week")

def legend_handles(show_naive=False):
    h = [Line2D([], [], color="#4a4a4a", marker="o", ms=3.5, label="Actual: CF hours worked (tier colour)"),
         Line2D([], [], color=OURS_COLOR, lw=1.8, label="Our forecast (diamond = forecast week)"),
         Line2D([], [], color=REFERENCE, ls="--", label="Buildots forecast: scheduled hours (as delivered)")]
    if show_naive:
        h.append(Line2D([], [], color=SERIES[1], lw=1.1, label="Naive: actual from 2 weeks earlier"))
    return h + [Line2D([], [], ls="none", marker="o", ms=8, mfc="white", mec="#4a4a4a", label="Excluded week"),
                plt.Rectangle((0, 0), 1, 1, color=TRAIN_SHADE, label="Training only (nothing scored)"),
                plt.Rectangle((0, 0), 1, 1, fc="white", ec="#bdbdbd", label="Backtest: each week held out from its forecast"),
                plt.Rectangle((0, 0), 1, 1, color=FC_SHADE, label=f"Forecast week ({LATEST:%d %b})"),
                Line2D([], [], color="#4a4a4a", ls=":", label=f"Data cut-off for that forecast (week of {CUTOFF:%d %b})")]

fig, axes = plt.subplots(2, 3, figsize=(15, 7.8))
for ax, t in zip(axes.flat, pa.columns):
    draw_panel(ax, t)
    ax.set_title(t, fontsize=10.5)
handles = legend_handles()
fig.legend(handles=handles, loc="lower center", ncol=4, bbox_to_anchor=(0.5, 0.0), fontsize=8.5)
fig.suptitle("Weekly actual vs our forecast vs Buildots, per pair (all forecasts issued two weeks ahead)", x=0.01, ha="left", fontsize=12, fontweight="semibold")
fig.tight_layout(rect=(0, 0.06, 1, 1))
""")

md("""
**The latest comparable week.** This is the last week with both a Buildots forecast and actuals. Errors are relative to the actual task hours.
""")

code("""
lat = pd.DataFrame({
    "actual": pa.loc[LATEST],
    "ours": ours.loc[LATEST],
    "buildots_scheduled": bld.loc[LATEST],
    "naive_lag2": naive.loc[LATEST],
    "actual_excluded": pex.loc[LATEST],
})
for c in ["ours", "buildots_scheduled", "naive_lag2"]:
    lat[f"err_{c}_%"] = 100 * (lat[c] - lat["actual"]) / lat["actual"]
print(f"Week {LATEST:%d %b} - {LATEST + pd.Timedelta(days=6):%d %b %Y}")
lat.round({"actual": 0, "ours": 0, "buildots_scheduled": 0, "naive_lag2": 0,
           "err_ours_%": 1, "err_buildots_scheduled_%": 1, "err_naive_lag2_%": 1})
""")

md("""
**Across the whole backtest.** One week is a single draw, so here are all weeks where the actual is clean and all three forecasts exist.
""")

code("""
rows_s = []
for t in pa.columns:
    m = ~pex[t] & pa[t].notna() & ours[t].notna() & bld[t].notna() & naive[t].notna()
    a = pa[t][m]
    ape = {k: ((v[t][m] - a).abs() / a) for k, v in {"ours": ours, "buildots": bld, "naive": naive}.items()}
    rows_s.append({"pair": t, "weeks": int(m.sum()),
                   "MAPE_ours_%": 100 * ape["ours"].mean(),
                   "MAPE_buildots_%": 100 * ape["buildots"].mean(),
                   "bias_buildots_%": 100 * ((bld[t][m] - a) / a).mean(),
                   "MAPE_naive_lag2_%": 100 * ape["naive"].mean(),
                   "bias_ours_%": 100 * ((ours[t][m] - a) / a).mean(),
                   "ours_beats_buildots_weeks_%": 100 * (ape["ours"] < ape["buildots"]).mean()})
score = pd.DataFrame(rows_s).set_index("pair")
display(score.round(1))

fig, ax = plt.subplots(figsize=(11, 4.4))
y = np.arange(len(score))
bars = [("MAPE_ours_%", OURS_COLOR, "Our forecast"), ("MAPE_buildots_%", REFERENCE, "Buildots scheduled hours"),
        ("MAPE_naive_lag2_%", SERIES[1], "Naive: actual from 2 weeks earlier")]
for k, (col, colr, lab) in enumerate(bars):
    off = (k - 1) * 0.27
    ax.barh(y + off, score[col], height=0.25, color=colr, label=lab)
    for yi, v in enumerate(score[col]):
        ax.text(v + 0.3, yi + off, f"{v:.0f}%", va="center", fontsize=8, color=TEXT_SECONDARY)
ax.set_yticks(y, score.index)
ax.invert_yaxis()
ax.grid(axis="y", visible=False)
ax.grid(axis="x", visible=True)
ax.set_axisbelow(True)
ax.set_xlabel("Mean absolute % error on weekly hours vs actual hours worked (lower is better)")
ax.set_title("Walk-forward error, same weeks for all three")
ax.legend(loc="lower right", fontsize=8.5)
fig.tight_layout()
""")

model_findings = Path(sys.argv[3]) if len(sys.argv) > 3 else None
if model_findings and model_findings.exists():
    md(model_findings.read_text())

md("""
## 10. Per-tier detail

One full-width chart per tier, same regions and lines as the 2 x 3 chart in section 9, plus the naive baseline (orange). The subtitle gives the forecast-week numbers and the backtest error for each forecast.
""")

code("""
for t in pa.columns:
    fig, ax = plt.subplots(figsize=(13, 4.6))
    draw_panel(ax, t, show_naive=True)
    act_l, our_l, bld_l = pa.at[LATEST, t], ours.at[LATEST, t], bld.at[LATEST, t]
    pct = lambda v: f"{100 * (v - act_l) / act_l:+.0f}%"
    sc = score.loc[t]
    ax.set_title(f"{t}", loc="left", fontsize=12, fontweight="semibold", pad=22)
    ax.text(0, 1.02, f"Forecast week {LATEST:%d %b}: actual {act_l:,.0f} h, ours {our_l:,.0f} h ({pct(our_l)}), "
                     f"Buildots scheduled {bld_l:,.0f} h ({pct(bld_l)}).   "
                     f"Backtest error over {int(sc['weeks'])} weeks: ours {sc['MAPE_ours_%']:.1f}%, "
                     f"Buildots {sc['MAPE_buildots_%']:.1f}%, naive {sc['MAPE_naive_lag2_%']:.1f}%",
            transform=ax.transAxes, fontsize=9, color=TEXT_SECONDARY)
    fig.legend(handles=legend_handles(show_naive=True), loc="lower center", ncol=5, bbox_to_anchor=(0.5, 0.0), fontsize=8)
    fig.tight_layout(rect=(0, 0.12, 1, 1))
    plt.show()
""")

nb.cells = cells
nb.metadata["kernelspec"] = {"name": "buildots-forecasting", "display_name": "buildots forecasting", "language": "python"}
nb.metadata["language_info"] = {"name": "python"}
nbf.write(nb, out)
print("wrote", out, len(cells), "cells")
