# Research repo export contract

Octopus Brain monitors hypotheses that were frozen in the research repos (`useless-data`, `fed-watchers`, `cipher-lab`). Data flows one way: Octopus Brain reads these repos and never writes to them.

## Layout

Each research repo exposes:

```
exports/
  indicators/<id>.yaml   # optional; series the studies rely on
  hypotheses/<id>.yaml   # one frozen, pre-registered claim per file
```

Each file must validate against the pydantic models in `octopus/schema.py` (`Indicator` and `Hypothesis`). Unknown keys are rejected.

## Load order and conflicts

1. Octopus Brain loads `config/indicators` and `config/hypotheses` from its own repo first.
2. It then loads `exports/` from each research repo, from a read-only checkout made with `RESEARCH_READ_TOKEN`.
3. If an id exists in both, **the export wins** and a warning is logged and shown in the run's `meta.json`.
4. Two files with the same id inside one repo is an error. The second file is skipped.
5. **Exports are non-fatal.** A file that fails validation is skipped, and the rest of the repo's exports still load. The problem is listed in `api/meta.json` under `config_errors` (`repo`, `path`, `error`), in the Discord summary, and in the vault report. Fix the file in the research repo, and the next run picks it up. octopus-brain's own `config/` is still fatal.
6. A repo without `exports/` is skipped. This is the state in v1, where the seeds live in `octopus-brain/config/hypotheses/`.

## Rules for hypotheses

- `frozen_commit` is the commit in the research repo where the claim was pre-registered (7 to 40 hex characters). `frozen_date` is that commit's date.
- **Never edit a frozen hypothesis.** To change a claim, add a new id (for example `S4-T1b`) and leave the old one to run to its `review_by` date.
- `test` must name a function in `octopus/tests_registry.py`. If a new rule is needed, open a PR in `octopus-brain` that adds it, together with a hand-checked test.
- `indicators` must exist, either in `octopus-brain/config/indicators` or in an export.
- `visibility: public` hypotheses may only use public indicators.
- `review_by` is required. After that date the status freezes as `expired`.
- Set `pre_registered: false` when a trigger was written after the study's results were known. It defaults to `true`. Post-hoc triggers get a "post-hoc trigger" badge on the site.

## Example

```yaml
id: S4-T1
study_repo: useless-data
study_path: studies/11-2026-fed-path-vs-term-premium
frozen_commit: 596af1d
frozen_date: 2026-11-20
claim: "Breakevens are not driving the 10y higher: T10YIE stays below 2.49% while DGS10 rises"
indicators: [t10yie, dgs10]
test: breakeven_rising_with_yield
params: {level: 2.49, rising_lookback: 5}
threshold_direction: breach_if_true
persistence_sessions: 5
cadence: daily
review_by: 2027-03-31
visibility: public
pre_registered: false
```

## Copy-paste prompt for each research repo

Run this in a Claude Code session inside `useless-data`, `fed-watchers` or `cipher-lab`:

> Add an `exports/` folder to this repo for Octopus Brain, following https://github.com/nigelcc-bit/octopus-brain/blob/main/docs/EXPORT_CONTRACT.md and the schemas in https://github.com/nigelcc-bit/octopus-brain/blob/main/octopus/schema.py.
> For every study in `studies/` that states monitoring triggers or kill criteria, write one `exports/hypotheses/<id>.yaml` per trigger. Copy the claim wording exactly from the study's NOTE. Set `frozen_commit` and `frozen_date` to the commit where the study's claims were first committed (use `git log --follow` on the NOTE), not today's commit. Use only test names that exist in octopus-brain's `octopus/tests_registry.py`. If a trigger needs a test that does not exist, list it in `exports/TODO.md` instead of inventing one.
> Write `exports/indicators/<id>.yaml` only for series not already in octopus-brain's `config/indicators/`.
> Do not modify any existing study files. Open a PR listing each exported id and the NOTE line it came from.
