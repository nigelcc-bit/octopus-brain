import json

import requests

from octopus.notify import post_summary, summary_text

META = {
    "run_time": "2026-12-01T22:30:00+00:00",
    "failed_sources": ["btc_usd"],
    "stale_sources": [],
    "site": "https://example.test/",
}
CHANGES = {
    "changes": [
        {
            "type": "status_transition",
            "id": "S4-T1",
            "from": "intact",
            "to": "weakening",
            "on": "2026-12-01",
            "message": "",
        },
        {"type": "source_failed", "id": "btc_usd", "error": "HTTP 503"},
        {
            "type": "new_extreme",
            "id": "acm_tp10",
            "kind": "new_high",
            "window": "52w",
            "date": "2026-12-01",
            "value": 1.05,
            "previous_extreme": 1.0,
            "history_start": "x",
        },
    ]
}


def write(tmp_path, meta=META, changes=CHANGES):
    (tmp_path / "changes").mkdir(parents=True, exist_ok=True)
    (tmp_path / "meta.json").write_text(json.dumps(meta))
    (tmp_path / "changes/today.json").write_text(json.dumps(changes))
    return tmp_path


def test_summary_text():
    t = summary_text(META, CHANGES, "https://example.test/")
    assert "S4-T1: intact -> **weakening** (2026-12-01)" in t
    assert "source failed: btc_usd" in t and "acm_tp10: new high (52w) 1.05" in t
    assert summary_text({"failed_sources": [], "stale_sources": []}, {"changes": []}, "") is None


def test_summary_truncated():
    many = {"changes": [{"type": "source_failed", "id": f"x{i}"} for i in range(500)]}
    t = summary_text(META, many, "https://example.test/")
    assert len(t) <= 2000 and "truncated" in t


def test_skips_quietly_without_webhook(tmp_path, monkeypatch):
    monkeypatch.delenv("DISCORD_WEBHOOK_URL", raising=False)
    assert post_summary(tmp_path) == "skipped: no webhook configured"


def test_posts_and_never_leaks_url(tmp_path, monkeypatch):
    secret = "https://discord.test/api/webhooks/123/SECRET"
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", secret)
    sent = {}

    class Sess:
        def post(self, url, json=None, timeout=None):
            sent.update(url=url, json=json)

            class R:
                status_code = 204

            return R()

    assert post_summary(write(tmp_path), session=Sess()) == "posted"
    assert sent["url"] == secret and "weakening" in sent["json"]["content"]

    class Fail:
        def post(self, url, **k):
            raise requests.ConnectionError(url)

    out = post_summary(tmp_path, session=Fail())
    assert out == "failed: ConnectionError" and "SECRET" not in out
