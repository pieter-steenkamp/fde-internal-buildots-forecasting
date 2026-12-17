## 7. Findings

**Data.** Weekly actuals for all three workstreams cover the whole forecast window, and the week alignment holds:
* The Saturday labels match the tracker's summary tabs to 0.1 h.
* The switch from Sunday to Saturday labels in August is handled.
* The lag check (section 5) shows no consistent offset.

Three repairs are applied: one two-week label (Positioner and Repo, 11-24 Oct) is split, Element Status glitch weeks are excluded (5 of 28), and the 27 Sep week has no forecast. That leaves 20-25 clean weeks per pair. This is enough to see patterns, but not enough for confident accuracy numbers.

**1. At weekly grain, the Buildots forecast does not beat a naive baseline.** For 4 of 5 tiers, and for the total, a forecast rescaled to the right level has a higher weekly error than simply repeating the actual from two weeks earlier:

| Pair | Scaled-forecast MAPE | Naive (lag-2) MAPE |
|---|---|---|
| All five tiers | 10.7% | 8.4% |
| Manual Positioning | 15.8% | 9.8% |
| Basic Annotator | 13.4% | 10.6% |
| Basic Reviewer | 22.7% | 10.0% |
| Advanced Reviewer | 10.2% | 9.9% |

The exception is **Refinement Tier 1 against Repo 360 Repositioning**: 7.9% against 9.5%, with level r = 0.87 and the steadiest ratio (CV 0.11). That pairing comes from the data, not the names, so it needs confirming.

**2. The forecast tracks the trend, not the weekly ups and downs.** Level correlations are moderate to high because both sides rise from September. Week-on-week change correlations are weak across the board, between −0.55 and 0.46. The forecast gets the direction of the slow drift but not which weeks will be busy.

**3. Manual Positioning (our first target) is the weakest fit.**
* Actual task hours are **1.6×** the forecast (about 1,930 vs 1,320 h/week).
* Week-on-week changes move in the **opposite** direction (r = −0.55).
* The best level match is with the forecast for the **following** week (r = 0.64 vs 0.30 at lag 0). That's what you'd see if Buildots' forecast follows recent activity rather than anticipating it. The late-October rise is an example: actual hours jump in the week of 25 Oct and the forecast catches up a week later.
* Either the forecast is poor for this tier, or "Manual Positioning Tasks Tier 1" isn't the same work as CloudFactory's Positioner codes. Only Buildots can say which.

**4. The two review tiers look mis-mapped rather than mis-forecast.**
* Basic Reviewer: actual is 3.4× the forecast.
* Advanced Reviewer: actual is 0.42× the forecast.
* Combined: about 1,345 actual vs 976 forecast h/week, a 1.38× ratio, in line with the other tiers (1.2-1.6×).

This suggests CloudFactory and Buildots split review work between basic and advanced differently.

**5. CloudFactory works more hours than Buildots schedules, even before idle time is counted.** Task time alone is 1.2-1.6× the scheduled person-hours, against an expected ratio well below 1 (task time is about half of reported time). Two possible explanations:
* the forecast covers only part of the work. The workbooks are named *offline_task_predictor*, which suggests they cover offline tasks only;
* Scheduled Hourly isn't the person-hours we assume it is.

Either way, the forecast can't be used for staffing levels as it stands. At best it could be used for shape, after rescaling.

**What this means for the engagement.** At weekly grain the Buildots feed doesn't yet carry information beyond what CloudFactory's own recent actuals already give. Two things should happen before building on it (FDE-5568):
* confirm the tier ↔ task mapping;
* confirm what Scheduled Hourly covers.

Hourly or daily actuals (the `Workblock` export) are still needed to judge the forecast at the grain it is issued in. A weekly naive or seasonal baseline built from CloudFactory's own data is the benchmark any model has to beat.

## 8. Open questions

**For Buildots:**
1. Which CloudFactory task types make up each tier? In particular:
   * Is Manual Positioning Tasks Tier 1 our Positioner work (IM, MM, AP, LA), 360 Repositioning, or both?
   * Is Refinement Tier 1 our 360 Repositioning?
2. Does the predictor cover only offline tasks? Which tasks sent to CloudFactory are outside it?
3. Is Scheduled Hourly the expected work, or the staffing level that would cover it? Does it allow for idle time?
4. Were the 27 workbooks the forecasts actually issued each Monday, or regenerated on 5 Nov?

**For CloudFactory ops (tracker owners):**
1. What do Positioner codes IM, MM, AP and LA stand for? Why is AP empty for 17 May-20 Jun?
2. Should Element Status review work be split into basic and advanced the same way as Buildots' tiers?
3. What happened in the Element Status weeks of 5-11 Jul, 12-18 Jul, 2-8 Aug, 9-15 Aug and 13-19 Sep? And in Positioner and Repo for 11-24 Oct, which was reported as a single label?
4. Can the `Workblock` and `Timeline data` tabs be exported for 3 May to 14 Nov 2026?
