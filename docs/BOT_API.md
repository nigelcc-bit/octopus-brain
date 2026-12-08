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
  "config_warnings": 0,
  "exports": {"useless-data": {"checked_out": true, "indicators": 0, "hypotheses": 3, "errors": 0}},
  "config_errors": []
}
```

- `failed_sources`: the fetch failed this run. The last good data is kept and the indicator is marked stale.
- `stale_sources`: the fetch worked, but the last observation is older than the indicator's `max_age_days`.
- `config_warnings`: the number of config warnings, such as an export overriding a seed, or a research-repo checkout that failed.
- `exports`: what was loaded from each research repo's `exports/` folder. `checked_out: false` means the read-only checkout failed. `errors` counts that repo's skipped files.
- `config_errors`: research-repo export files that were skipped this run, as `{"repo", "path", "error"}`. Example: `{"repo": "useless-data", "path": "exports/hypotheses/S4-T9.yaml", "error": "persistence_sessions: Field required"}`. Config objects that could not be built because an export failed are listed with `"repo": "octopus-brain"` and an error starting `skipped:`. Entries about vault objects are never listed here.

**Schedule.** Runs start at 22:30 UTC Mon-Fri, with backups at 02:30 and 06:30 UTC Tue-Sat, because GitHub's scheduler can start runs hours late. All three belong to the same US **session** (UTC minus 8 h). A backup run that finds no new data changes nothing except `run_time`.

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
      "charts": ["s4-t1-breakeven"],
      "distance": {
        "as_of": "2026-11-30",
        "trigger_requires": "all",
        "inverted": false,
        "terms": [
          {"label": "T10YIE", "indicator": "t10yie", "units": "percent", "value": 2.15,
           "as_of": "2026-11-30", "threshold": 2.49, "trigger_if": ">=",
           "gap": -0.34, "gap_bp": -34.0, "triggered": false, "gauge_span": 1.0, "note": ""},
          {"label": "DGS10 vs 5 sessions earlier", "indicator": "dgs10", "units": "percent",
           "value": 4.94, "as_of": "2026-11-27", "threshold": 5.04, "trigger_if": ">",
           "gap": -0.10, "gap_bp": -10.0, "triggered": false, "gauge_span": 0.25,
           "note": "rising = above its level 5 sessions earlier"}
        ]
      }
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

### `distance`: how far each input is from its trigger

`distance` is present for **every** hypothesis, including `pending` ones. It is computed from the latest available data on each run and describes that data; it is not an evaluation. Status still comes only from evaluations at the hypothesis's cadence.

| field | meaning |
|---|---|
| `as_of` | latest `as_of` among the terms |
| `trigger_requires` | `"all"`: the rule triggers only when every term triggers on the same session |
| `inverted` | true for `breach_if_false` hypotheses (the breach is the rule *not* holding) |
| `terms[].label` | short display label |
| `terms[].indicator` | input indicator id, or null for a derived rule quantity (e.g. R²) |
| `terms[].units` | units of `value`, `threshold` and `gap` |
| `terms[].value` | latest value: each input's **own** latest observation (inputs can lag differently). Null if unavailable or in warm-up. |
| `terms[].threshold` | trigger level. For "rising" terms, it is the input's value `rising_lookback` sessions earlier. |
| `terms[].trigger_if` | `>=`, `>` or `<`: the comparison of `value` with `threshold` that triggers |
| `terms[].gap` | `value - threshold`, raw and unrounded. The sign is relative to the threshold, so read it with `trigger_if`. |
| `terms[].gap_bp` | `gap × 100` when `units` is `percent` or `percentage points`, else null |
| `terms[].triggered` | whether this term's own comparison holds now (null if not computable) |
| `terms[].gauge_span` | the site gauge's half-width, in `units` |
| `terms[].note` | context, e.g. `"warm-up: 4/20 daily changes since 2027-01-01"` |

## `api/indicators/latest.json`

```json
{
  "schema_version": 1,
  "run_time": "...",
  "indicators": [
    {"id": "dgs10", "name": "10-Year Treasury Constant Maturity Rate", "value": 4.94,
     "date": "2026-11-27", "units": "percent", "frequency": "daily", "source": "fred",
     "source_id": "DGS10", "tier": 1, "status": "ok", "stale": false, "age_days": 4,
     "error": null, "change_1w": 0.02, "change_1w_from": "2026-11-20",
     "change_1m": -0.05, "change_1m_from": "2026-10-27", "percentile_full": 91.2,
     "history_start": "1962-01-02", "decimals": 2}
  ]
}
```

- `change_1w` and `change_1m` are the latest value minus the last observation on or before (latest date minus 1 week or 1 calendar month). They are raw, in the indicator's units. `*_from` gives the reference date. Null if history is too short.
- `percentile_full` is the share (0 to 100) of all stored observations that are <= the latest value, since `history_start`. Stored history can be shorter than the provider's full history.
- `decimals` is the display precision the site uses. Values in the JSON are never rounded.

- `status` is one of `ok`, `stale`, `failed` or `empty`.
- `stale` is true whenever `status` is not `ok`.

## `api/changes/today.json`

Schema **v2**. This file lists every change reported during the current **session** (UTC minus 8 h; see the schedule note above), by any run of that session. It starts empty for each new session. Later runs of the same session add only changes not already listed. Each item carries `first_seen_run`, the run that first reported it, and the top-level `run_time` is the last run that added an item. A rerun that finds nothing new leaves the file byte-identical. To post each change once, act on items whose `first_seen_run` you have not seen before.

```json
{
  "schema_version": 2,
  "session": "2026-12-03",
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

Each item above also carries `"first_seen_run": "<run_time of the run that first reported it>"`.

| type | when |
|---|---|
| `status_transition` | A public hypothesis changed status in this run. |
| `new_extreme` | An observation added in this run beat the high or low of all stored history (`window: all_history`) or of the prior 252 observations (`52w`). Only the wider window is reported. |
| `source_failed` | The fetch failed. Old data is kept. |
| `source_stale` | The fetch worked, but the data is older than `max_age_days`. |
| `jump_flagged` | An observation added in this run moved more than `jump_sigmas` rolling standard deviations. It is flagged, not dropped. |
| `config_error` | A research-repo export file (or a config object that depends on one) was skipped. Fields: `repo`, `path`, `error`. Same content as `meta.config_errors`. |

## Example: a Discord bot summary

```python
import requests

BASE = "https://nigelcc-bit.github.io/octopus-brain/api/"
changes = requests.get(BASE + "changes/today.json", timeout=10).json()["changes"]
seen_runs = set()  # persist this between polls
for c in changes:
    if c["first_seen_run"] in seen_runs:
        continue
    if c["type"] == "status_transition":
        print(f"{c['id']}: {c['from']} -> {c['to']} ({c['on']})")
```
