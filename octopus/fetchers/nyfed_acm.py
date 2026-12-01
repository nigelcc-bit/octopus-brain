"""NY Fed ACM term premium fetcher.

File:  https://www.newyorkfed.org/medialibrary/media/research/data_indicators/ACMTermPremium.xls
Docs:  https://www.newyorkfed.org/research/data_indicators/term-premia-tabs
       (the download link is in the page's Downloads menu; the page is JS-rendered)
Format (checked 2026-12-01): legacy .xls with sheets "ACM Monthly" and "ACM Daily".
Columns DATE (string, e.g. "25-Nov-2026"), ACMY01..ACMY10, ACMTP01..ACMTP10, ...
Values are percent. The file is published whole; there is no incremental API, so
``since`` only trims the returned series.
"""

from __future__ import annotations

import datetime as dt
import io

import pandas as pd

from octopus.fetchers.base import FetchError, http_get
from octopus.schema import Indicator

URL = "https://www.newyorkfed.org/medialibrary/media/research/data_indicators/ACMTermPremium.xls"
DEFAULT_SHEET = "ACM Daily"


def parse(df: pd.DataFrame, column: str) -> pd.Series:
    if "DATE" not in df.columns:
        raise FetchError("ACM sheet has no DATE column")
    if column not in df.columns:
        raise FetchError(f"ACM sheet has no column {column!r}")
    idx = pd.to_datetime(df["DATE"].astype(str).str.strip(), format="%d-%b-%Y", errors="coerce")
    s = pd.Series(pd.to_numeric(df[column], errors="coerce").to_numpy(), index=idx, dtype=float)
    s = s[s.index.notna()].dropna().sort_index()
    return s[~s.index.duplicated(keep="last")]


def fetch(ind: Indicator, since: dt.date | None = None, today: dt.date | None = None) -> pd.Series:
    sheet = ind.source_params.get("sheet", DEFAULT_SHEET)
    r = http_get(URL, timeout=180)
    try:
        df = pd.read_excel(io.BytesIO(r.content), sheet_name=sheet)
    except Exception as e:  # xlrd raises several types
        raise FetchError(f"could not read ACM workbook sheet {sheet!r}: {type(e).__name__}") from e
    s = parse(df, ind.source_id or "ACMTP10")
    if since:
        s = s[s.index >= pd.Timestamp(since)]
    return s
