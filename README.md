# octopus-brain

Octopus Brain is a monitoring layer over three research repos (`useless-data`, `fed-watchers`, `cipher-lab`). Every day it pulls fresh data, re-tests each frozen hypothesis out of sample, and publishes charts, statuses and JSON.

- Data model: `octopus/schema.py` (Indicator, Hypothesis, Chart, Observation)
- Status rules: `octopus/status.py`
- Config: `config/`
- Decisions log: `DECISIONS.md`
- Data sources: `sources/README.md`
- Research repo contract: `docs/EXPORT_CONTRACT.md`

```bash
pip install -e '.[dev]'
python -m octopus.cli validate
pytest -q
```
