"""Load CloudFactory's weekly throughput actuals into a tidy weekly frame.

Sources are the ops team's two Google Sheets, downloaded as xlsx:

* ``Buildots - Throughput Tracker.xlsx``
  * ``Positioner - Throughput``: per worker x week x task code (IM, MM, AP, LA).
  * ``Repo- Throughput``: per worker x week x stream. The stream name is in
    ``Remarks`` (360 Repositioning, Assessment, HQ Assessment, Barcode), because
    ``Task`` is blank for 360 Repositioning.
* ``DU Goal Copy.xlsx``
  * ``ES- Throughput 2026``: Element Status, per worker x week x task (Basic
    Annotation, Basic Review, Advance Review, Error, Element Detection).

``Hours worked`` is time spent on tasks, derived from throughput. It is not
shift or scheduled time: the tracker's ``Hours Comparison`` tab puts it at
about half of reported hours.

Week labels
-----------
Every row carries one date per week. Up to early August 2026 the date is a
Sunday, afterwards a Saturday. A Saturday is the **end** of a Sunday-Saturday
week (checked against the tracker's own summary tabs). A Sunday is the day
**after** the week it describes: the Sunday and Saturday labels at the
switch-over describe different workers' hours (per-worker correlation is no
higher than between any two adjacent weeks), and the sequence stays gap-free
only on that reading. So ``week_end = date`` for Saturdays and ``date - 1 day``
for Sundays.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

TRACKER = "Buildots - Throughput Tracker.xlsx"
DU_GOAL = "DU Goal Copy.xlsx"


def week_end_from_label(d: pd.Series) -> pd.Series:
    """Map a tracker date label to the Saturday that ends its Sunday-Saturday week."""
    d = pd.to_datetime(d, errors="coerce")
    dow = d.dt.dayofweek  # Mon=0 .. Sat=5, Sun=6
    out = d.where(dow == 5, d - pd.Timedelta(days=1))
    return out.where(dow.isin([5, 6]))  # anything else is unexpected -> NaT


def _tidy(df: pd.DataFrame, source: str, user_col: str, stream_col: str, units_col: str) -> pd.DataFrame:
    df = df.dropna(subset=["Date"]).copy()
    out = pd.DataFrame(
        {
            "source": source,
            "stream": df[stream_col].astype(str).str.strip(),
            "user": df[user_col],
            "label_date": pd.to_datetime(df["Date"], errors="coerce"),
            "hours": pd.to_numeric(df["Hours worked"], errors="coerce"),
            "units": pd.to_numeric(df[units_col], errors="coerce"),
        }
    )
    out["week_end"] = week_end_from_label(out["label_date"])
    out["week_start"] = out["week_end"] - pd.Timedelta(days=6)
    return out


def load_rows(actuals_dir: str | Path) -> pd.DataFrame:
    """Per-worker rows from all three throughput tabs, with ``week_start``/``week_end``."""
    d = Path(actuals_dir)
    pos = pd.read_excel(d / TRACKER, sheet_name="Positioner - Throughput")
    rep = pd.read_excel(d / TRACKER, sheet_name="Repo- Throughput")
    es = pd.read_excel(d / DU_GOAL, sheet_name="ES- Throughput 2026")
    rows = pd.concat(
        [
            _tidy(pos, "Positioner", "User", "Task", "Tasks"),
            _tidy(rep, "Repo", "Email", "Remarks", "Total Answers"),
            _tidy(es, "Element Status", "Email", "Task", "Total Answers"),
        ],
        ignore_index=True,
    )
    return rows[rows["week_end"].notna()]


def weekly(rows: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    """Weekly hours per (source, stream) on a complete Sunday-start week grid.

    Returns long frame: source, stream, week_start, hours, n_labels, status.
    ``status`` is ``ok``, ``missing``, ``split`` (half of a label that covered
    two weeks) or ``anomaly`` (see :func:`flag_anomalies`).
    """
    grid = pd.date_range(start, end, freq="7D")
    out = []
    for (src, stream), g in rows.groupby(["source", "stream"]):
        w = g.groupby("week_start")["hours"].sum().reindex(grid)
        status = pd.Series(np.where(w.isna(), "missing", "ok"), index=grid)
        out.append(pd.DataFrame({"source": src, "stream": stream, "week_start": grid, "hours": w.values, "status": status.values}))
    return pd.concat(out, ignore_index=True)


def split_two_week_labels(wk: pd.DataFrame, by: str = "source", min_ratio: float = 1.6) -> pd.DataFrame:
    """Split a label that covers two weeks across both.

    A source-level week that is missing, followed by a week whose total is at
    least ``min_ratio`` x the median of its neighbours, is treated as one label
    covering both weeks. Its hours are split evenly per stream and marked ``split``.
    """
    wk = wk.copy()
    for src, g in wk.groupby(by):
        tot = g.groupby("week_start")["hours"].sum(min_count=1).sort_index()
        weeks = list(tot.index)
        for i in range(1, len(weeks) - 1):
            prev_w, this_w = weeks[i - 1], weeks[i]
            if not np.isnan(tot[prev_w]) or np.isnan(tot[this_w]):
                continue
            neigh = tot.iloc[max(0, i - 4) : i + 4].drop([prev_w, this_w], errors="ignore").median()
            if tot[this_w] >= min_ratio * neigh:
                m_this = (wk[by] == src) & (wk["week_start"] == this_w)
                m_prev = (wk[by] == src) & (wk["week_start"] == prev_w)
                half = wk.loc[m_this].set_index("stream")["hours"] / 2
                wk.loc[m_this, "hours"] = wk.loc[m_this, "stream"].map(half).values
                wk.loc[m_prev, "hours"] = wk.loc[m_prev, "stream"].map(half).values
                wk.loc[m_this | m_prev, "status"] = "split"
    return wk


def flag_anomalies(series: pd.Series, window: int = 9, lo: float = 0.6, hi: float = 1.6) -> pd.Series:
    """True where a weekly value is missing/zero or outside [lo, hi] x its centred rolling median (self excluded)."""
    s = series.astype(float)
    vals = s.to_numpy()
    med = np.full(len(s), np.nan)
    h = window // 2
    for i in range(len(s)):
        neigh = np.r_[vals[max(0, i - h) : i], vals[i + 1 : i + 1 + h]]
        neigh = neigh[~np.isnan(neigh)]
        if len(neigh):
            med[i] = np.median(neigh)
    ratio = vals / med
    return pd.Series((np.isnan(vals)) | (vals <= 0) | (ratio < lo) | (ratio > hi), index=s.index)
