"""A weekly baseline forecast built only from CloudFactory's own actuals.

The model is damped-trend exponential smoothing (ETS A,Ad,N) on log weekly
hours. Taking logs makes errors relative and keeps forecasts positive. The
damped trend follows the slow drift without extrapolating it for ever. There
is no seasonal term: there are fewer than two years of weekly history, too
little to estimate yearly seasonality.

Forecasts are made **walk-forward under the same information constraint as
Buildots' feed**. The Buildots forecast for the week starting *T* is issued
on the Monday six days before *T*, when the latest complete actual week is
the one starting *T* - 14 days. So for each target week the model:

1. cuts the history at *T* - 14 days (nothing later is used, not even to
   flag anomalies),
2. blanks anomalous or missing weeks within that history and interpolates
   across them,
3. refits and forecasts as many steps ahead as needed to reach *T*
   (usually two).
"""

from __future__ import annotations

import warnings
from typing import Callable

import numpy as np
import pandas as pd

from .actuals import flag_anomalies

MIN_HISTORY = 10  # weeks; below this fall back to the mean of the last 4 weeks
LAG_WEEKS = 2  # last actual week available when a forecast for week T is issued


def clean_history(y: pd.Series, extra_bad: pd.Series | None = None) -> pd.Series:
    """Blank anomalous weeks (judged only from the data passed in), trim leading gaps, interpolate inner gaps."""
    bad = flag_anomalies(y)
    if extra_bad is not None:
        bad |= extra_bad.reindex(y.index, fill_value=False)
    y = y.where(~bad)
    first, last = y.first_valid_index(), y.last_valid_index()
    if first is None:
        return y.iloc[0:0]
    return y.loc[first:last].interpolate(limit_area="inside")


def ets_forecast(history: pd.Series, steps: int) -> float:
    """Forecast ``steps`` weeks past the end of ``history`` (weekly, no gaps)."""
    vals = history.to_numpy(dtype=float)
    if len(vals) < MIN_HISTORY:
        return float(np.mean(vals[-4:]))
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = ExponentialSmoothing(np.log(vals), trend="add", damped_trend=True, initialization_method="estimated").fit()
    return float(np.exp(fit.forecast(steps)[-1]))


def walk_forward(
    y: pd.Series,
    targets: pd.DatetimeIndex,
    extra_bad: Callable[[pd.Timestamp], pd.Series] | None = None,
    lag_weeks: int = LAG_WEEKS,
    forecaster: Callable[[pd.Series, int], float] = ets_forecast,
    clean: bool = True,
) -> pd.DataFrame:
    """One forecast per target week, using only actuals up to ``target - lag_weeks`` weeks.

    ``extra_bad(cutoff)`` may return extra weeks to treat as anomalous, for
    example a week that is bad for a sibling stream. It is called with each
    cutoff and must only look at data up to that cutoff.

    ``forecaster(history, steps)`` replaces the default ETS model, and
    ``clean=False`` skips anomaly blanking (only missing or zero weeks are
    interpolated). Both exist to compare model variants on equal terms.
    """
    out = []
    for t in targets:
        cutoff = t - pd.Timedelta(weeks=lag_weeks)
        if clean:
            hist = clean_history(y.loc[:cutoff], None if extra_bad is None else extra_bad(cutoff)).dropna()
        else:
            hist = y.loc[:cutoff].where(lambda s: s > 0).dropna()
        if hist.empty:
            out.append({"week_start": t, "forecast": np.nan, "steps": np.nan, "history_weeks": 0})
            continue
        steps = int(round((t - hist.index[-1]) / pd.Timedelta(weeks=1)))
        hist = hist.asfreq("7D").interpolate()  # ETS needs an unbroken weekly grid
        out.append({"week_start": t, "forecast": forecaster(hist, steps), "steps": steps, "history_weeks": len(hist)})
    return pd.DataFrame(out).set_index("week_start")
