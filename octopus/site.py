"""Static site build (vanilla HTML/CSS/JS, no framework).

Input: the public output tree only (api/, charts/, meta/). It never reads the
vault root. Output: a directory ready for GitHub Pages:

  index.html                 hypothesis cards (status, distance to trigger, study link),
                             chart thumbnails, indicator table (changes, percentile, sparkline)
  charts/<id>.html           one page per public chart (+ PNGs, data.json)
  indicators/<id>.html       one page per public indicator
  api/...                    the bot JSON (copied from the public tree)
  manifest.webmanifest, sw.js, icons, style.css, app.js

All links are relative so the site works under /octopus-brain/ on Pages.
"""

from __future__ import annotations

import html
import json
import shutil
from pathlib import Path
from typing import Any

import pandas as pd

from octopus.config import Registry
from octopus.fmt import format_change, format_gap, format_value
from octopus.publish import assert_public_tree_clean
from octopus.schema import Indicator, Visibility
from octopus.svg import gauge_svg, sparkline_svg

STATIC = Path(__file__).resolve().parents[1] / "site" / "static"
TITLE = "Octopus Brain"
STATUS_LABEL = {
    "intact": "Intact",
    "weakening": "Weakening",
    "killed": "Killed",
    "expired": "Expired",
    "error": "Error",
    "pending": "Pending",
}

e = html.escape


def _page(title: str, body: str, depth: int = 0, run_time: str = "") -> str:
    up = "../" * depth
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#0f1117">
<title>{e(title)} | {TITLE}</title>
<link rel="manifest" href="{up}manifest.webmanifest">
<link rel="icon" href="{up}icon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="{up}icon-192.png">
<link rel="stylesheet" href="{up}style.css">
</head>
<body>
<header class="top"><a class="brand" href="{up}index.html">{TITLE}</a>
<span class="run">run {e(run_time)}</span></header>
<main>
{body}
</main>
<footer class="foot">Public data only. Studies live in the research repos; this site records
what happened after each claim was frozen. <a href="{up}api/meta.json">api/meta.json</a></footer>
<script src="{up}app.js" defer></script>
</body>
</html>
"""


def _badge(status: str) -> str:
    return f'<span class="badge s-{e(status)}">{e(STATUS_LABEL.get(status, status))}</span>'


def _stale_flag(stale: bool, text: str = "STALE") -> str:
    return f' <span class="stale">{e(text)}</span>' if stale else ""


OP_SYMBOL = {">=": "\u2265", ">": ">", "<": "<"}


def _fmt_args(units: str, ind: Indicator | None) -> tuple[int, str | None]:
    if ind is not None:
        return ind.decimals, ind.display_suffix
    return 2, ("" if units == "R²" else None)


def distance_block(h: dict[str, Any], inds: dict[str, Indicator] | None = None) -> str:
    """Per-term value, threshold, signed gap (bp for percent units) and a gauge."""
    d = h.get("distance") or {}
    terms = d.get("terms") or []
    if not terms:
        return ""
    rows = []
    for t in terms:
        ind = (inds or {}).get(t["indicator"]) if t.get("indicator") else None
        dec, suf = _fmt_args(t["units"], ind)
        val = format_value(t["value"], t["units"], dec, suf)
        thr = format_value(t["threshold"], t["units"], dec, suf)
        gap = format_gap(t["gap"], t["units"], dec)
        sym = OP_SYMBOL.get(t["trigger_if"], t["trigger_if"])
        asof = f" · as of {e(t['as_of'])}" if t.get("as_of") else ""
        note = f'<div class="dist-note">{e(t["note"])}</div>' if t.get("note") else ""
        hit = " hit" if t.get("triggered") else ""
        rows.append(
            f'<div class="dist{hit}"><div class="dist-top"><span>{e(t["label"])}</span>'
            f"<b>{e(val)}</b></div>"
            f'<div class="dist-meta">trigger {e(sym)} {e(thr)} · gap <b>{e(gap)}</b>{asof}</div>'
            f"{gauge_svg(t)}{note}</div>"
        )
    need = "all terms" if len(terms) > 1 else "the term"
    inv = " (breach is the rule NOT holding)" if d.get("inverted") else ""
    return (
        f'<div class="distance"><div class="dist-head">Distance to trigger: {need} must '
        f"trigger{inv}</div>{''.join(rows)}</div>"
    )


def hypothesis_card(
    h: dict[str, Any], depth: int = 0, inds: dict[str, Indicator] | None = None
) -> str:
    up = "../" * depth
    charts = "".join(
        f'<a class="chip" href="{up}charts/{e(c)}.html">{e(c)}</a>' for c in h["charts"]
    )
    streak = (
        f'<div class="kv"><span>streak</span><b>{h["streak"]}/{h["persistence_sessions"]}</b></div>'
        if h["status"] in ("weakening", "killed")
        else ""
    )
    lv = "n/a" if h["last_value"] is None else f"{h['last_value']:,.2f}"
    msg = f'<p class="msg">{e(h["message"])}</p>' if h["message"] else ""
    frozen = (
        f'<div class="kv"><span>frozen at</span><b>{e(h["frozen_status"])}</b></div>'
        if h.get("frozen_status")
        else ""
    )
    posthoc = (
        '<span class="badge posthoc" title="Monitoring trigger written after the study results; '
        'not pre-registered">post-hoc trigger</span>'
        if h.get("pre_registered") is False
        else ""
    )
    starts = (
        f'<div class="kv"><span>evaluated from</span><b>{e(h["evaluate_from"])}</b></div>'
        if h.get("evaluate_from") and h["status"] == "pending"
        else ""
    )
    return f"""<article class="card st-{e(h["status"])}" id="{e(h["id"])}">
