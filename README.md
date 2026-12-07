# fde-internal-buildots-forecasting

Internal FDE engagement: **Buildots Forecasting**. We take Buildots' predicted
volumes by task type, build our own workload forecast and run it in shadow mode
against Buildots' actuals (Positioner first), so CloudFactory can plan shifts
from better demand signals.

> Temporary home. This repo moves to `cloudfactory/fde-internal-buildots-forecasting`
> (from `cloudfactory/fde-engagement-template`) once GitHub org access is granted.

## Anchors

- Jira Epic: [FDE-5222](https://cloudfactory.atlassian.net/browse/FDE-5222)
- Confluence (canonical for scope, specs, decisions): [Buildots Forecasting — November 2026–TBD](https://cloudfactory.atlassian.net/wiki/spaces/FD/pages/4919820291)

Specs live in Confluence, not here. This repo holds code, ADRs (`/decisions/`) and pointers.
