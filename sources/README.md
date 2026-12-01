# Data sources

Each source lists its endpoint, the docs page it was checked against, licence notes, and what was verified. The checks were made on 2026-12-01 from the build session, after the `octopus-brain` cloud environment allowed these hosts.

## Summary

| Source key | Provider | Indicators | Visibility | Verified live from build session |
|---|---|---|---|---|
| `fred` | FRED API (St. Louis Fed) | dgs10, dgs2, t10yie, kw_tp10, nfci | public | Docs read. Series ids, titles and history checked via FRED series pages and the keyless `fredgraph.csv`. The API itself was **not** called: no `FRED_API_KEY` in the build session. |
| `fred` | FRED API | **spx (SP500), hy_oas (BAMLH0A0HYM2)** | **vault** | Same as above. These are licensed; see below. |
| `nyfed_acm` | NY Fed ACM term premium file | acm_tp10 | public | Yes. File downloaded and parsed live. |
| `massive` | Massive (formerly Polygon.io) | spx_massive | **vault** | Docs read. Not called: no `MASSIVE_API_KEY` in the build session. |
| `crypto_public` | mempool.space | btc_usd, btc_fee_p50 | public | Yes. Both endpoints fetched live. |

## FRED

- **Endpoint:** `GET https://api.stlouisfed.org/fred/series/observations?series_id=<id>&api_key=<key>&file_type=json&observation_start=YYYY-MM-DD`
- **Docs:** https://fred.stlouisfed.org/docs/api/fred/series_observations.html
  - `api_key`: "32 character alpha-numeric lowercase string, required".
  - `file_type` default is xml, so json is requested.
  - `limit` default and max is 100000.
- **Response:** `{"observations": [{"realtime_start", "realtime_end", "date", "value"}]}`. Values are strings. The docs page does not describe missing values. FRED's CSV shows blanks and the API conventionally uses `"."`. Any non-numeric value is dropped.
- **Terms:** https://fred.stlouisfed.org/docs/api/terms_of_use.html. A registered key is required, and limits may be imposed "without notice". No numeric rate limit is stated on the pages read.
- **Key:** `FRED_API_KEY`. It is sent as a query parameter because FRED supports no header auth. Errors and logs strip the query string, and urllib3 debug logging is silenced.

| Id | FRED title (series page) | Copyright label on FRED | History on 2026-12-01 |
|---|---|---|---|
| DGS10 | Market Yield on U.S. Treasury Securities at 10-Year Constant Maturity | Public Domain: Citation Requested | 1962-01-02 to 2026-11-27 |
| DGS2 | Market Yield on U.S. Treasury Securities at 2-Year Constant Maturity | Public Domain: Citation Requested | 1976-06-01 to 2026-11-27 |
| T10YIE | 10-Year Breakeven Inflation Rate | Copyrighted: Citation Required | 2003-01-02 to 2026-11-30 |
| THREEFYTP10 | Term Premium on a 10 Year Zero Coupon Bond (Kim and Wright) | Public Domain: Citation Requested | 1990-01-02 to 2026-11-20 (publication lag about 11 days) |
| NFCI | Chicago Fed National Financial Conditions Index | Copyrighted: Citation Required | 1971-01-08 to 2026-11-20, weekly |
| SP500 | S&P 500 | **Copyrighted: Pre-Approval Required** | 2016-12-01 to 2026-11-30. FRED notes "10 years of daily history". |
| BAMLH0A0HYM2 | ICE BofA US High Yield Index Option-Adjusted Spread | **Copyrighted: Pre-Approval Required** | 2023-12-01 to 2026-11-27. FRED notes "Starting in April 2026, this series will only include 3 years of observations." |

**NFCI sign** (FRED series notes): "Positive values of the NFCI indicate financial conditions that are tighter than average, while negative values indicate financial conditions that are looser than average."

### Licensed FRED series are vault-only

- **SP500.** The S&P notice on FRED says "Reproduction of S&P 500 in any form is prohibited except with the prior written permission of S&P Dow Jones Indices LLC."
- **BAMLH0A0HYM2.** The ICE notice on FRED says "Reproduction of this data in any form is prohibited except with the prior written permission of ICE Data Indices" and that Top Level Data is "for your internal use only and you are not authorized or permitted to publish, distribute or otherwise furnish Top Level Data to any third-party."

