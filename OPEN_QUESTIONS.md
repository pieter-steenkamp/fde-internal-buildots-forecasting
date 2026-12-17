# Open questions

## Project context

Buildots send CloudFactory a weekly forecast of the work they will need (`offline_task_predictor_<Monday>.xlsx`). CloudFactory plans its workforce from it. Our experience is that the forecast is inaccurate and usually too low. This project has two goals:

1. **Variance analysis.** Show, week by week, the difference between what Buildots forecast and the hours CloudFactory actually worked.
2. **Accurate predictions.** Build our own forecast from CloudFactory's actual hours, so planning no longer depends on Buildots' numbers.

Goal 1 compares two data sources that were never designed to be compared, so it rests on how they are linked. The questions below need answers before the variance figures can be used with Buildots. Goal 2 uses CloudFactory's actuals only, so it doesn't depend on questions 1 and 2. Question 5 is about goal 2: what data would help our forecast predict the weeks where it misses most.

> **Current headline** (notebook 03, *Manual Positioning Tasks Tier 1*, target weeks 3 May to 8 Nov 2026)
> Buildots' forecast was too low in **22 of 25 weeks**, with a total shortfall of **15,213 h (31.5% of hours worked)**. Without task code AP (question 2), it is still too low in 22 of 25 weeks, with a 21.7% shortfall.

| # | Question | Ask |
|---|---|---|
| 1 | [Is our mapping between Buildots' tiers and CloudFactory's tasks correct?](#1-is-our-mapping-between-buildots-tiers-and-cloudfactorys-tasks-correct) | Buildots, CloudFactory ops |
| 2 | [What is task code AP, and does it belong to Manual Positioning?](#2-what-is-task-code-ap-and-does-it-belong-to-manual-positioning) | CloudFactory ops |
| 3 | [Can scheduled hours be compared directly with hours worked?](#3-can-scheduled-hours-be-compared-directly-with-hours-worked) | Buildots, CloudFactory ops |
| 4 | [Are the forecast workbooks the forecasts Buildots actually issued?](#4-are-the-forecast-workbooks-the-forecasts-buildots-actually-issued) | Buildots |
| 5 | [What caused the dips in May and October-November 2026, and what data would let the model predict them?](#5-what-caused-the-dips-in-may-and-october-november-2026-and-what-data-would-let-the-model-predict-them) | CloudFactory ops, workforce planning, Buildots |

---

## 1. Is our mapping between Buildots' tiers and CloudFactory's tasks correct?

### How it is implemented now

**Buildots' side** ([`src/buildots_forecasting/ingest.py`](src/buildots_forecasting/ingest.py))

- Source: the `WorkShifts` sheet of each `offline_task_predictor_<Monday>.xlsx`. Rows are labelled `<Tier> (<Measure>)`, and each column is one hour.
- We take the rows with measure `Scheduled Hourly` (people scheduled per hour). We sum them over the Sunday-Saturday week that starts 6 days after the workbook's Monday.
- That gives scheduled person-hours per tier per week.

**CloudFactory's side** ([`src/buildots_forecasting/actuals.py`](src/buildots_forecasting/actuals.py))

- Source: the ops team's `Buildots - Throughput Tracker.xlsx` and `DU Goal Copy.xlsx`.
- Each throughput tab has one row per worker per week per task. We take the `Hours worked` column and sum it per task per week.
- The `Date` label is mapped to a Sunday-Saturday week. A Sunday label (used up to early August 2026) describes the week before it, and a Saturday label (used after) ends its week.
- Where one label covers two weeks, its hours are split evenly across both.

**The link** (`PAIRS` in [`tools/build_nb02.py`](tools/build_nb02.py), `COMPONENTS` in [`tools/build_nb03.py`](tools/build_nb03.py)). Each Buildots tier is compared with the sum of these CloudFactory tasks:

| Buildots tier | CloudFactory tasks | Tracker tab, column | Basis |
|---|---|---|---|
| Manual Positioning Tasks Tier 1 | IM + MM + AP + LA | `Positioner - Throughput`, `Task` | Names, and Buildots' own task types (below) |
| Refinement Tier 1 | 360 Repositioning | `Repo- Throughput`, `Remarks` | Best level correlation only (notebook 02, section 4) |
| Annotation Basic Annotator | Basic Annotation | `ES- Throughput 2026`, `Task` | Same name |
| Annotation Basic Reviewer | Basic Review | `ES- Throughput 2026`, `Task` | Same name |
| Annotation Advanced Reviewer | Advance Review | `ES- Throughput 2026`, `Task` | Same name |

### Evidence so far, for Manual Positioning

- **For:** Buildots' `Predictions-Manpower` sheet splits each tier into task types. In all 27 workbooks, *Manual Positioning Tasks Tier 1* has exactly three: *Improve Mikumator*, *Manual Majors* and *Level Attachment*. These match IM, MM and LA.
- **Against AP:** AP is not among those task types (question 2).
- **Weak fit week to week:** the weekly sum correlates only weakly with the tier's scheduled hours (r = 0.30), and its week-to-week changes move against the tier (r = −0.55). That may reflect a poor forecast rather than a wrong mapping.

### Questions

- **a)** Is *Manual Positioning Tasks Tier 1* the same work as task codes IM, MM and LA in CloudFactory's Positioner tracker? Is anything missing, such as HQ-project tasks or corrections logged elsewhere?
- **b)** Does *Refinement Tier 1* correspond to 360 Repositioning in the Repo tracker? Buildots' workbooks list its task types as *Refinement* and *Sticker Hint*, which don't match any CloudFactory task name.
- **c)** Are the three Annotation tiers the same as the Element Status tasks of the same name?

**What depends on it:** all variance figures (goal 1). That is notebook 02 sections 4-6, 9 and 10, and notebook 03 Part 1.

**Who might know:** Buildots, who define the tiers. CloudFactory ops leads for the Buildots work (e.g. Babita, Aakriti), who know which tasks the workers do for each tier.

---

## 2. What is task code AP, and does it belong to Manual Positioning?

The `Positioner - Throughput` tab has four task codes:

| Code | Meaning | Source | In Buildots' task types for this tier? |
|---|---|---|---|
| IM | Improve Mikumator | Slack threads with Buildots | Yes |
| MM | Manual Major | Slack threads with Buildots | Yes |
| LA | Level Attachment | Slack threads with Buildots | Yes |
| AP | **Unknown** | Not defined anywhere we found | **No** |

AP first appears in the week of 3 May 2026, the first week of the comparison window. It has no hours in the weeks of 17 May to 14 Jun 2026 or 11 Oct 2026. So the history our forecast is trained on (before May 2026) has no AP at all, and the tier's total jumps by about 300 h when AP starts (question 5).

### Questions

- **a)** What does AP stand for, and is it part of *Manual Positioning Tasks Tier 1*?
- **b)** Is AP a new task that started in May 2026, or was the same work logged under another code before? Were the gap weeks really without AP work, or was it not recorded?

