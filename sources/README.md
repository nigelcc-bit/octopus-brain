# Data sources

Each source lists its endpoint, docs URL, licence notes and verification status.

**Verification status (2026-12-01).** The build session's network allowed package registries only. Every provider docs page below returned DNS failure from the build session, so the endpoints have not been checked against current docs. They are marked `UNVERIFIED` until the first GitHub Actions run (full network) confirms them. Each fetcher validates the response shape and fails loudly rather than guessing; see `octopus/fetchers/`.

| Source key | Provider | Used for | Tier | Visibility | Status |
|---|---|---|---|---|---|
| `fred` | FRED, Federal Reserve Bank of St. Louis | DGS10, DGS2, T10YIE, THREEFYTP10, NFCI, BAMLH0A0HYM2, SP500 | 1 | public | UNVERIFIED |
| `nyfed_acm` | Federal Reserve Bank of New York, ACM term premium file | ACMTP10 | 1 | public | UNVERIFIED |
| `massive` | Massive (formerly Polygon.io) | S&P 500 index history | 1 (licensed) | **vault only** | UNVERIFIED |
| `crypto_public` | Public crypto API, no key | BTC-USD daily close | 1 | public | UNVERIFIED |

Endpoint details are added with the fetchers in Phase 2.

## Licence notes

- **FRED series** are redistributed by FRED, and the copyright terms belong to the original source. H.15 Treasury yields (DGS10, DGS2) and T10YIE are US government data. NFCI is published by the Chicago Fed. THREEFYTP10 (Kim-Wright) comes from the Federal Reserve Board.
- **ICE BofA series (BAMLH0A0HYM2)** are copyright ICE Data Indices, LLC. FRED may limit how much history it serves. Charts published here show the series with attribution. The history FRED actually returns is recorded on each run. *Check ICE's current redistribution terms before relying on this publicly.*
- **S&P 500 (SP500)** is copyright S&P Dow Jones Indices LLC, distributed via FRED. FRED's history may be limited.
- **Massive** is licensed market data. It never enters `octopus-brain` (code enforces this; see `tests/test_visibility.py`).
