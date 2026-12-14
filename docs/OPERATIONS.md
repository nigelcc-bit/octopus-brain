# Operations

## One-time setup

1. **Secrets** on `octopus-brain` (Settings > Secrets and variables > Actions):

   | secret | purpose | required |
   |---|---|---|
   | `FRED_API_KEY` | FRED API | yes |
   | `MASSIVE_API_KEY` | Massive (vault-only data) | no; without it `spx_massive` shows `failed` |
   | `VAULT_TOKEN` | fine-grained PAT with **contents read/write on `octopus-vault` only** | yes |
   | `RESEARCH_READ_TOKEN` | fine-grained PAT with **contents read-only** on useless-data, fed-watchers and cipher-lab | no in v1, since no exports exist yet |
   | `DISCORD_WEBHOOK_URL` | posts a short summary after each run | no; skipped quietly if absent |

2. **`octopus-vault` must have at least one commit** (for example, a README). `actions/checkout` cannot check out an empty repository.
3. **Pages:** Settings > Pages > Source = **GitHub Actions**. The `deploy` job uses the `github-pages` environment.
4. Trigger the first run by hand: Actions > daily > Run workflow. This first run is also the first live call of the FRED and Massive APIs; check its log and `api/meta.json`.

## The daily job (`.github/workflows/daily.yml`)

The job runs at 22:30 UTC Mon-Fri, with backups at 02:30 and 06:30 UTC Tue-Sat, because GitHub's scheduler has started runs 5 to 23 hours late. It can also be started with `workflow_dispatch`. Runs never overlap (`concurrency: daily`). All three scheduled runs belong to the same US session (UTC minus 8 h) and are idempotent: a backup that finds no new data changes nothing except `run_time`, and posts nothing to Discord.

1. Check out `main` (code), the `data` branch into `out/public`, `octopus-vault` into `vault/`, and the research repos' `exports/` folders (read-only; failures are non-fatal).
2. `octopus run`: fetch, validate, derive, evaluate at each hypothesis's cadence, render, write the API, write the vault report.
3. `octopus site`: build `site/dist` from the public tree.
4. `octopus check-public`: fail the job if any vault id or licensed source appears in `out/public` or `site/dist`.
5. Push `out/public` to the `data` branch. Chart PNGs are excluded; they ship with Pages.
6. Push `vault/data` and `vault/reports` to `octopus-vault`.
7. Upload the Pages artifact, then deploy it.
8. Discord summary, if configured.

A failed source never fails the job. The indicator is marked `failed`, its last good data is kept, dependent hypotheses show `error`, and the failure is listed in `api/meta.json` and `api/changes/today.json`. The job fails only on a crash or a public-tree leak.

## Run locally

```bash
pip install -e '.[dev]'
export FRED_API_KEY=...   # optional; never commit it
python -m octopus.cli validate
python -m octopus.cli run  --public-root out/public --vault-root out/vault/data
python -m octopus.cli site --public-root out/public --dist site/dist
python -m octopus.cli check-public out/public site/dist
pytest -q
```

`out/` is gitignored. Use `--today YYYY-MM-DD` to replay a date.

Hypotheses come from the research repos' exports, so point every command at them. Use a local checkout of each research repo, or the fixture copy:

```bash
export OCTOPUS_EXPORTS=useless-data=tests/fixtures/exports/useless-data
```

You can also pass `--export repo=path`, repeated, to any command. Without exports, `validate` fails, because charts reference S4-T1, S4-T2 and S4-T3.

## Add an indicator

1. Read the provider's docs and record the endpoint, docs URL and licence in `sources/README.md`.
2. Add `config/indicators/<id>.yaml`:

   ```yaml
   id: ig_oas
   name: ...
   source: fred            # fred | nyfed_acm | massive | crypto_public | derived | manual
   source_id: ...          # required unless derived or manual
   tier: 1                 # 1 automated public, 2 derived proxy, 3 manual
   visibility: public      # MUST be vault for licensed data, tier 3, or any "Pre-Approval Required" FRED series
   frequency: daily
   units: percent
   max_age_days: 7         # optional; default by frequency
   notes: "licence, history limits, sign convention"
   ```

3. **Check the FRED copyright label** on the series page. If it says "Pre-Approval Required", set `visibility: vault`.
4. For a derived series, set `source: derived`, `tier: 2`, `derived_from: [a, b]` and `derive_fn: <function in octopus/derive.py>`.
5. Run `python -m octopus.cli validate` and `pytest -q`.

## Add a hypothesis

The preferred route is an export in the research repo (`docs/EXPORT_CONTRACT.md`). For a seed copy, add `config/hypotheses/<id>.yaml`.

- `test` must name a function in `octopus/tests_registry.py`. A new rule needs a function and a hand-checked test in `tests/test_tests_registry.py`.
- **Never edit a frozen hypothesis.** Add a new id instead.
- Only sessions after `frozen_date` are evaluated. Each one is evaluated once, at the hypothesis's `cadence`.

## Add a chart

Add `config/charts/<id>.yaml` with one of four templates: `analogue_overlay`, `spread_threshold`, `level_percentile` or `checklist_scorecard`. Each template module documents its params.

- `analogue_overlay` requires `notes` (say how and when the analogue was chosen).
- `checklist_scorecard` signals must exist in `octopus/signals.py`. Its caption ("signals chosen after the fact; n small") is fixed.
- A public chart may use only public indicators and hypotheses; the loader rejects anything else.

## Add an observation (tier 3, private)

In `octopus-vault`, add:

```
observations/YYYY/MM/<id>/image.png
observations/YYYY/MM/<id>/meta.yaml
```