<div class="card-head"><h2>{e(h["id"])}</h2><span class="badges">{posthoc}\
{_badge(h["status"])}</span></div>
<p class="claim">{e(h["claim"])}</p>
<div class="kv"><span>status since</span><b>{e(h["since"] or "none yet")}</b></div>
<div class="kv"><span>last evaluated</span><b>{e(h["last_evaluated"] or "none yet")}</b></div>
<div class="kv"><span>last evaluated value</span><b>{e(lv)}</b></div>
{streak}{frozen}{starts}
<div class="kv"><span>review by</span><b>{e(h["review_by"])}</b></div>
{msg}
{distance_block(h, inds)}
<div class="links"><a href="{e(h["study_url"])}" rel="noopener">study @ \
{e(h["frozen_commit"])}</a>{charts}</div>
</article>"""


def _thumb(cid: str, title: str, files: list[str], stale: bool) -> str:
    """Home-page thumbnail: panel_1.png when the chart has panels, else chart.png."""
    img = "panel_1.png" if "panel_1.png" in files else "chart.png"
    w, hgt = (800, 700) if img == "panel_1.png" else (1600, 700)
    return (
        f'<a class="thumb" href="charts/{e(cid)}.html"><img src="charts/{e(cid)}/{img}" '
        f'alt="{e(title)}" loading="lazy" width="{w}" height="{hgt}">'
        f"<span>{e(title)}{_stale_flag(stale)}</span></a>"
    )


def _read_series(public_root: Path, iid: str) -> pd.Series | None:
    p = public_root / "series" / f"{iid}.csv"
    if not p.exists():
        return None
    df = pd.read_csv(p, parse_dates=["date"], float_precision="round_trip")
    return pd.Series(df["value"].astype(float).to_numpy(), index=pd.DatetimeIndex(df["date"]))


def ordinal(n: int) -> str:
    """1 -> 1st, 2 -> 2nd, 3 -> 3rd, 11 -> 11th, 22 -> 22nd, 100 -> 100th."""
    if 10 <= n % 100 <= 20:
        return f"{n}th"
    return f"{n}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th') }"


def _pct(v: float | None) -> str:
    return "n/a" if v is None else ordinal(round(v))


def _chart_figure(cid: str, rec_files: list[str], alt: str, depth: int) -> str:
    up = "../" * depth
    panels = sorted(f for f in rec_files if f.startswith("panel_") and f.endswith(".png"))
    base = f"{up}charts/{e(cid)}"
    if panels:
        imgs = "".join(
            f'<img src="{base}/{p}" alt="{e(alt)} panel {i}" loading="lazy" width="800" '
            f'height="700">'
            for i, p in enumerate(panels, 1)
        )
        return f'<div class="panels">{imgs}</div>'
    return (
        f'<img class="chart" src="{base}/chart.png" alt="{e(alt)}" loading="lazy" '
        f'width="1600" height="700">'
    )


def build_site(public_root: Path, dist: Path, reg: Registry) -> dict[str, int]:
    public_root, dist = Path(public_root), Path(dist)
    api = public_root / "api"
    hyps = json.loads((api / "hypotheses.json").read_text())
    inds = json.loads((api / "indicators/latest.json").read_text())
    meta = json.loads((api / "meta.json").read_text())
    rt = meta["run_time"]
    if dist.exists():
        shutil.rmtree(dist)
    dist.mkdir(parents=True)

    # Static assets and API
    for f in STATIC.iterdir():
        if f.is_file():
            shutil.copy2(f, dist / f.name)
    shutil.copytree(api, dist / "api")

    ind_by_id = {i["id"]: i for i in inds["indicators"]}
    pub_charts = sorted(
        (c for c in reg.charts.values() if c.visibility == Visibility.public), key=lambda c: c.id
    )
    stale_banner = ""
    if meta["failed_sources"] or meta["stale_sources"]:
        stale_banner = (
            '<div class="banner">Data problems this run: '
            + e(", ".join(meta["failed_sources"] + meta["stale_sources"]))
            + "</div>"
        )

    # Charts
    chart_cards = []
    (dist / "charts").mkdir()
    for c in pub_charts:
        src = public_root / "charts" / c.id
        data_p = src / "data.json"
        if not data_p.exists():
            chart_cards.append(
                f'<div class="thumb missing"><span>{e(c.title or c.id)}</span>'
                f'<span class="muted">not rendered this run</span></div>'
            )
            continue
        shutil.copytree(src, dist / "charts" / c.id)
        data = json.loads(data_p.read_text())
        files = [p.name for p in src.iterdir()]
        stale_ids = data.get("stale", [])
        hyp_cards = "".join(
            hypothesis_card(h, depth=1, inds=reg.indicators)
            for h in hyps["hypotheses"]
            if h["id"] in c.hypotheses
        )
        srcs = "".join(
            f'<li><a href="../indicators/{e(i)}.html">{e(ind_by_id[i]["name"])}</a>: '
            f"{e(ind_by_id[i]['source'])} {e(ind_by_id[i]['source_id'] or '')}, as of "
            f"{e(ind_by_id[i]['date'] or 'n/a')}{_stale_flag(i in stale_ids)}</li>"
            for i in c.indicators
            if i in ind_by_id
        )
        caption = " ".join(x for x in (data.get("sign_note", ""), data.get("caption", "")) if x)
        body = f"""<h1>{e(c.title or c.id)}</h1>
{_stale_flag(bool(stale_ids), "Some inputs are stale: see sources below")}
<section class="cards">{hyp_cards}</section>
<figure>{_chart_figure(c.id, files, c.title or c.id, 1)}
<figcaption>{e(c.notes)} {e(caption)}</figcaption></figure>
<h3>As of and sources</h3><ul class="sources">{srcs}</ul>
<p class="muted">{e(data.get("footer", ""))}</p>
<p><a href="{e(c.id)}/data.json">plotted data (JSON)</a></p>"""
        (dist / "charts" / f"{c.id}.html").write_text(_page(c.title or c.id, body, 1, rt))
        chart_cards.append(_thumb(c.id, c.title or c.id, files, bool(stale_ids)))

    # Indicators
    (dist / "indicators").mkdir()
    ind_rows = []
    for i in inds["indicators"]:
        ireg = reg.indicators[i["id"]]
        s = _read_series(public_root, i["id"])
        dec, suf = ireg.decimals, ireg.display_suffix
        val = format_value(i["value"], ireg.units, dec, suf)

        def chg(key, i=i, ireg=ireg, dec=dec, suf=suf):
            c = i.get(key)
            old = None if c is None or i["value"] is None else i["value"] - c
            return format_change(old, i["value"], ireg.units, dec, suf)

        c1w, c1m, pct = chg("change_1w"), chg("change_1m"), _pct(i.get("percentile_full"))
        spark = sparkline_svg(s, 6, f"{i['id']} last 6 months")
        body = f"""<h1>{e(i["name"])}</h1>