Both are therefore `visibility: vault`. Their charts are rendered to `octopus-vault` only, and no recorded values of either series exist in this repo, fixtures included. See DECISIONS #17.

## NY Fed ACM term premium

- **File:** `GET https://www.newyorkfed.org/medialibrary/media/research/data_indicators/ACMTermPremium.xls`
- **Docs page:** https://www.newyorkfed.org/research/data_indicators/term-premia-tabs. The page is JS-rendered; the download URL comes from its Downloads menu (found in the page's script bundle).
- **Format (checked live):**
  - legacy `.xls` (about 10 MB), read with `xlrd`
  - sheets `ACM Monthly` and `ACM Daily`
  - columns `DATE` (string `DD-Mon-YYYY`), `ACMY01..ACMY10`, `ACMTP01..ACMTP10`, and others
  - Daily data runs from 1961-06-14 to 2026-11-25. Values are in percent.
  - The whole file is re-downloaded on each run; there is no incremental endpoint.
- **Terms:** https://www.newyorkfed.org/privacy/termsofuse says "In general, the New York Fed intends for Website visitors to have permission to use and share Content", subject to keeping copyright notices and source identifiers. Charts cite Adrian, Crump and Moench (2013), Federal Reserve Bank of New York.

## Massive (licensed, vault only)

- **Endpoint:** `GET https://api.massive.com/v2/aggs/ticker/{ticker}/range/1/day/{from}/{to}?adjusted=true&sort=asc&limit=50000`
- **Docs:**
  - https://massive.com/docs/rest/indices/aggregates/custom-bars (Markdown copy at `.md`)
  - https://massive.com/docs/rest/stocks/aggregates/custom-bars
  - https://massive.com/docs/rest/quickstart
- **Auth:** the `Authorization: Bearer <key>` header, as supported per the quickstart. The key never appears in a URL. `next_url` is followed with the same header.
- **Response:** `{"status", "results": [{"t" (ms, window start), "o", "h", "l", "c"}], "next_url"?}`. Daily bars are dated by `t` converted to America/New_York.
- **History (docs):** indices records "date back to February 14, 2023". Stocks go back to 2003-09-10, but plan limits apply: Basic 2 years, Starter 5, Developer 10, Advanced all. Massive therefore **cannot** supply the 2017-2019 S&P analogue window for indices. The vault analogue uses FRED SP500 instead (DECISIONS #18).
- **Key:** `MASSIVE_API_KEY`.

## mempool.space (public, no key)

- **Docs:** https://mempool.space/docs/api/rest. The page is JS-rendered; the text was read from the site's API-docs bundle.
- **Price:** `GET https://mempool.space/api/v1/historical-price?currency=USD`
  - The docs say: "Returns bitcoin historical price denominated in main currencies. Available query parameters: currency, timestamp. If no parameter is provided, the full price history for all currencies is returned."
  - Observed live: `{"prices": [{"time": unix s, "USD": n}]}`, newest first. History runs from 2010-07-19; early data is weekly and recent data is intraday.
  - `btc_usd` is the last observation of each completed UTC day.
- **Fees:** `GET https://mempool.space/api/v1/mining/blocks/fee-rates/:timePeriod`
  - `timePeriod` is one of 24h, 3d, 1w, 1m, 3m, 6m, 1y, 2y, 3y.
  - Fields: `avgHeight`, `timestamp`, and `avgFee_0` through `avgFee_100` (0, 10, 25, 50, 75, 90, 100).
  - The docs say: "For other time periods [beyond 1w], percentiles are averages."
  - `btc_fee_p50` is the median of `avgFee_50` within each UTC day. Units are not stated in the docs; mempool displays feerates in sat/vB.
- **Rate limits:** none stated in the text read. The job makes 2 requests per day.
- **Coinbase Exchange** was considered as a second crypto source but not used: its docs page returned HTTP 403 to the build session, so its API could not be verified.

## Fixtures (`tests/fixtures/`)

- Recorded on 2026-12-01 from the live sources above. Public series only:
  - FRED DGS10, DGS2, T10YIE, THREEFYTP10 and NFCI from 2025-01-01, converted from `fredgraph.csv` into the API's JSON shape
  - ACMTP10 from 2025-01-01
  - mempool fee rates (1 month) and prices (40 days)
- Massive fixtures are synthetic (values 100 to 102) and follow the documented shape.
- SP500, BAMLH0A0HYM2 and Massive values are never recorded. Tests use a seeded synthetic random walk instead.