**What depends on it:** the size of the shortfall. AP averages about 300 h a week, roughly 15% of the tier's hours worked. With AP the shortfall is 31.5%; without it, 21.7%. Buildots' forecast is too low either way.

**Who might know:** CloudFactory ops leads for the Buildots work.

---

## 3. Can scheduled hours be compared directly with hours worked?

| | Buildots | CloudFactory |
|---|---|---|
| Measure | Scheduled person-hours | `Hours worked` |
| Meaning | People scheduled per hour, summed over the week | Time spent on tasks, derived from throughput |
| Note | | The tracker's own `Hours Comparison` tab puts it at about 51% of reported hours, so it excludes idle and break time on shift |

We compare the two without rescaling.

### Questions

- **a)** What does `Scheduled Hourly` in `WorkShifts` represent: people needed on shift, or productive task time?
- **b)** Is `Hours worked` the right CloudFactory measure to compare it with, or should it be reported (shift) hours?

**What depends on it:** the size of the variance. If scheduled hours are meant to cover whole shifts, Buildots' shortfall is larger than shown, since hours worked count only task time.

**Who might know:** Buildots, for their measure. CloudFactory ops, for the tracker.

---

## 4. Are the forecast workbooks the forecasts Buildots actually issued?

All 27 `offline_task_predictor_<Monday>.xlsx` workbooks were written on 5 Nov 2026 (notebook 01). Were they produced on each Monday and saved later, or regenerated after the fact?

**What depends on it:** whether the variance analysis judges the forecasts CloudFactory actually planned from. Back-filled forecasts may have seen data that wasn't available on the Monday.

**Who might know:** Buildots.

---

## 5. What caused the dips in May and October-November 2026, and what data would let the model predict them?

Every forecast tested in notebook 03 misses most in the same weeks, all too high: early May, late May, early October and November 2026 (section 11 heatmap). The pattern looks partly seasonal, but there is too little history to be sure, and the tracker doesn't say why hours fell. We broke the *Manual Positioning* hours (IM + MM + AP + LA) down by number of people, hours per person and the other task codes:

| Week starting | Hours worked | People | Hours per person | What the data shows |
|---|---|---|---|---|
| 26 Apr 2026 | 1,644 | 93 | 17.7 | Normal week, for reference |
| **3 May 2026** | **1,119** | **64** | 17.5 | 30 people from the week before have no hours anywhere in the tracker, on any task. Those who worked did normal hours. Looks like a group on leave, or a group whose hours weren't recorded. |
| 10-17 May 2026 | about 1,975 | 92-94 | 21 | Back to normal headcount. AP appears for the first time (175-293 h a week). |
| **24 May 2026** | **1,294** | 92 | **14.1** | Same people, fewer hours each. AP has no hours (17 May to 14 Jun). The same staff also worked fewer hours in total, so they weren't moved to other Buildots tasks. |
| **31 May 2026** | **1,126** | 91 | **12.4** | As above. |
| **4 Oct 2026** | 1,724 | 98 | 17.6 | Lower hours per person, then no `Date` label for the week of 11 Oct. |
| 11-24 Oct 2026 | 3,867 for two weeks | 97 | 39.9 for two weeks | One label covering two weeks (split evenly in the analysis). |
| 25 Oct-1 Nov 2026 | 2,613 / 2,376 | 94-97 | 25-27 | Unusually high: possibly catching up. |
| **8-22 Nov 2026** | **1,912 / 1,825 / 1,645** | 92-93 | **18-21** | Same people, fewer hours each; IM falls most. Total hours of these staff fall too. |
| 29 Nov 2026 | 2,027 | 93 | 21.8 | Recovering. |

