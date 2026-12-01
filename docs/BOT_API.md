# Bot API

These are static JSON files, rebuilt by the daily job (weekdays 22:30 UTC) and served from GitHub Pages:

```
https://nigelcc-bit.github.io/octopus-brain/api/<file>
```

Rules for bots:
- **Read-only.** Bots fetch these files and nothing else. They get no credentials and are not an intake path.
- **Public data only.** Vault indicators, hypotheses and charts never appear here; a test and a pre-publish guard enforce this.
- **Polling.** Once per hour at most is plenty, since the data changes once per weekday. Compare `run_time` to detect a new run.
- **Versioning.** `schema_version` is 1. Fields may be added without a bump. Removing or renaming a field bumps the version.

Dates are `YYYY-MM-DD`. `run_time` is an ISO 8601 UTC timestamp.

## `api/meta.json`

```json
{
  "schema_version": 1,
  "run_time": "2026-12-01T22:30:00+00:00",
  "site": "https://nigelcc-bit.github.io/octopus-brain/",
  "failed_sources": ["btc_usd"],
  "stale_sources": [],
  "failed_charts": [],
  "counts": {"indicators": 9, "hypotheses": 3, "charts": 5},
  "config_warnings": 0
}
```

- `failed_sources`: the fetch failed this run. The last good data is kept and the indicator is marked stale.
- `stale_sources`: the fetch worked, but the last observation is older than the indicator's `max_age_days`.

## `api/hypotheses.json`

```json
{
  "schema_version": 1,
  "run_time": "...",
  "hypotheses": [
    {
      "id": "S4-T1",
      "claim": "Breakevens are not driving the 10y higher: T10YIE stays below 2.49% while DGS10 rises",
      "status": "intact",
      "since": "2026-11-23",
      "streak": 0,
      "persistence_sessions": 5,
      "last_evaluated": "2026-11-27",
      "last_value": 2.15,
      "frozen_status": null,
      "last_good_status": null,
      "message": "",
      "cadence": "daily",
      "test": "breakeven_rising_with_yield",
      "params": {"level": 2.49, "rising_lookback": 5},
      "threshold_direction": "breach_if_true",
      "indicators": ["t10yie", "dgs10"],
      "frozen_commit": "596af1d",
      "frozen_date": "2026-11-20",
      "evaluate_from": null,
      "pre_registered": false,
      "review_by": "2027-03-31",
      "study_repo": "useless-data",
      "study_path": "studies/11-2026-fed-path-vs-term-premium",
      "study_url": "https://github.com/nigelcc-bit/useless-data/tree/main/studies/11-2026-fed-path-vs-term-premium",
      "charts": ["s4-t1-breakeven"]
    }
  ]
}
```

`status` takes one of these values:

| status | meaning |
|---|---|
| `pending` | No evaluation yet, because it is before `evaluate_from` or there is no session after the freeze. |
| `intact` | The latest evaluation is not a breach. |
| `weakening` | The latest evaluation is a breach, but fewer than `persistence_sessions` breaches in a row. `streak` gives the count. |
| `killed` | The breach held for `persistence_sessions` consecutive evaluations. This is terminal. |
| `expired` | `review_by` has passed. `frozen_status` holds the status at expiry. |
| `error` | The latest evaluation failed because data is missing or stale. `last_good_status` holds the previous status, and `message` says why. |

`pre_registered` is false for monitoring triggers written after the study results (shown as a "post-hoc trigger" badge). `since` is the date the status last changed. `last_value` is the rule's headline number: the breakeven for S4-T1, the smallest margin above the thresholds for S4-T2, and the 2027 year-to-date R² for S4-T3 (null until 20 daily changes exist).

## `api/indicators/latest.json`

```json
{
  "schema_version": 1,
  "run_time": "...",
  "indicators": [
    {"id": "dgs10", "name": "10-Year Treasury Constant Maturity Rate", "value": 4.94,
     "date": "2026-11-27", "units": "percent", "frequency": "daily", "source": "fred",
     "source_id": "DGS10", "tier": 1, "status": "ok", "stale": false, "age_days": 4,
     "error": null}
  ]
}
```

- `status` is one of `ok`, `stale`, `failed` or `empty`.
- `stale` is true whenever `status` is not `ok`.

## `api/changes/today.json`

This file lists what changed in this run, compared with the previous run. It is empty on a quiet day.

```json
{
  "schema_version": 1,
  "run_time": "...",
  "changes": [
    {"type": "status_transition", "id": "S4-T1", "from": "intact", "to": "weakening",
     "on": "2026-12-03", "message": "breach 1/5 consecutive evaluations"},
    {"type": "new_extreme", "id": "acm_tp10", "kind": "new_high", "window": "52w",
     "date": "2026-12-03", "value": 1.05, "previous_extreme": 1.01, "history_start": "2025-12-01"},
    {"type": "source_failed", "id": "btc_usd", "error": "GET https://mempool.space/api/v1/historical-price failed: HTTP 503"},
    {"type": "source_stale", "id": "kw_tp10", "error": "last observation 2026-11-20 is 22 days old (limit 21)"},
    {"type": "jump_flagged", "id": "btc_fee_p50", "date": "2026-12-03", "value": 40.0, "change": 37.0, "sigmas": 11.2}
  ]
}
```

| type | when |
|---|---|
| `status_transition` | A public hypothesis changed status in this run. |
| `new_extreme` | An observation added in this run beat the high or low of all stored history (`window: all_history`) or of the prior 252 observations (`52w`). Only the wider window is reported. |
| `source_failed` | The fetch failed. Old data is kept. |
| `source_stale` | The fetch worked, but the data is older than `max_age_days`. |
| `jump_flagged` | An observation added in this run moved more than `jump_sigmas` rolling standard deviations. It is flagged, not dropped. |

## Example: a Discord bot summary

```python
import requests

BASE = "https://nigelcc-bit.github.io/octopus-brain/api/"
changes = requests.get(BASE + "changes/today.json", timeout=10).json()["changes"]
for c in changes:
    if c["type"] == "status_transition":
        print(f"{c['id']}: {c['from']} -> {c['to']} ({c['on']})")
```
