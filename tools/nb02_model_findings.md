### Results: our forecast vs Buildots scheduled hours

Buildots' forecast is compared as delivered: scheduled person-hours, with no rescaling. Actuals are CloudFactory hours worked.

**Latest comparable week (8-14 Nov).**

| Pair | Actual | Ours | Buildots scheduled | Naive lag-2 |
|---|---|---|---|---|
| All five tiers | 8,272 | 9,151 (+11%) | 7,184 (−13%) | 9,135 (+10%) |
| Manual Positioning | 1,912 | 2,302 (+20%) | 1,990 (+4%) | 2,613 (+37%) |
| Refinement | 1,772 | 1,837 (+4%) | 1,405 (−21%) | 1,846 (+4%) |
| Basic Annotator | 3,275 | 3,491 (+7%) | 2,771 (−15%) | 3,370 (+3%) |
| Basic Reviewer | 1,064 | 1,254 (+18%) | 398 (−63%) | 1,070 (+1%) |
| Advanced Reviewer | 249 | 267 (+7%) | 620 (+149%) | 236 (−5%) |

Buildots was closest on Manual Positioning that week. Over the whole backtest it is not. One week can't settle which forecast is better.

**Across the backtest (16-21 weeks per tier, 12 for the total), mean absolute % error:**

| Pair | Ours | Buildots scheduled | Buildots bias | Naive lag-2 |
|---|---|---|---|---|
| All five tiers | **8.1%** | 22.5% | −22.5% | 10.2% |
| Manual Positioning | **11.9%** | 32.5% | −31.0% | 16.6% |
| Refinement | **8.9%** | 17.2% | −17.2% | 9.4% |
| Basic Annotator | 12.2% | 21.4% | −21.4% | **12.0%** |
| Basic Reviewer | 8.9% | 67.1% | −67.1% | **8.6%** |
| Advanced Reviewer | **9.7%** | 147.7% | +147.7% | 11.4% |

1. **As delivered, Buildots' scheduled hours are a poor guide to hours worked.** The error is 17-148% per tier and 22.5% on the total. Almost all of it is a consistent level offset: Buildots is below actual on four tiers and far above on Advanced Reviewer. The reviewer split looks swapped or defined differently, since the two errors largely cancel when combined.
2. **Our model is better on every tier and on the total,** and it beats Buildots in 75-100% of individual weeks. Its average bias is between −2.5% and +3.7%.
3. **The offset is mostly units and mapping, not timing.** Scheduled hours and task hours are different measures, and section 6 shows that removing a stable ratio brings Buildots' error down to 8-23%. If staffing is planned on the raw numbers, though, the offset is a real planning error.
4. **Our model only modestly beats the naive baseline** (8.1% vs 10.2% on the total), and is level with it on Basic Annotator and Basic Reviewer. The weekly series are mostly level plus slow drift.
5. **It forecasts the hours CloudFactory worked, not Buildots' true demand.** Weeks when work queued up because staffing ran short look the same as quiet weeks. It can't anticipate a surge Buildots knows about and we don't, which is the one thing the Buildots feed could add.

**Next steps (FDE-5568).**
* Use this model as the **baseline to beat**.
* Agree with Buildots what "scheduled hours" measures and how its tiers map to ours, especially Basic vs Advanced Reviewer.
* Test whether adding Buildots' forecast as an input lowers the error, to see whether the feed carries signal our history doesn't.
* Repeat at **daily and hourly** grain once Workblock exports are available.
