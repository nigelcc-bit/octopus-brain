"""Static JSON for bots (public data only), written to <public root>/api/.

- api/hypotheses.json         every public hypothesis with its current status
- api/indicators/latest.json  latest value and freshness of every public indicator
- api/changes/today.json      status transitions, new extremes and failed sources
                              since the previous run
- api/meta.json               run time, failed and stale sources, counts

Documented in docs/BOT_API.md. Bump SCHEMA_VERSION on breaking changes.
"""

from __future__ import annotations

import json
from typing import Any

import pandas as pd

from octopus.config import Registry
from octopus.distance import compute_distance
from octopus.publish import write_json
from octopus.schema import Visibility
from octopus.session import session_date
from octopus.store import Store

SCHEMA_VERSION = 1
SITE_URL = "https://nigelcc-bit.github.io/octopus-brain/"
LOOKBACK_52W = 252


def _pub(objs: dict) -> list:
    return [o for o in objs.values() if o.visibility == Visibility.public]


def hypotheses_payload(
    reg: Registry, states: dict, run_time: str, series: dict | None = None
) -> dict[str, Any]:
    charts_by_h: dict[str, list[str]] = {}
    for c in _pub(reg.charts):
        for hid in c.hypotheses:
            charts_by_h.setdefault(hid, []).append(c.id)
    items = []
    for h in sorted(_pub(reg.hypotheses), key=lambda x: x.id):
        st = states.get(h.id)
        d = st.to_dict() if st is not None else {"status": "pending"}
        items.append(
            {
                "id": h.id,
                "claim": h.claim,
                "status": d["status"],
                "since": d.get("since"),
                "streak": d.get("streak", 0),
                "persistence_sessions": h.persistence_sessions,
                "last_evaluated": d.get("last_evaluated"),
                "last_value": d.get("last_value"),
                "frozen_status": d.get("frozen_status"),
                "last_good_status": d.get("last_good_status"),
                "message": d.get("message", ""),
                "cadence": h.cadence.value,
                "test": h.test,
                "params": h.params,
                "threshold_direction": h.threshold_direction,
                "indicators": h.indicators,
                "frozen_commit": h.frozen_commit,
                "frozen_date": h.frozen_date.isoformat(),
                "evaluate_from": h.evaluate_from.isoformat() if h.evaluate_from else None,
                "pre_registered": h.pre_registered,
                "review_by": h.review_by.isoformat(),
                "study_repo": h.study_repo,
                "study_path": h.study_path,
                "study_url": h.study_url,
                "charts": charts_by_h.get(h.id, []),
                "distance": compute_distance(h, series or {}, reg.indicators),
            }
        )
    return {"schema_version": SCHEMA_VERSION, "run_time": run_time, "hypotheses": items}


def change_since(s: pd.Series | None, offset: pd.DateOffset) -> dict[str, Any]:
    """Latest value minus the last observation on or before (latest date - offset)."""
    out: dict[str, Any] = {"change": None, "from_date": None, "from_value": None}
    if s is None:
        return out
    s = s.dropna()
    if len(s) < 2:
        return out
    ref = s[s.index <= s.index[-1] - offset]
    if ref.empty:
        return out
    out.update(
        change=float(s.iloc[-1] - ref.iloc[-1]),
        from_date=ref.index[-1].date().isoformat(),
        from_value=float(ref.iloc[-1]),
    )
    return out


def percentile_full(s: pd.Series | None) -> float | None:
    """Share (0-100) of all stored observations <= the latest value."""
    if s is None or s.dropna().empty:
        return None
    s = s.dropna()
    return float((s <= s.iloc[-1]).mean() * 100.0)


def indicators_payload(
    reg: Registry, runs: dict, run_time: str, series: dict | None = None
) -> dict[str, Any]:
    series = series or {}
    items = []
    for i in sorted(_pub(reg.indicators), key=lambda x: x.id):
        r = runs.get(i.id)
        s = series.get(i.id)
        c1w = change_since(s, pd.DateOffset(weeks=1))
        c1m = change_since(s, pd.DateOffset(months=1))
        items.append(
            {
                "id": i.id,
                "name": i.name,
                "value": r.last_value if r else None,
                "date": r.last_date if r else None,
                "units": i.units,
                "frequency": i.frequency.value,
                "source": i.source.value,
                "source_id": i.source_id,
                "tier": i.tier,
                "status": r.status if r else "missing",
                "stale": (r.status != "ok") if r else True,
                "age_days": r.age_days if r else None,
                "error": r.error if r else "not run",
                "change_1w": c1w["change"],
                "change_1w_from": c1w["from_date"],
                "change_1m": c1m["change"],
                "change_1m_from": c1m["from_date"],
                "percentile_full": percentile_full(s),
                "history_start": None if s is None or s.empty else s.index[0].date().isoformat(),
                "decimals": i.decimals,
            }
        )
    return {"schema_version": SCHEMA_VERSION, "run_time": run_time, "indicators": items}


