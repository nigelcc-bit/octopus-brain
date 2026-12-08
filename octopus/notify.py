"""Optional Discord summary via an incoming webhook.

Reads DISCORD_WEBHOOK_URL from the environment; if it is unset or empty, does
nothing (quietly). The URL is a secret: it is never printed or logged, and
errors mention only the HTTP status.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import requests

MAX_LEN = 1900  # Discord content limit is 2000 characters


def summary_text(meta: dict[str, Any], changes: dict[str, Any], site: str) -> str | None:
    # Only changes first reported by this run: a backup run in the same session
    # must not re-post what the primary run already posted.
    items = [
        c
        for c in changes.get("changes", [])
        if c.get("first_seen_run", meta.get("run_time")) == meta.get("run_time")
    ]
    if not items:
        return None
    lines = [f"**Octopus Brain** run {meta.get('run_time', '')}"]
    for c in items:
        t = c["type"]
        if t == "status_transition":
            lines.append(f"- {c['id']}: {c['from']} -> **{c['to']}** ({c['on']})")
        elif t == "new_extreme":
            w = "all stored history" if c["window"] == "all_history" else "52w"
            lines.append(f"- {c['id']}: {c['kind'].replace('_', ' ')} ({w}) {c['value']:g}")
        elif t == "source_failed":
            lines.append(f"- source failed: {c['id']}")
        elif t == "source_stale":
            lines.append(f"- source stale: {c['id']}")
        elif t == "jump_flagged":
            lines.append(f"- jump flagged: {c['id']} {c['date']} ({c['sigmas']} sd)")
        elif t == "config_error":
            lines.append(f"- config error (skipped): {c['repo']} {c['path']}: {c['error']}")
    lines.append(site)
    text = "\n".join(lines)
    if len(text) > MAX_LEN:
        text = text[: MAX_LEN - 20].rsplit("\n", 1)[0] + "\n- ...(truncated)\n" + site
    return text


def post_summary(api_dir: Path, session: Any = requests) -> str:
    url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if not url:
        return "skipped: no webhook configured"
    meta = json.loads((api_dir / "meta.json").read_text())
    changes = json.loads((api_dir / "changes" / "today.json").read_text())
    text = summary_text(meta, changes, meta.get("site", ""))
    if text is None:
        return "skipped: nothing to report"
    try:
        r = session.post(url, json={"content": text}, timeout=20)
    except requests.RequestException as e:
        return f"failed: {type(e).__name__}"
    if r.status_code >= 300:
        return f"failed: HTTP {r.status_code}"
    return "posted"