<div class="card st-{"error" if i["stale"] else "intact"}">
<div class="kv"><span>latest</span><b>{e(val)}</b></div>
<div class="kv"><span>1w change</span><b>{e(c1w)}</b></div>
<div class="kv"><span>1m change</span><b>{e(c1m)}</b></div>
<div class="kv"><span>percentile (since {e(i.get("history_start") or "n/a")})</span>\
<b>{e(pct)}</b></div>
<div class="kv"><span>last 6 months</span>{spark}</div>
<div class="kv"><span>units</span><b>{e(ireg.units)}</b></div>
<div class="kv"><span>as of</span><b>{e(i["date"] or "n/a")}</b>{_stale_flag(i["stale"])}</div>
<div class="kv"><span>status</span><b>{e(i["status"])}</b></div>
<div class="kv"><span>source</span><b>{e(i["source"])} {e(i["source_id"] or "")}</b></div>
<div class="kv"><span>tier</span><b>{i["tier"]}</b></div>
<div class="kv"><span>frequency</span><b>{e(i["frequency"])}</b></div>
{f'<p class="msg">{e(i["error"])}</p>' if i["error"] else ""}
</div>
<p class="muted">{e(ireg.notes)}</p>"""
        (dist / "indicators" / f"{i['id']}.html").write_text(_page(i["name"], body, 1, rt))
        ind_rows.append(
            f'<tr><td><a href="indicators/{e(i["id"])}.html">{e(i["id"])}</a></td>'
            f'<td class="num">{e(val)}</td>'
            f"<td>{e(i['date'] or 'n/a')}{_stale_flag(i['stale'])}</td>"
            f'<td class="num">{e(c1w)}</td><td class="num">{e(c1m)}</td>'
            f'<td class="num">{e(pct)}</td><td>{spark}</td>'
            f"<td>{e(i['source'])}</td><td>{i['tier']}</td></tr>"
        )

    # Home: cards first (mobile first), then charts, then indicators
    cards = "".join(hypothesis_card(h, inds=reg.indicators) for h in hyps["hypotheses"])
    home = f"""{stale_banner}
<section class="cards">{cards}</section>
<h2 class="sec">Charts</h2><div class="thumbs">{"".join(chart_cards)}</div>
<h2 class="sec">Indicators</h2>
<div class="tablewrap"><table><thead><tr><th>id</th><th>latest</th><th>as of</th>
<th>1w</th><th>1m</th><th title="percentile of latest value in all stored history">pctile</th>
<th>6m</th><th>source</th><th>tier</th></tr></thead>
<tbody>{"".join(ind_rows)}</tbody></table></div>"""
    (dist / "index.html").write_text(_page("Hypotheses", home, 0, rt))
    (dist / ".nojekyll").write_text("")
    assert_public_tree_clean(dist, reg)
    return {
        "hypotheses": len(hyps["hypotheses"]),
        "charts": len(pub_charts),
        "indicators": len(inds["indicators"]),
    }