```yaml
id: 2026-12-01-gs-ls-net-leverage     # must equal the folder name
source: "Prime broker (screenshot)"
as_of: 2026-11-27
title: Fundamental L/S net leverage (beta adjusted)
values: {last: 48, unit: "% of fund equity", prior_lows: [49, 49]}
relates_to: [S4-T1]
note: "Near the 2022 and 2025 lows."
```

Observations from the last 30 days appear in `octopus-vault/monitor/latest.md` after the next run. Validation problems are listed at the bottom of the report. Observations never go to `octopus-brain`.

## The private vault layout

| path in octopus-vault | owner | the job |
|---|---|---|
| `data/` | octopus-brain | writes: series, status, meta, chart data |
| `monitor/latest.md`, `monitor/charts/` | octopus-brain | rewrites on every run |
| `observations/` | you | reads |
| `reports/` | you | **reads only**: never writes, moves or deletes anything under it |

The daily job stages `git add -A data monitor` and nothing else. Before 2026-12-12 the job wrote `reports/latest.md` and `reports/charts/`. Those files are now stale, and the job will not delete them because `reports/` is human-owned. Delete them by hand once `monitor/` is populated.

## Research calls (octopus-vault/reports/)

The monitor's "Research calls" section reads every `reports/<slug>/report.yaml`; the schema and filing rules are in `octopus-vault/reports/FILING_GUIDE.md`. There are two kinds of filing:
- **Full report**, `YYYY-MM-<slug>/`: `report.yaml` is required. A full-report folder without one is listed under "Report file problems".
- **Quick lookup**, `YYYY-MM-DD-ql-<slug>/`: `report.yaml` is only present if the note makes a call. It may be minimal (`id`, `title`, `issued`, `current_version`, `calls`). A quick lookup without `report.yaml` is ignored.

Each report is labelled "full report" or "quick lookup" in the monitor.
- id and claim
- status
- `resolve_by`, marked "(inferred)" when `resolve_by_source: inferred`
- evidence level
- days to `resolve_by`

It then lists the catalysts dated from today through today + 14 days, with the calls each one tests.

**Resolving a call.** Add `reports/<slug>/resolutions/<call-id>.yaml`:

```yaml
date: 2027-02-03
outcome: resolved_right      # holding | broken | resolved_right | resolved_wrong
source: "Company 10-K, p. 41"
note: "Guide came in below the break level."
```

- **Status shown:** the resolution's `outcome` if a resolution file exists, otherwise `status` from report.yaml.
- **Overdue:** a call is shown as **overdue** once `resolve_by` has passed, it has no resolution file, and its report.yaml status is not already final (`broken`, `resolved_right`, `resolved_wrong` or `unresolvable`).
- **Holding:** a `holding` resolution stops a call from being overdue. Update the file when the call is finally scored.
- **Invalid files:** a report or resolution that fails validation is skipped and listed under "Report file problems" in the monitor. The run continues.
- **Extra fields:** top-level report.yaml fields that are not in the FILING_GUIDE.md schema are kept and listed.

**Privacy.** None of this is published. Report ids and call ids are added to `check-public`. Any public file (JSON, CSV, HTML, Markdown and other text) that contains one fails the job.

## When a source breaks

1. Find the failing source in `api/meta.json` (`failed_sources`) or the run log. Error messages name the URL without its query string, so keys never appear.
2. Read the provider's docs again: endpoints, field names and file layouts change. Update the fetcher, `sources/README.md` and a fixture, then add a test.
3. While it is broken: the indicator keeps its last good data and is flagged STALE on the site, and hypotheses that use it show `error`, not their old status. Nothing needs to be done for the job to keep running.
4. Common cases:
   - **FRED 400:** bad or expired key, or a series id that was renamed.
   - **The NY Fed ACM file moved:** find the new link in the Downloads menu at https://www.newyorkfed.org/research/data_indicators/term-premia-tabs.
   - **ICE BofA or S&P history shrank on FRED:** expected. The vault keeps everything already fetched.
   - **Stale but not failed:** the provider has not published. If the lag is structural, raise `max_age_days`.

## Research exports not loading

`api/meta.json` shows what was loaded from each research repo:

```json
"exports": {"useless-data": {"checked_out": true, "indicators": 0, "hypotheses": 3}}
```

`checked_out: false` (plus a config warning) means the read-only checkout failed. The usual cause is a missing or expired `RESEARCH_READ_TOKEN`; the run log shows `Input required and not supplied: token`. The checkout steps use `continue-on-error`, so the job stays green. Check `meta.json`, not the job colour.

**An export file fails validation.** It is skipped and the run continues. Each skipped file appears in `api/meta.json` under `config_errors` (repo, path, error), in the Discord summary (once per session), and in the vault report. Charts or other config objects that depended on it are skipped too, listed with `repo: octopus-brain`. Fix the file in the research repo.

To retire a seed in `config/hypotheses/` once its research repo exports it:

1. Confirm a run shows `checked_out: true` and the expected hypothesis count for that repo, plus one "export wins" config warning per seeded id.
2. Delete the seed files.
3. The next run should show `config_warnings: 0` with the same hypothesis ids.

Don't delete a seed while its export isn't loading: charts that reference the hypothesis make config validation fail.

## Licensing guard

`octopus/publish.py` scans the public tree and the built site before anything is pushed. `tests/test_visibility.py` fails if a vault indicator could land in the public tree, or if any licensed fixture (SP500, BAMLH0A0HYM2) is committed. Never commit licensed or tier 3 content to this repo, including in its history.
