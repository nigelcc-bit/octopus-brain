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

The job runs on weekdays at 22:30 UTC and can also be started with `workflow_dispatch`. Runs never overlap (`concurrency: daily`).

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

Observations from the last 30 days appear in `octopus-vault/reports/latest.md` after the next run. Validation problems are listed at the bottom of the report. Observations never go to `octopus-brain`.

## When a source breaks

1. Find the failing source in `api/meta.json` (`failed_sources`) or the run log. Error messages name the URL without its query string, so keys never appear.
2. Read the provider's docs again: endpoints, field names and file layouts change. Update the fetcher, `sources/README.md` and a fixture, then add a test.
3. While it is broken: the indicator keeps its last good data and is flagged STALE on the site, and hypotheses that use it show `error`, not their old status. Nothing needs to be done for the job to keep running.
4. Common cases:
   - **FRED 400:** bad or expired key, or a series id that was renamed.
   - **The NY Fed ACM file moved:** find the new link in the Downloads menu at https://www.newyorkfed.org/research/data_indicators/term-premia-tabs.
   - **ICE BofA or S&P history shrank on FRED:** expected. The vault keeps everything already fetched.
   - **Stale but not failed:** the provider has not published. If the lag is structural, raise `max_age_days`.

## Licensing guard

`octopus/publish.py` scans the public tree and the built site before anything is pushed. `tests/test_visibility.py` fails if a vault indicator could land in the public tree, or if any licensed fixture (SP500, BAMLH0A0HYM2) is committed. Never commit licensed or tier 3 content to this repo, including in its history.
