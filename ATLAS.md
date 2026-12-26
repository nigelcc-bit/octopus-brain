# ATLAS: Nigel's research stack

One map of every repo in `github.com/nigelcc-bit`, how they connect, and where to start reading. **AI agents (Claude, Grok, Claude Code): read this first, then the target repo's `AGENTS.md`.**

Last updated: 2026-12-26. Nothing here is a trading recommendation.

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
| octopus-village | **private** | The Octopus Lab game: a pixel village where each character is a research desk you can chat with, plus two Mac apps | not accessible |
| bot-digests | **private** | Meant for the Grok team's daily digests and edit ledger. Empty so far | not accessible |
| Grok bots | not a repo | A separate bot team in the Grok app (Iris, the Fed watcher, plus a drafted roster). Reads the public findings and the Octopus Brain API; writes nothing | roster in `octopus-evolve/bots/README.md` |

Private repos are listed so their names make sense when other repos mention them. Their contents are never copied into public repos.

## Departments

Nigel runs the work as departments, each a separate Claude project. This table says who owns what; it is not a list of repo permissions. Approved by Nigel on 2026-12-26.

| Department | Owns | Main repos |
|---|---|---|
| Octopus Brain | Runs big projects across departments, weekly status | octopus-brain |
| Fedwatchers | The Fed, inflation, jobs, yields | fed-watchers |
| Stocks Society | Stock research, risk limits, market monitoring | reads only |
| Octopus Banker | Deals, how companies are funded and controlled, training | none |
| Cipher Labs | Cryptography labs and tools (inferred from the repo) | cipher-lab |
| Superquant | Verdicts on new studies | useless-data, fed-watchers |
| Research Report Labs | Reports, the research rulebook, rechecks of older findings | octopus-vault, plus rechecks in useless-data and fed-watchers |
| Octopus Labs | Skills, prompts and agents, including the Discord bots, octopus-trades code and bot-digests | llm-skills, octopus-evolve, octopus-village |
| Octopus Defence League | Security of accounts, keys and private data | reviews all, owns none |

- **Single questions go straight to the department that owns the topic.**
- **Big projects start in Octopus Brain.** It writes one brief, gives each useful department one part, and joins the results into one answer.
- **Whoever proposes an idea does not grade it.** If Superquant proposes a signal, Research Report Labs grades it.
- **Only Nigel merges and trades.** Agents write pull requests and advice.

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
public repos + octopus-evolve docs ──> octopus-village (private, copies text to read, never writes back)
Grok bots ··> bot-digests (private, planned: daily digests by pull request)
```

- **Research repos are the source of truth for claims.** Studies are frozen once run; re-runs replace a study's `FINDINGS.md` section.
- **Octopus Brain only reads** research repos (via `exports/` and `FINDINGS.md`) and never edits them. Contract: `octopus-brain/docs/EXPORT_CONTRACT.md`.
- **Bots only read.** Discord bots and Grok bots never write to any repo.

## Toolbox

Outside open-source tools saved in Nigel's offline archive. Each repo's README map shows its tools as yellow pills, by codename only; this table is the key. **None is wired into a repo yet.** Bold means the main fit, plain means an idea or support.

| Codename | Tool | What it does | Saved version | Licence | Could help |
|---|---|---|---|---|---|
| `MCK-101` | [brianlee0113/hire-your-mck](https://github.com/brianlee0113/hire-your-mck) | Consulting-style slide and analysis skill | v1.5.0, `a246c09` | MIT | llm-skills, octopus-vault, useless-data |
| `PFO-102` | [promptfoo/promptfoo](https://github.com/promptfoo/promptfoo) | Tests prompts and agents side by side | 0.128.0, `b6605dd` | MIT | llm-skills, octopus-evolve, weird-discord-bots |
| `INS-103` | [UKGovernmentBEIS/inspect_ai](https://github.com/UKGovernmentBEIS/inspect_ai) | UK AI Security Institute framework for testing models and agents | `72a6aa9` | MIT | **llm-skills**, **octopus-evolve** |
| `LMQ-201` | [ShinMegamiBoson/lookatmyquant](https://github.com/ShinMegamiBoson/lookatmyquant) | Runs large AI models on a local machine | v0.8.12, `7a1942e` | MIT | cipher-lab, llm-skills |
| `MAG-202` | [magnitudedev/magnitude](https://github.com/magnitudedev/magnitude) | Runs large AI models across graphics card, memory and SSD | 0.3.48, `4c7278c` | Apache-2.0 | cipher-lab, llm-skills |
| `WYC-401` | [C2SP/wycheproof](https://github.com/C2SP/wycheproof) | Test vectors for known attacks on cryptography code | `cb2308f` | Apache-2.0 | **cipher-lab**, useless-data |
| `CRN-402` | [anthropics/crypto-notes](https://github.com/anthropics/crypto-notes) | Cryptography notes, test vectors and mutation testing tools | `a9d52cd` | MIT or CC0-1.0 | **cipher-lab** |
| `JKS-501` | [marekjarocinski/jkshocks_update_fed](https://github.com/marekjarocinski/jkshocks_update_fed) | Fed policy surprise series | `f788aef` | none stated | **fed-watchers**, useless-data |
| `PCV-502` | [eslazarev/purged-cross-validation](https://github.com/eslazarev/purged-cross-validation) | Time-series cross-validation and backtest overfitting checks | `374e84d` | MIT | **octopus-trades**, **useless-data** |
| `EDG-503` | [dgunning/edgartools](https://github.com/dgunning/edgartools) | Reads SEC filings, including insider and fund filings | v6.7.0, `ed06deb` | MIT | **octopus-vault**, octopus-fd-cache, octopus-trades, useless-data |
| `MPS-504` | [kw3ku/MPSI](https://github.com/kw3ku/MPSI) | Scores Fed statements and speeches from dovish to hawkish | `5e6e753` | MIT | fed-watchers |

- **Codenames:** three letters plus three digits. The first digit is the archive folder: 1 AI skills and agents, 2 local AI, 3 cybersecurity, 4 cryptography, 5 finance and data, 6 developer tools, 7 other.
- **Scan before use:** `MAG-202` had its files checked against the publisher's hashes, but its code has not been scanned. The rest had a static scan before saving, which is not an audit.
- **`MPS-504`:** do not run it as is. Its pinned packages have known vulnerabilities, and its `app.py` starts a debug server.
- **`JKS-501`:** no licence is stated, so do not copy its files into a public repo without permission.

## Shared conventions

| Thing | Rule |
|---|---|
| Findings | One machine-readable `FINDINGS.md` per research repo, same YAML schema; ids prefixed `ud-` (useless-data), `fw-` (fed-watchers), `cl-` (cipher-lab); validated by `scripts/check_findings.py` |
| Verdicts | HOLDS / supported, WEAK, KILLED, INCONCLUSIVE, prior-only. Killed results are reported as prominently as survivors |
| Pre-registration | Hypothesis, kill rule and tests written and committed before outcomes; useless-data hash-locks them with `scripts/prereg.py` |
| Names and dates | **Final rule, all repos:** studies and reports `YYYY-MM-<slug>`; quick lookups and dated notes `YYYY-MM-DD-<slug>`; dates inside files and machine fields `YYYY-MM-DD`. Five older useless-data studies keep `MM-YYYY-<slug>` (`11-2026-...`) because frozen records cite their paths; never create new ones. Version folders are `vN` (reports) and `versions/vN/` (studies) |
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
