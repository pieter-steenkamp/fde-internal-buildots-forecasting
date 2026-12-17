## Findings

### Goal 1: variance between Buildots' forecast and hours worked

**Buildots' forecast for this tier was too low in 22 of 25 weeks, by about a third.** Over the target weeks 3 May to 8 Nov 2026 (clean weeks only, section 2):

| | Hours |
|---|---|
| Buildots scheduled | 33,047 |
| CloudFactory worked | 48,260 |
| **Shortfall** | **15,213 (31.5% of hours worked)** |

* In a typical week, CloudFactory worked **1.6×** the hours Buildots scheduled. The median week's forecast missed **37%** of the work.
* The forecast was too low by 25-50% in almost every week from June to September. The three weeks it was too high were 3 May, 31 May and 8 Nov.
* The gap narrowed in November, when Buildots raised the forecast to about 1,990 h. It is too early to tell whether that lasts.
* Counting the two excluded weeks makes no difference: 24 of 27 weeks too low, and a 31.2% shortfall.
* **The conclusion holds without AP.** Buildots' own workbooks list Improve Mikumator, Manual Majors and Level Attachment under this tier, but not AP. Leaving AP out of the actuals, Buildots is still too low in 22 of 25 weeks, with a shortfall of 21.7% (9,145 h) instead of 31.5%.
* This rests on two assumptions to confirm ([`OPEN_QUESTIONS.md`](../OPEN_QUESTIONS.md)): that IM + MM + AP + LA is the work behind this tier, and that scheduled hours and hours worked can be compared directly. Hours worked count only time on tasks, so if scheduled hours are meant to cover whole shifts, the shortfall is larger than shown.

### Goal 2: an accurate forecast from actual data

**We tested 10 candidate forecasts (6 models and 4 ensembles) against 2 simple baselines, and selected the best candidate** (section 5). Each was scored in two ways:

* **Training and validation, split 80/20:** fitted once on the first 80% of weeks (57 weeks, 3 Aug 2025 to 30 Aug 2026), then scored on the last 20% (14 weeks, 6 Sep to 6 Dec 2026).
* **Walk-forward, two weeks ahead:** refitted every week, which is how a weekly forecast would be issued, over all weeks Buildots forecast.

The selected model is **simple exponential smoothing (SES)**: a weighted average of recent weeks with fitted weights, giving a flat forecast. It has the best mean of the two scores among the candidates: 10.9% in the 80/20 validation and 16.0% walk-forward. In the validation weeks hours were flat and then fell, so flat forecasts did best (about 11%) and trend models overshot (16-22%).

**Our forecast's error is less than half of Buildots' on the same weeks** (23 scored weeks, section 8):

| Forecast | Mean error | Bias | Mean miss per week |
|---|---|---|---|
| **Ours (SES)** | **15.5%** | −0.9% | **258 h** |
| Naive (actual two weeks earlier) | 18.3% | +3.4% | 289 h |
| Buildots scheduled | 33.1% | −29.4% | 644 h |

* **Every candidate beats Buildots.** Two weeks ahead, all 10 score 12.8-16.9%, against Buildots' 32.7% on the same weeks. Goal 2 doesn't depend on which model is chosen.
* **No model clearly beats the simple baseline.** The mean of the last four weeks scores as well as or better than every model on the combined score (14.5% walk-forward, 10.9% one-fit). With 16 months of history, the models add structure but not accuracy.
* **The "best" model depends on the period.** Trend models and ensembles have the lowest walk-forward error (12.8-14.4%), but overshoot when growth stops. An earlier version of this notebook validated on 31 weeks of mostly growth and selected the S-H-D ensemble (SES + Holt + damped trend).
* **It is unbiased.** On average ours is within 1% of hours worked; Buildots' is 29% too low.
* **The uncertainty is wide.** The 80% interval, built from the model's own past errors, is about half the forecast wide. 73% of actuals fell inside it, fewer than the 80% target. Staffing should plan for that range, not a point.
* **Lead time costs accuracy.** Forecasting 6 weeks ahead instead of 1 raises the error from 14.0% to 18.2% (section 8).
* **Buildots' forecast doesn't help ours.** Changes in Buildots' forecast don't explain our errors (r = −0.28, section 9).
* **The selection is slightly optimistic.** The same weeks were used to pick the model and to score it.

**The weakness that remains: no candidate predicts the dips.** Every model overshoots the weeks of 3 May, 31 May and 4 Oct, and most of November. The tracker shows fewer people working (3 May) or fewer hours per person (late May, November). Possible causes are holidays, leave, less work from Buildots, or gaps in reporting. The data to tell these apart is listed in [`OPEN_QUESTIONS.md`](../OPEN_QUESTIONS.md), question 5.

**Forecast for the coming weeks** (section 10): about **2,000 h** a week for the weeks starting 13 and 20 Dec 2026 and 3 Jan 2027 (80% range roughly 1,550-2,590 h). For the week starting 27 Dec it is about **1,100 h** (950-1,430 h). That is the model forecast scaled by 0.55, the drop in the same week last year (28 Dec 2025: 650 h against about 1,170 h around it). This holiday adjustment rests on a single year, so treat it as a rough guide.

### Next steps

* **Confirm the mapping and the measures** with Buildots and ops ([`OPEN_QUESTIONS.md`](../OPEN_QUESTIONS.md), questions 1-4), before using the variance figures externally.
* **Get the data behind the dips** (question 5): holiday calendar, leave and rostered headcount, and work available from Buildots. Holidays and rostered capacity are known in advance, so they can go into the forecast as inputs.
* **Replace the rough holiday adjustment** (last year's Christmas dip, section 10) with a holiday calendar once ops can provide one.
* **Report forecasts with their 80% range**, since the range is wider than the gap between candidate models.
