"""HTTP helpers shared by fetchers: retries, timeouts, secret hygiene."""

from __future__ import annotations

import logging
import os
import time
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import requests

log = logging.getLogger(__name__)

USER_AGENT = "octopus-brain/0.1 (+https://github.com/nigelcc-bit/octopus-brain)"
RETRY_STATUS = {429, 500, 502, 503, 504}


class FetchError(Exception):
    pass


def redact(url: str) -> str:
    """Drop the query string so keys passed as params never reach logs."""
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc, p.path, "", ""))


def require_env(name: str) -> str:
    v = os.environ.get(name, "").strip()
    if not v:
        raise FetchError(f"environment variable {name} is not set")
    return v


def http_get(
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    retries: int = 4,
    backoff: float = 2.0,
    timeout: float = 60.0,
    session: requests.Session | None = None,
) -> requests.Response:
    """GET with exponential backoff on network errors and 429/5xx.

    Error messages contain the URL without its query string, never params or
    headers.
    """
    sess = session or requests
    h = {"User-Agent": USER_AGENT, **(headers or {})}
    last: str = ""
    for attempt in range(retries + 1):
        try:
            r = sess.get(url, params=params, headers=h, timeout=timeout)
        except requests.RequestException as e:
            last = f"{type(e).__name__}"
        else:
            if r.status_code == 200:
                return r
            last = f"HTTP {r.status_code}"
            if r.status_code not in RETRY_STATUS:
                break
        if attempt < retries:
            wait = backoff * (2**attempt)
            log.info("retrying %s after %s (attempt %d)", redact(url), last, attempt + 1)
            time.sleep(wait)
    raise FetchError(f"GET {redact(url)} failed: {last}")
