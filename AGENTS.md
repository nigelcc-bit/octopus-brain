# AGENTS.md: octopus-brain

A daily, out-of-sample monitor for research claims. Studies are frozen in the research repos; Octopus Brain pulls fresh data every weekday, re-tests each claim against its kill conditions and publishes the result to a public site and a JSON API for bots.

## Where this repo sits

This repo holds the **[ATLAS.md](ATLAS.md)**: the map of every repo in the stack. Read it first.

- **Reads from (never writes):** [useless-data](https://github.com/nigelcc-bit/useless-data), [fed-watchers](https://github.com/nigelcc-bit/fed-watchers), [cipher-lab](https://github.com/nigelcc-bit/cipher-lab), via their `exports/` and `FINDINGS.md` (contract: `docs/EXPORT_CONTRACT.md`).
- **Writes to:** the private octopus-vault (licensed data, manual observations) and the `data` branch here (public outputs).
- **Read by:** Nigel's bots, through `api/*.json` only (`docs/BOT_API.md`).

## Start here

1. `README.md`: how it works, the live site and the bot API.
2. `docs/OPERATIONS.md`: secrets, the daily workflow, manual observations.
3. `DECISIONS.md`: why things are built the way they are.

## Layout

| Path | What |
|---|---|
| `octopus/` | The Python package: fetchers, evaluate, distance-to-trigger, render, publish |
| `config/hypotheses/`, `config/indicators/`, `config/charts/` | What is monitored |
| `site/` | Static site assets (GitHub Pages) |
| `docs/` | `BOT_API.md`, `EXPORT_CONTRACT.md`, `OPERATIONS.md` |
| `.github/workflows/` | `ci.yml`, `daily.yml` (weekday schedule; merging to main does not deploy) |


## Rules for agents

- Work on a branch and open a PR. Never push to `main`. Merge with a merge commit, not squash.
- This repo is **public**: no secrets, API keys, licensed raw data (Financial Datasets, FactSet, Bloomberg) or private-repo contents.
- Never invent numbers. Every number in a finding is copied from its source file.
- Style: verdict first, numbers in bold, no em dashes, no emojis.
- Data flows one way: never edit the research repos from here.
