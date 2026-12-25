# octopus-brain

> **Part of Nigel's research stack.** Map of every repo: [ATLAS.md](ATLAS.md). AI agents: read [AGENTS.md](AGENTS.md) first.

**A daily, out-of-sample monitor for research claims.** Studies are run and frozen in separate research repos. Octopus Brain pulls fresh market and macro data every weekday, re-tests each frozen claim against its kill condition, and publishes the results as a website, charts and JSON.

- **Live site:** https://nigelcc-bit.github.io/octopus-brain/
- **Bot API:** [`api/hypotheses.json`](https://nigelcc-bit.github.io/octopus-brain/api/hypotheses.json), [`api/indicators/latest.json`](https://nigelcc-bit.github.io/octopus-brain/api/indicators/latest.json), [`api/changes/today.json`](https://nigelcc-bit.github.io/octopus-brain/api/changes/today.json), [`api/meta.json`](https://nigelcc-bit.github.io/octopus-brain/api/meta.json). Field definitions are in [`docs/BOT_API.md`](docs/BOT_API.md).

The research repos record what was claimed. Octopus Brain records what happened next.

---

## Where this fits

Public. Never put licensed, private or raw vendor data here. The full map is in [ATLAS.md](https://github.com/nigelcc-bit/octopus-brain/blob/main/ATLAS.md). This repo is the highlighted box.

```mermaid
flowchart LR
    subgraph M["Methods"]
        SK["llm-skills<br/>methods as skills"]
        EV["octopus-evolve<br/>gates for edits"]
    end
    subgraph R["Research repos (public, frozen claims)"]
        UD["useless-data<br/>studies and lookups"]
        FW["fed-watchers<br/>Fed and macro"]
        CL["cipher-lab<br/>cryptography labs"]
    end
    subgraph P["Private"]
        VA["octopus-vault<br/>private reports"]
        FD["octopus-fd-cache<br/>private raw data"]
        TR["octopus-trades<br/>advisory agents"]
    end
    subgraph B["Readers"]
        OB["octopus-brain<br/>daily monitor and site"]
        DB["weird-discord-bots<br/>Discord bots"]
        GB["Grok bots<br/>Iris and roster"]
    end
    SK --> UD & FW & CL
    UD & FW & CL -- "exports and FINDINGS.md, read only" --> OB
    UD & FW & CL -- "FINDINGS.md raw URLs" --> DB & GB
    OB -- "api JSON" --> DB & GB
    OB --> VA
    FD -- "derived results only" --> VA
    VA -- "archive lookups, read only" --> TR
    EV -. "gates edits" .-> DB & TR & GB
    classDef here fill:#1f6feb,color:#ffffff,stroke:#0b3d91,stroke-width:3px
    class OB here
```

Solid arrows are data flowing one way. Dotted arrows are checks. Grok bots are a separate bot team in the Grok app; their roster is drafted in `octopus-evolve/bots/` and they only read.

No outside tool is saved for this repo. The tools archived for the other repos, with their codenames, are in the [ATLAS toolbox](ATLAS.md#toolbox).

### Who uses this repo

| Who | How |
|---|---|
| Claude Code | Builds the monitor on a branch, opens a PR. |
| Nigel | Reviews and merges with a merge commit. |
| Daily job | Reads the research repos and public data, writes the site, `api/*.json` and the private vault monitor. |
| Grok bots, Discord bots | Read `api/*.json`. Hold no credentials and write nothing. |

### Start here

The live site, then `docs/BOT_API.md` for the JSON the bots read.

## How it works

```mermaid
flowchart LR
    subgraph Research["Research repos (frozen claims)"]
        UD[useless-data]
        FW[fed-watchers]
        CL[cipher-lab]
    end
    subgraph Sources["Data sources"]
        FRED[FRED]
        ACM[NY Fed ACM]
        MEM[mempool.space]
        MAS[Massive]
    end
    UD & FW & CL -- "exports/ (read-only)" --> OB
    FRED & ACM & MEM & MAS --> OB
    OB["octopus-brain<br/>daily job"] --> PUB["data branch + GitHub Pages<br/>(public data only)"]
    OB --> VAULT["octopus-vault<br/>(private: licensed + manual data)"]
    PUB --> BOTS["Discord bots<br/>(read-only)"]
```

Each run does the following:

1. **Fetch:** pulls new observations, re-reading the last 14 days to catch revisions.
2. **Validate:** checks for empty pulls, staleness, and jumps (flagged, never dropped).
3. **Derive:** builds tier 2 series from tier 1 inputs.
4. **Evaluate:** tests each hypothesis, but only on new sessions after its freeze date and only at its own cadence.
5. **Render:** draws the charts.
6. **Publish:** writes the public site and API, and the private vault monitor (`octopus-vault/monitor/latest.md`). The monitor includes the open research calls read from `octopus-vault/reports/`.

Rules that don't bend:

- **Data flows one way.** Octopus Brain reads the research repos and never writes to them.
- **Frozen claims stay frozen.** Status history is append-only, so later data revisions never rewrite a past verdict.
- **Public means public data.** Licensed and manual data only ever goes to the private vault. A `check-public` guard fails the job if any vault content reaches the public tree.
- **Bots only read.** They fetch the published JSON, hold no credentials, and cannot write anywhere.
- **Research reports are human-owned.** The job reads `octopus-vault/reports/` and never writes, moves or deletes anything under it. Its own private output goes to `octopus-vault/monitor/`. Report ids and call ids are private, and `check-public` fails the job if one reaches the public tree.

---

## Hypothesis status

| Status | Meaning |
|---|---|
| `pending` | Not evaluated yet: before `evaluate_from`, or still warming up (e.g. an expanding window below `min_obs`) |
| `intact` | No breach at the latest evaluation |
| `weakening` | A breach has started, but has held for fewer than `persistence_sessions` evaluations in a row |
| `killed` | The breach held for `persistence_sessions` evaluations in a row. Terminal: it stays killed until expiry |
| `expired` | `review_by` has passed. The status is frozen |
| `error` | An input is missing or stale. The last good status is kept separately, and an error is never shown as `intact` |

Two rules keep the monitoring honest. Evaluating only at a hypothesis's own cadence limits the number of looks, and the persistence requirement stops one noisy print from killing a true claim. Triggers written after a study's results were known carry `pre_registered: false`, and the site shows them with a **post-hoc trigger** badge.

---

## Currently monitored

The hypotheses come from `useless-data/exports/`, from Study 4, *Fed path vs term premium*.

| ID | Claim | Breach condition | Review by |
|---|---|---|---|
| S4-T1 | Breakevens are not driving the 10y higher | T10YIE ≥ 2.49% while DGS10 is above its level 5 sessions earlier | 2027-03-31 |
| S4-T2 | No term-premium blowout | ACM TP10 ≥ 1.22% **and** KW TP10 ≥ 1.49% on the same session | 2027-03-31 |
| S4-T3 | The long end stays coupled to the 2y | Expanding R² of daily ΔDGS10 on ΔDGS2 since 2027-01-01 below 0.43 (min 20 obs) | 2027-03-31 |

All three are post-hoc monitoring triggers. The live status for each is on the site.

**Public indicators:** `dgs10`, `dgs2`, `ust_10s2s` (derived), `t10yie`, `acm_tp10`, `kw_tp10`, `nfci`, `btc_usd`, `btc_fee_p50`.

**Vault-only indicators:** `spx` and `hy_oas` (FRED marks both "Copyrighted: Pre-Approval Required"), and `spx_massive`.

---

## Data tiers and visibility

| Tier | What it is | Example |
|---|---|---|
| 1 | Automated pulls from public sources or APIs | FRED, NY Fed ACM, mempool.space |
| 2 | Proxies rebuilt from tier 1 inputs | `ust_10s2s` |
| 3 | Manual observations (screenshot plus metadata) | Bank research charts, terminal screens |

Visibility is enforced in code. The schema requires `visibility: vault` for tier 3 data and for licensed sources (Massive). The config loader rejects any public hypothesis or chart that uses a vault indicator. A test keeps FRED's "Pre-Approval Required" series (SP500, BAMLH0A0HYM2) in the vault. Every source, endpoint and licence note is recorded in [`sources/README.md`](sources/README.md).

---

## Repo layout

```
octopus/              Python package
  schema.py           pydantic models: Indicator, Hypothesis, Chart, Observation
  config.py           loads config/ (fatal) and research exports (non-fatal)
  fetchers/           fred, nyfed_acm, massive, crypto_public
  pipeline.py         incremental fetch, keep-last-good on failure, empty-fetch check
  validate.py         frequency, staleness, jump flags
  derive.py           tier 2 series
  store.py            writes every output under the public or vault root by visibility
  tests_registry.py   hypothesis test functions
  distance.py         distance to trigger for each rule input
  status.py           status state machine
  evaluate.py         cadence-aware, append-only evaluation
  templates/          analogue_overlay, spread_threshold, level_percentile, checklist_scorecard
  render.py           renders every chart; one failure never stops the rest
  site.py, api.py     static site and bot JSON
  fmt.py, svg.py      number formatting and small inline charts for the site
  signals.py          signal rules for checklist_scorecard
  publish.py          public-tree guard
  report.py           private vault monitor (octopus-vault/monitor/latest.md)
  research.py         reads research calls, resolutions and catalysts from octopus-vault/reports/
  session.py          maps a run to its US session (UTC minus 8h)
  notify.py           optional Discord summary
  runner.py           the daily sequence
  cli.py              entry point: python -m octopus.cli
config/
  indicators/         one YAML per series
  charts/             one YAML per chart
  hypotheses/         empty by design: hypotheses come from research-repo exports
site/static/          CSS, PWA manifest, service worker
docs/                 BOT_API.md, EXPORT_CONTRACT.md, OPERATIONS.md
sources/README.md     data sources, endpoints, licences
DECISIONS.md          every build decision, with the reason and the alternative considered
.github/workflows/    ci.yml, daily.yml
```

Branches:
- `main` holds code and config only.
- `data` holds processed public series, status history and the API files. The daily job writes it, so never edit it by hand.

---

## Schedule

`daily.yml` runs at **22:30 UTC Mon-Fri**, with backups at **02:30 and 06:30 UTC Tue-Sat**, because GitHub's scheduler often starts late. All three runs map to the same US session, and reruns are idempotent: a backup that finds nothing new changes only `run_time` and posts nothing. You can also start a run by hand: Actions → daily → Run workflow.

A failed source never fails the job. The indicator is marked `failed`, its last good data is kept, and the failure is listed in `api/meta.json`. A research export that fails validation is skipped and listed under `config_errors`. The job fails only on a crash or a public-tree leak.

---

## Setup

Add these secrets in Settings → Secrets and variables → Actions:

| Secret | Purpose | Required |
|---|---|---|
| `FRED_API_KEY` | FRED API | Yes |
| `VAULT_TOKEN` | Fine-grained PAT: **Contents read/write on `octopus-vault` only** | Yes |
| `RESEARCH_READ_TOKEN` | Fine-grained PAT: **Contents read-only** on the research repos | Yes (hypotheses come from exports) |
| `MASSIVE_API_KEY` | Massive (vault-only data) | No |
| `DISCORD_WEBHOOK_URL` | Short summary after each run | No |

Also:
- `octopus-vault` must exist, be private, and have at least one commit.
- Settings → Pages → Source must be set to **GitHub Actions**.
- Both PATs expire, so put their renewal dates in a calendar.

---

## Run locally

```bash
pip install -e '.[dev]'
export FRED_API_KEY=...                                                  # never commit it
export OCTOPUS_EXPORTS=useless-data=tests/fixtures/exports/useless-data  # or a local checkout
python -m octopus.cli validate
python -m octopus.cli run  --public-root out/public --vault-root out/vault/data
python -m octopus.cli site --public-root out/public --dist site/dist
python -m octopus.cli check-public out/public site/dist
pytest -q
```

To replay a date, use `--today YYYY-MM-DD`. The `out/` folder is gitignored.

---

## Extending it

- **Add a hypothesis:** add it to a research repo's `exports/hypotheses/`, following [`docs/EXPORT_CONTRACT.md`](docs/EXPORT_CONTRACT.md). Never edit a frozen hypothesis. To change a claim, add a new id.
- **Add an indicator, chart or test function:** see [`docs/OPERATIONS.md`](docs/OPERATIONS.md). Read the provider's docs first and record the source in `sources/README.md`. New test functions need a hand-checked test.
- **Add a manual observation:** put a screenshot plus `meta.yaml` in `octopus-vault/observations/YYYY/MM/<id>/`. Observations never appear on the public site.
- **Resolve a research call:** add `octopus-vault/reports/<slug>/resolutions/<call-id>.yaml` with `date`, `outcome` (`holding`, `broken`, `resolved_right` or `resolved_wrong`), `source` and `note`. The job reads it on the next run. Calls past `resolve_by` with no resolution show as **overdue** in the monitor. See [`docs/OPERATIONS.md`](docs/OPERATIONS.md).

---

## Limitations

- **Small samples.** Most triggers resolve on a handful of sessions. A `killed` status says the condition held, not that the original study was wrong in general.
- **Publication lags.** KW publishes about 11 days late, ACM about 6 and NFCI about 11. Hypotheses that join lagged series wait for every input before evaluating, and never forward-fill.
- **Scheduler timing.** Runs can start hours late. The backup crons cover missed runs, not exact timing.
- **No gated web view of the vault yet.** Private panels are read on GitHub through `octopus-vault/monitor/latest.md`.

Data: FRED (Federal Reserve Bank of St. Louis), Federal Reserve Bank of New York (ACM term premium), Federal Reserve Board (Kim-Wright), Federal Reserve Bank of Chicago (NFCI), mempool.space. Each series' licence terms are listed in `sources/README.md`.