**Last year:**

- **Same time last year:** positioning hours dipped in the weeks of 12 and 19 Oct 2025 (707 h and 823 h, against about 1,000-1,100 h around them).
- **Christmas:** the week of 28 Dec 2025 was half a normal week (650 h). Headcount was normal (77 people), but they averaged 8.4 h each.

This suggests that holidays explain part of the pattern. The October-November festival season moves each year with the lunar calendar (Dashain around 20 Oct 2026, Tihar around 8-11 Nov 2026, Tihar around 20-23 Oct 2025), which would fit the dips if the team observes them.

These dates are approximate and need checking against the ops team's holiday calendar. They also don't explain the 3 May headcount drop or the late-May fall in hours per person.

Positioning data only starts in August 2025, so a yearly seasonal pattern can't be estimated yet. That needs at least two full years.

### Data that is missing and could improve the forecast

| # | Data | What it would explain | Likely source |
|---|---|---|---|
| 1 | **Holiday calendar** for each team location: public and festival holidays (e.g. Labour Day, Buddha Jayanti, Dashain, Tihar, Chhath, Christmas/New Year), with dates for 2025 and 2026 | Weeks with less capacity. The model could include a holiday adjustment for known future weeks. | CloudFactory ops / HR |
| 2 | **Planned and taken leave per person per week**, including group leave and training days | The 3 May headcount drop, and other weeks with fewer people | Workforce management / HR |
| 3 | **Rostered (scheduled) hours and headcount per week** for the Buildots team | Separates "fewer people available" from "less work per person". Rostered hours are also the closest match to Buildots' `Scheduled Hourly` (question 3). | Workforce management |
| 4 | **Time on other projects or idle time** for the same staff, from CloudFactory's own time tracking rather than the client tracker | Whether staff were moved elsewhere or waiting for work in late May and November | CloudFactory time-tracking system |
| 5 | **Work available from Buildots each week:** tasks delivered, queue or backlog size, and days with no tasks | Whether hours fell because there was less work. That is the driver Buildots' forecast should capture. | Buildots, or CloudFactory's task tool |
| 6 | **Buildots-side drivers:** number of construction sites and scans captured per week, new projects starting, and Buildots' and their customers' holidays | Volume changes that start on the client's side, which seasonality in construction may drive | Buildots |
| 7 | **Reporting completeness:** whether every team sheet was submitted each week; why the week of 11 Oct 2026 has no label; whether the 30 people missing on 3 May worked but weren't recorded | Separates real dips from gaps in the data. Gaps should be excluded, not modelled. | CloudFactory ops (tracker owners) |
| 8 | **History of task code AP** before May 2026, and the gap weeks (question 2) | Part of the May step up and the late-May dip may come from AP being recorded, then not | CloudFactory ops |
| 9 | **Longer history** of positioning work before August 2025, e.g. earlier trackers or predecessor codes (the Repo tracker has *360 Positions - Repositioning* from March 2024 to May 2025) | Two or more years of history would let the model estimate a yearly seasonal pattern | CloudFactory ops |
| 10 | **Earlier Buildots forecast workbooks**, before April 2026 | A longer comparison, and whether Buildots' forecast also misses in the same seasons | Buildots |

### How the model could use it

- **Items 1, 2 and 3 (holidays, leave, rostered capacity):** known in advance, so they can enter the forecast as inputs, for example as a holiday indicator or available hours in a regression with time-series errors. This would address the largest misses directly.
- **Items 4, 5 and 6 (work supply):** explain past dips. They would help the forecast only if Buildots can share them ahead of time.
- **Items 7 and 8 (data quality):** let us exclude recording gaps instead of treating them as real changes in workload.
- **Items 9 and 10 (longer history):** make a yearly seasonal term possible.

### Questions

- **a)** Where is the team that does the Buildots positioning work based, and which holidays does it observe? Can we get the holiday calendar for 2025-2026?
- **b)** What happened in the week of 3 May 2026, when 30 of 93 people have no hours?
- **c)** Why did hours per person fall in late May and in November 2026, with the same headcount? Was there less work from Buildots, or were staff on leave or moved to other work?
- **d)** Is there rostered headcount, leave or idle-time data for the Buildots team that we can use?
- **e)** Is there positioning data from before August 2025?

**What depends on it:** goal 2. These are the weeks where our forecast misses most (errors of +35% to +65%). Data that explains them is the most direct way to improve the forecast beyond the trend and ensemble models in notebook 03.

**Who might know:** CloudFactory ops leads for the Buildots work (e.g. Babita, Aakriti), workforce planning/HR for leave and holidays, and Buildots for work volume.
