# ATLAS: Nigel's research stack

One map of every repo in `github.com/nigelcc-bit`, how they connect, and where to start reading. **AI agents (Claude, Grok, Claude Code): read this first, then the target repo's `AGENTS.md`.**

Last updated: 2026-12-21. Nothing here is a trading recommendation.

## The repos

| Repo | Visibility | What it is | Start here |
|---|---|---|---|
| [useless-data](https://github.com/nigelcc-bit/useless-data) | public | Pre-registered market studies and quick lookups (equities, AI selloff, positioning, crypto-economics), TradingView indicators | `FINDINGS.md`, then `README.md` study table |
| [fed-watchers](https://github.com/nigelcc-bit/fed-watchers) | public | Fed and macro studies (domestic and international), weekly "data catch" of first prints, revisions and consensus | `FINDINGS.md`, then `README.md` |
| [cipher-lab](https://github.com/nigelcc-bit/cipher-lab) | public | Cryptography learning lab (Labs 0 to 10) and the `cipherlab` Python package that studies import | `README.md` ladder, then `FINDINGS.md` |
| [llm-skills](https://github.com/nigelcc-bit/llm-skills) | public | Reusable Claude skills (`.skill` files) used to run the research | `README.md` |
| [octopus-brain](https://github.com/nigelcc-bit/octopus-brain) | public | Daily out-of-sample monitor: re-tests frozen claims from the research repos on fresh data; live site and bot API | `README.md`, `docs/BOT_API.md` |
| octopus-vault | **private** | Nigel's research reports (issued `vN/` versions), monitor data, permanent archives | not accessible |
| octopus-fd-cache | **private** | Temporary raw Financial Datasets cache (licensed, personal use, deleted after 15 Jan 2027) | not accessible |
| weird-discord-bots | **private** | Project Laplace: Discord character and coaching bots that read the public findings | not accessible |
| octopus-trades | **private** | Advisory-only agents for Nigel's IBKR catalyst swing trades. Agents write tickets; only Nigel decides | not accessible |
| octopus-evolve | **private** | Shared agent-evolution and gating toolkit (Python package `octopus_evolve`): code only, no data; used by weird-discord-bots and octopus-trades. Also holds the Grok bot roster in `bots/` | not accessible |
| Grok bots | not a repo | A separate bot team in the Grok app (Iris, the Fed watcher, plus a drafted roster). Reads the public findings and the Octopus Brain API; writes nothing | roster in `octopus-evolve/bots/README.md` |

Private repos are listed so their names make sense when other repos mention them. Their contents are never copied into public repos.

## How they connect

```
llm-skills (methods) ──> useless-data / fed-watchers / cipher-lab (studies, frozen claims, FINDINGS.md, exports/)
                                        │
                                        ├──> octopus-brain (daily re-test, public site + api/*.json)
                                        │            └──> octopus-vault (private: monitor data, reports)
                                        └──> weird-discord-bots (bots read FINDINGS.md and the Octopus Brain API, never write)
                                        └──> Grok bots (read the same FINDINGS.md and API, never write)
octopus-vault (private reports) ──> octopus-trades (archive lookups, read only; advisory agents)
octopus-evolve (gates) ··> weird-discord-bots, octopus-trades, Grok bot personas (edits kept only if they pass)
octopus-fd-cache (private, licensed raw data) ──> derived results only ──> octopus-vault
```

- **Research repos are the source of truth for claims.** Studies are frozen once run; re-runs replace a study's `FINDINGS.md` section.
- **Octopus Brain only reads** research repos (via `exports/` and `FINDINGS.md`) and never edits them. Contract: `octopus-brain/docs/EXPORT_CONTRACT.md`.
- **Bots only read.** Discord bots and Grok bots never write to any repo.

## Shared conventions

| Thing | Rule |
|---|---|
| Findings | One machine-readable `FINDINGS.md` per research repo, same YAML schema; ids prefixed `ud-` (useless-data), `fw-` (fed-watchers), `cl-` (cipher-lab); validated by `scripts/check_findings.py` |
| Verdicts | HOLDS / supported, WEAK, KILLED, INCONCLUSIVE, prior-only. Killed results are reported as prominently as survivors |
| Pre-registration | Hypothesis, kill rule and tests written and committed before outcomes; useless-data hash-locks them with `scripts/prereg.py` |
| Study folders | **New work: `YYYY-MM-<slug>`** (fed-watchers already does this). Quick lookups: `YYYY-MM-DD-<slug>`. Older useless-data studies use `MM-YYYY-<slug>`; they keep their names so links and pre-registration hashes stay valid |
| Workflow | Branch, PR, merge with a merge commit. Never push to `main` |
| Owners | Bot ids (`fx-115`, `fx-117`), never personal names |
| Style | Verdict first, numbers sourced, no em dashes, no emojis |

## For AI agents

1. **Fastest read of what is known:** the raw `FINDINGS.md` files
   - https://raw.githubusercontent.com/nigelcc-bit/useless-data/main/FINDINGS.md
   - https://raw.githubusercontent.com/nigelcc-bit/fed-watchers/main/FINDINGS.md
   - https://raw.githubusercontent.com/nigelcc-bit/cipher-lab/main/FINDINGS.md
2. **What is happening now:** the Octopus Brain API, https://nigelcc-bit.github.io/octopus-brain/api/hypotheses.json
3. **Detail:** each study's `RESULT.md` / `RESULTS.md`, then `PREREGISTRATION.md`.
4. **Never** treat a finding as advice, invent numbers, or quote a finding without its `run_date` and `valid_until`.