def new_extremes(s: pd.Series, new_obs: int) -> list[dict[str, Any]]:
    """Highs/lows set by the observations added this run.

    Compared against (a) all stored history before them and (b) the prior
    252 observations. Reports at most one event per kind (the most extreme).
    """
    s = s.dropna()
    if new_obs <= 0 or len(s) <= new_obs:
        return []
    prior, new = s.iloc[:-new_obs], s.iloc[-new_obs:]
    out = []
    for kind, pick, cmp in (("high", new.idxmax(), max), ("low", new.idxmin(), min)):
        v = float(new[pick])
        for window, ref in (("all_history", prior), ("52w", prior.iloc[-LOOKBACK_52W:])):
            ref_v = float(cmp(ref))
            beat = v > ref_v if kind == "high" else v < ref_v
            if beat:
                out.append(
                    {
                        "kind": f"new_{kind}",
                        "window": window,
                        "date": pick.date().isoformat(),
                        "value": v,
                        "previous_extreme": ref_v,
                        "history_start": prior.index[0].date().isoformat()
                        if window == "all_history"
                        else ref.index[0].date().isoformat(),
                    }
                )
                break  # all_history implies 52w; report the wider one only
    return out


def public_config_errors(reg: Registry) -> list[dict[str, Any]]:
    """Export problems safe to publish: entries about vault objects are withheld
    (they appear only in the private vault report)."""
    return [
        {"repo": e["repo"], "path": e["path"], "error": e["error"]}
        for e in reg.config_errors
        if not e.get("vault")
    ]


def changes_payload(
    reg: Registry, runs: dict, series: dict, transitions: list, run_time: str
) -> dict[str, Any]:
    pub_ind = {i.id for i in _pub(reg.indicators)}
    pub_h = {h.id for h in _pub(reg.hypotheses)}
    items: list[dict[str, Any]] = [{"type": "config_error", **e} for e in public_config_errors(reg)]
    for t in transitions:
        if t.hypothesis_id in pub_h:
            items.append(
                {
                    "type": "status_transition",
                    "id": t.hypothesis_id,
                    "from": t.from_status,
                    "to": t.to_status,
                    "on": t.on,
                    "message": t.message,
                }
            )
    for iid in sorted(pub_ind):
        r = runs.get(iid)
        if r is None:
            continue
        if r.status in ("failed", "empty"):
            items.append({"type": "source_failed", "id": iid, "error": r.error})
        elif r.status == "stale":
            items.append({"type": "source_stale", "id": iid, "error": r.error})
        if iid in series and r.new_obs > 0 and r.status != "failed":
            for e in new_extremes(series[iid], r.new_obs):
                items.append({"type": "new_extreme", "id": iid, **e})
        if r.new_since:
            for j in r.jumps:
                if j["date"] >= r.new_since:
                    items.append({"type": "jump_flagged", "id": iid, **j})
    return {"schema_version": SCHEMA_VERSION, "run_time": run_time, "changes": items}


CHANGES_SCHEMA_VERSION = 2


def _change_key(item: dict[str, Any]) -> str:
    return json.dumps(
        {k: v for k, v in item.items() if k != "first_seen_run"}, sort_keys=True, default=str
    )


def merge_changes(
    previous: dict[str, Any] | None, new_items: list[dict[str, Any]], run_time: str
) -> dict[str, Any]:
    """Session-scoped change log for api/changes/today.json.

    All runs of one session (see octopus.session) share one list. A change seen
    again by a later run of the same session is not added twice, and each item
    keeps the ``first_seen_run`` of the run that first reported it. ``run_time``
    is the last run that added an item. So a rerun with nothing new leaves the
    file byte-identical. A new session starts an empty list.
    """
    sess = session_date(run_time).isoformat()
    if previous and previous.get("session") == sess:
        items = [dict(i) for i in previous.get("changes", [])]
        last = previous.get("run_time", run_time)
    else:
        items, last = [], run_time
    seen = {_change_key(i) for i in items}
    for it in new_items:
        k = _change_key(it)
        if k not in seen:
            items.append({**it, "first_seen_run": run_time})
            seen.add(k)
            last = run_time
    return {
        "schema_version": CHANGES_SCHEMA_VERSION,
        "session": sess,
        "run_time": last,
        "changes": items,
    }


def meta_payload(
    reg: Registry, runs: dict, charts: dict, run_time: str, warnings: list[str]
) -> dict[str, Any]:
    pub_ind = {i.id for i in _pub(reg.indicators)}
    pub_c = {c.id for c in _pub(reg.charts)}
    rs = [r for k, r in runs.items() if k in pub_ind]
    return {
        "schema_version": SCHEMA_VERSION,
        "run_time": run_time,
        "site": SITE_URL,
        "failed_sources": sorted(r.id for r in rs if r.status in ("failed", "empty")),
        "stale_sources": sorted(r.id for r in rs if r.status == "stale"),
        "failed_charts": sorted(k for k, v in charts.items() if k in pub_c and v["status"] != "ok"),
        "counts": {
            "indicators": len(pub_ind),
            "hypotheses": len(_pub(reg.hypotheses)),
            "charts": len(pub_c),
        },
        "config_warnings": len(warnings),
        "exports": reg.exports,
        "config_errors": public_config_errors(reg),
    }


def _read_json(p) -> dict[str, Any] | None:
    try:
        return json.loads(p.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def write_api(store: Store, reg: Registry, result: dict[str, Any]) -> dict[str, Any]:
    rt = result["run_time"]
    root = store.public_root / "api"
    payloads = {
        "hypotheses.json": hypotheses_payload(reg, result["states"], rt, result["series"]),
        "indicators/latest.json": indicators_payload(reg, result["runs"], rt, result["series"]),
        "changes/today.json": merge_changes(
            _read_json(root / "changes" / "today.json"),
            changes_payload(reg, result["runs"], result["series"], result["transitions"], rt)[
                "changes"
            ],
            rt,
        ),
        "meta.json": meta_payload(reg, result["runs"], result["charts"], rt, reg.warnings),
    }
    for rel, obj in payloads.items():
        write_json(root / rel, obj)
    return payloads
