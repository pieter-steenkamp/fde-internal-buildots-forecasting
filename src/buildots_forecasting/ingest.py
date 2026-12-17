"""Load Buildots `offline_task_predictor_<YYYY-MM-DD>.xlsx` weekly workbooks into tidy frames.

Each workbook has five sheets:

* ``WorkShifts`` — hourly demand by tier. Rows are ``"<Tier> (<Measure>)"``,
  columns are a 9-day window (Sun..Mon, Israel local time), one column per hour.
  Below the tier block sit per-upload Gantt rows (``"<project>: <level>"``).
* ``Predictions-Manpower`` — per project/level, hours needed per task type,
  encoded as ``"Tier A:0.12;Tier B:0.03"``.
* ``Predictions`` — one row per predicted upload (project, level, time, source).
* ``Uploads (Israel)`` — expected upload time per project/level per day.
* ``OfflinePipelines-Manpower`` — offline pipelines (header only so far).

All times are Israel local time (Asia/Jerusalem). We keep ``ts_local`` and
add ``ts_utc`` so DST days (25 or 23 hours) line up.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import openpyxl
import pandas as pd

TZ = "Asia/Jerusalem"
FILE_RE = re.compile(r"offline_task_predictor_(\d{4}-\d{2}-\d{2})\.xlsx$")
TIER_ROW_RE = re.compile(r"^(?P<tier>.+?) \((?P<measure>.+)\)$")
GANTT_ROW_RE = re.compile(r"^(?P<project>[0-9a-f-]{36}): (?P<level>.+)$")
DAY_LABEL_RE = re.compile(r"(\d{2})\.(\d{2})\.(\d{2})$")


@dataclass
class Workbook:
    week: pd.Timestamp  # the date in the file name (a Monday)
    path: Path
    demand: pd.DataFrame  # WorkShifts tier block, long
    gantt_rows: pd.DataFrame  # WorkShifts per-upload rows (labels only)
    manpower: pd.DataFrame  # Predictions-Manpower, long
    predictions: pd.DataFrame  # Predictions
    uploads: pd.DataFrame  # Uploads (Israel), long
    offline_rows: int  # data rows in OfflinePipelines-Manpower


def _parse_day(label: str) -> pd.Timestamp:
    d, m, y = DAY_LABEL_RE.search(label.strip()).groups()
    return pd.Timestamp(year=2000 + int(y), month=int(m), day=int(d))


def _hour_columns(day_row: tuple, hour_row: tuple) -> list[dict]:
    """Map each WorkShifts data column to a timestamp.

    Day labels sit above the first column of each day. Hour ``n`` within the
    day is ``n`` hours after local midnight, counted in UTC, so a 25-hour DST
    day (an extra ``"1:00 - 1:00"`` column) maps correctly.
    """
    starts = [(i, _parse_day(v)) for i, v in enumerate(day_row) if isinstance(v, str) and v.strip()]
    cols = []
    for k, (start, day) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(hour_row)
        midnight_utc = day.tz_localize(TZ).tz_convert("UTC")
        for n, col in enumerate(range(start, end)):
            if hour_row[col] is None:
                continue
            ts_utc = midnight_utc + pd.Timedelta(hours=n)
            cols.append(
                {
                    "col": col,
                    "date": day,
                    "hour_label": hour_row[col],
                    "hours_in_day": end - start,
                    "ts_utc": ts_utc,
                    "ts_local": ts_utc.tz_convert(TZ),
                }
            )
    return cols


def _parse_workshifts(ws) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows = list(ws.iter_rows(values_only=True))
    cols = _hour_columns(rows[0], rows[1])
    demand, gantt = [], []
    for r_idx, row in enumerate(rows[2:], start=2):
        label = row[0]
        if not isinstance(label, str):
            continue
        if m := TIER_ROW_RE.match(label):
            for c in cols:
                v = row[c["col"]] if c["col"] < len(row) else None
                demand.append(
                    {
                        "tier": m["tier"],
                        "measure": m["measure"],
                        "ts_utc": c["ts_utc"],
                        "ts_local": c["ts_local"],
                        "date": c["date"],
                        "hour_label": c["hour_label"],
                        "hours_in_day": c["hours_in_day"],
                        "value": v,
                    }
                )
        elif m := GANTT_ROW_RE.match(label):
            stages = [(c, row[c["col"]]) for c in cols if c["col"] < len(row) and row[c["col"]]]
            gantt.append(
                {
                    "row": r_idx,
                    "project": m["project"],
                    "level": m["level"],
                    "n_stage_cells": len(stages),
                    "first_ts_local": stages[0][0]["ts_local"] if stages else pd.NaT,
                    "first_stage": stages[0][1] if stages else None,
                }
            )
    demand_df = pd.DataFrame(demand)
    demand_df["value"] = pd.to_numeric(demand_df["value"], errors="coerce")
    return demand_df, pd.DataFrame(gantt)


def _parse_manpower(ws) -> pd.DataFrame:
    rows = list(ws.iter_rows(values_only=True))
    header, out, project = rows[0], [], None
    for row in rows[1:]:
        project = row[0] or project
        for j, cell in enumerate(row[2:], start=2):
            if not cell:
                continue
            for part in str(cell).split(";"):
                tier, hours = part.rsplit(":", 1)
                out.append(
                    {"project": project, "level": row[1], "task_type": header[j], "tier": tier.strip(), "hours": float(hours)}
                )
    return pd.DataFrame(out, columns=["project", "level", "task_type", "tier", "hours"])


def _parse_predictions(ws) -> pd.DataFrame:
    rows = list(ws.iter_rows(values_only=True))
    df = pd.DataFrame(rows[1:], columns=["project", "level", "upload_time_raw", "creation_source", "prediction_id", "video_ids"])
    df = df.dropna(how="all")
    df["upload_ts_local"] = pd.to_datetime(df["upload_time_raw"], format="%d.%m.%y-%H:%M", errors="coerce")
    return df


def _parse_uploads(ws) -> pd.DataFrame:
    rows = list(ws.iter_rows(values_only=True))
    days = [_parse_day(h) for h in rows[0][2:]]
    out, project = [], None
    for row in rows[1:]:
        project = row[0] or project
        for day, cell in zip(days, row[2:]):
            if cell:
                hh, mm = str(cell).split(":")
                out.append(
                    {"project": project, "level": row[1], "date": day, "upload_ts_local": day + pd.Timedelta(hours=int(hh), minutes=int(mm))}
                )
    return pd.DataFrame(out, columns=["project", "level", "date", "upload_ts_local"])


def load_workbook(path: str | Path) -> Workbook:
    path = Path(path)
    m = FILE_RE.search(path.name)
    if not m:
        raise ValueError(f"Unexpected file name: {path.name}")
    week = pd.Timestamp(m.group(1))
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    demand, gantt = _parse_workshifts(wb["WorkShifts"])
    offline = sum(1 for r in wb["OfflinePipelines-Manpower"].iter_rows(min_row=2, values_only=True) if any(r))
    return Workbook(
        week=week,
        path=path,
        demand=demand,
        gantt_rows=gantt,
        manpower=_parse_manpower(wb["Predictions-Manpower"]),
        predictions=_parse_predictions(wb["Predictions"]),
        uploads=_parse_uploads(wb["Uploads (Israel)"]),
        offline_rows=offline,
    )


def load_all(raw_dir: str | Path) -> dict[str, pd.DataFrame]:
    """Load every workbook in ``raw_dir``; return stacked frames keyed by sheet, each with a ``week`` column."""
    paths = sorted(p for p in Path(raw_dir).glob("offline_task_predictor_*.xlsx") if not p.name.startswith("~$"))
    if not paths:
        raise FileNotFoundError(f"No offline_task_predictor_*.xlsx files in {raw_dir}")
    books = [load_workbook(p) for p in paths]
    frames = {}
    for name in ("demand", "gantt_rows", "manpower", "predictions", "uploads"):
        frames[name] = pd.concat([getattr(b, name).assign(week=b.week) for b in books], ignore_index=True)
    frames["files"] = pd.DataFrame(
        {
            "week": [b.week for b in books],
            "file": [b.path.name for b in books],
            "modified": [datetime.fromtimestamp(b.path.stat().st_mtime) for b in books],
            "offline_rows": [b.offline_rows for b in books],
        }
    )
    return frames
