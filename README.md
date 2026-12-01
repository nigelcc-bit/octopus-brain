# octopus-brain

Octopus Brain is a monitoring layer over three research repos (`useless-data`, `fed-watchers`, `cipher-lab`). Every day it pulls fresh data, re-tests each frozen hypothesis out of sample, and publishes charts, statuses and JSON.

- Data model: `octopus/schema.py` (Indicator, Hypothesis, Chart, Observation)
- Status rules: `octopus/status.py`
- Config: `config/`
- Decisions log: `DECISIONS.md`
- Data sources: `sources/README.md`
- Research repo contract: `docs/EXPORT_CONTRACT.md`
- Bot JSON: `docs/BOT_API.md` (served at https://nigelcc-bit.github.io/octopus-brain/api/)
- Operations, adding things, and what to do when a source breaks: `docs/OPERATIONS.md`

Daily job: `.github/workflows/daily.yml` (weekdays 22:30 UTC). Public processed data lives on the `data` branch; licensed and manual data lives in the private `octopus-vault` repo.

```bash
pip install -e '.[dev]'
python -m octopus.cli validate
pytest -q
```
