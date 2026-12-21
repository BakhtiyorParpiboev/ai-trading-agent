# Free news and holiday data for the trading agent

Research checked on December 19, 2026 Seoul time. The scope is the EURUSD and XAUUSD [macro-news filter](../../MVP_SCOPE.md#macro-news-entry-filter) and [cTrader session checks](../upcoming-tasks.md#deploymentdan-song-tekshiruv-talab-qilinadi). The shortlist balances publishing authority, coverage, machine readability, date revisions, quota and usage rights.

## Scheduled economic events

| Source | Free coverage | Role for the MVP |
| --- | --- | --- |
| BLS release schedule and ICS | Official US CPI and Employment Situation, which includes nonfarm payrolls. No key for the published schedule. | Use the official release timestamp for CPI and NFP. The ICS returned HTTP 403 in the runtime smoke test. The official 2027 HTML schedule was accessible during research. [ICS instructions](https://www.bls.gov/help/hlpical.htm) · [2027 schedule](https://www.bls.gov/schedule/2027/home.htm) |
| BEA ICS and release dates JSON | Official US GDP and Personal Income and Outlays, which includes core PCE. No key for either calendar format. | Use the ICS or named release schedule to identify GDP Advance, Second and Third estimates. The JSON provides timestamps under a generic GDP series name. [ICS](https://www.bea.gov/news/schedule/icalendar) · [JSON](https://apps.bea.gov/API/signup/release_dates.json) · [Named releases](https://www.bea.gov/news/schedule/next-year) |
| Federal Reserve Board | Official FOMC dates, decisions, minutes, projections, press conferences and scheduled speeches. Public HTML for schedules and RSS for publications. | Use the latest monthly calendar and announcements. Track the decision and press conference as separate entries. Match Chair speeches to the eventual strategy definition of major. The November 2026 revision of the 2027 schedule gives a concrete case for handling schedule changes. [FOMC](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) · [Monthly calendar](https://www.federalreserve.gov/newsevents/2026-december.htm) · [Schedule revision](https://www.federalreserve.gov/newsevents/pressreleases/monetary20261112a.htm) · [RSS](https://www.federalreserve.gov/feeds/feeds.htm) |
| ECB | Official monetary policy meeting dates, decision releases and press conference information. Public HTML and RSS. | Use the official monetary-policy decision for EURUSD. Confirm the local publication time and use Europe/Frankfurt timezone rules. [Meetings](https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html) · [Decision convention](https://www.ecb.europa.eu/press/govcdec/html/index.en.html) · [RSS](https://www.ecb.europa.eu/home/html/rss.en.html) |
| US Department of Labor | Official weekly Initial Jobless Claims release. The usual release slot is Thursday at 08:30 Eastern. | Check the specific release date around holidays. A recurring rule is an estimate until confirmed. [DOL timing guidance](https://www.dol.gov/taxonomy/term/18353?page=0) · [Latest official release PDF](https://www.dol.gov/ui/data.pdf) |
| FXMacroData | Keyless USD calendar and limited USD actual releases. Published allowance is 100 keyless requests per day and a 15-minute delay for free release values. EUR and broader history require an eligible plan. | Best JSON candidate for supplementing the official USD sources. Check official sources for coverage and revisions, and keep use internal under the applicable terms. [Free access](https://fxmacrodata.com/free-economic-data-api) · [Calendar endpoint](https://fxmacrodata.com/documentation/endpoints/release-calendar) · [Terms](https://fxmacrodata.com/terms) |
| ShowMyTrades | Keyless USD/EUR/GBP and six other currencies, JSON or CSV, up to 30 days ahead and six hours back. The provider documents a schedule-change feed, 15-minute caching, and product use under its public calendar terms. | Use for event discovery and comparison. The sample included incorrect times even with a `sources_agree` label. Forecast provenance is undisclosed and the calendar has no historical archive. [API, limits and permission](https://showmytrades.com/docs/api/economic-calendar) |
| FRED and ALFRED | API with a registered key. FRED release-date endpoints and macro data, with vintages available for many series through ALFRED. | Useful for macro research. Use a timed publisher calendar for the four-hour rule. Release dates and series vintages have different meanings from a historical snapshot of scheduled times. [Release-date API](https://fred.stlouisfed.org/docs/api/fred/release_dates.html) · [Vintage-date API](https://fred.stlouisfed.org/docs/api/fred/series_vintagedates.html) |

## Headlines and holidays

| Source | Use and limits |
| --- | --- |
| Fed and ECB RSS | Primary free sources for published central-bank statements and speeches. Use links and publication times for review context. [Fed RSS](https://www.federalreserve.gov/feeds/feeds.htm) · [ECB RSS](https://www.ecb.europa.eu/home/html/rss.en.html) |
| GDELT DOC 2.0 | Public headline and article-link search. The sampled request returned HTTP 429. Consider it optional context and respect the rate limit. The original article's publisher controls article reuse. [API documentation](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/) |
| Marketaux | Free key with 25 requests per day and up to three articles per request. A possible personal prototype for broader coverage. Review the applicable API rights before use in a public or commercial product. Only the documentation and published terms were checked. [Pricing](https://www.marketaux.com/pricing) · [Terms](https://www.marketaux.com/tos) |
| Nager.Date and OpenHolidays | Public holiday JSON for country and, where supported, region. Nager.Date returned US dates. OpenHolidays returned German dates and uses the ODbL for processed data. Treat these as dates to investigate for possible closures. [Nager.Date](https://github.com/nager/Nager.Date) · [OpenHolidays license and sources](https://www.openholidaysapi.org/en/faq/) |
| GOV.UK and US OPM | Free official government references. GOV.UK provides JSON by UK region. OPM publishes observed US federal holiday dates. [UK JSON API](https://www.api.gov.uk/gds/bank-holidays/) · [US federal holidays](https://www.opm.gov/policy-data-oversight/pay-leave/federal-holidays/) |
| CME Group and NYSE | Public venue calendars include early closes. CME metals can corroborate dates for XAUUSD. NYSE lists its own venue's closures. Confirm the broker's exact session separately. [CME](https://www.cmegroup.com/trading-hours) · [NYSE](https://www.nyse.com/trade/hours-calendars) |
| cTrader symbol metadata and dated broker notices | Authoritative sources for the account's symbol sessions. Spotware demo returned no holiday entries for either symbol and its December XAUUSD weekly hours did not fit the historical summer schedule. Keep unknown broker intervals open for verification, even when a public holiday is known. [Spotware test](../validation/2026-12-18/fq-03-ctrader-schedule-audit.md) · [Open API schema](https://help.ctrader.com/open-api/model-messages/#protooasymbol) |

## Other providers checked

- **Finnhub, EODHD, Trading Economics and FXStreet** offer richer economic calendars. Finnhub marks the calendar Premium, EODHD lists eligible subscriptions, Trading Economics requires a subscribed API key, and FXStreet supplies credentials through sales. [Finnhub](https://finnhub.io/docs/api#economic-calendar) · [EODHD](https://eodhd.com/financial-apis/economic-events-data-api) · [Trading Economics](https://docs.tradingeconomics.com/get_started/) · [FXStreet](https://docs.fxstreet.com/faq/)
- **FMP** has a free general API plan and a separate economic calendar endpoint. Free access to that endpoint was not established in this research. **FCS API** provides a trimmed calendar demo and lists full data under its Corporate plan or higher. [FMP](https://site.financialmodelingprep.com/developer/docs/stable/economics-calendar) · [FCS API](https://fcsapi.com/document/economic-calendar-api)
- **Forex Factory** is useful for manual calendar review. Its notices restrict copying and redistribution and describe a licensed economic database. A publicly reachable widget feed provides insufficient permission evidence for this integration. [Forex Factory notices](https://www.forexfactory.com/notices)
- **TradingHours.com** offers exchange calendars via a licensed subscription with samples or evaluation access. [Market calendar terms](https://www.tradinghours.com/data)
- **NewsAPI, GNews and Alpha Vantage** have free access of varying scope. NewsAPI's Developer plan is limited to development and testing. GNews documents non-commercial use and a 12-hour delay on Free. Alpha Vantage labels `NEWS_SENTIMENT` Premium. [NewsAPI](https://newsapi.org/pricing) · [GNews](https://gnews.io/pricing) · [Alpha Vantage](https://www.alphavantage.co/documentation/#news-sentiment)

## Observed endpoint checks

Used ordinary HTTP GET requests without API keys. HTTP 200 was observed from ShowMyTrades, FXMacroData, BEA ICS, the Fed meeting page, Nager.Date, OpenHolidays and GOV.UK. BLS ICS returned 403 and GDELT returned 429 on the test host. The official BLS schedule was accessible during web research. These are point-in-time checks. The observer made no live news-gate changes.

| Case | Primary source in UTC | Aggregator observations |
| --- | --- | --- |
| FOMC minutes for December 8–9 | December 30, 2026 at 19:00. [Fed calendar](https://www.federalreserve.gov/newsevents/2026-december.htm) | FXMacroData matched. ShowMyTrades listed FOMC minutes on January 6 at 19:00 and had no December 30 entry for minutes in the sampled response. |
| December NFP | January 8, 2027 at 13:30. [BLS](https://www.bls.gov/schedule/2027/home.htm) | Both matched. ShowMyTrades marked the entry moved. |
| December CPI and core CPI | January 13, 2027 at 13:30. [BLS](https://www.bls.gov/schedule/2027/home.htm) | FXMacroData matched the CPI publication. ShowMyTrades listed US CPI on January 14 at 13:30 and placed PPI on January 13 in this sample. BLS puts PPI on January 14. |
| Advance GDP and Personal Income and Outlays | January 28, 2027 at 13:30, both in the verified BEA ICS. [BEA annual schedule](https://www.bea.gov/news/schedule/next-year) | FXMacroData returned both release families. The sampled ShowMyTrades window ended on January 17. |

Reproduce the public calendar and holiday checks with these routes. The ShowMyTrades window moves with the request date.

```sh
curl --fail --silent --show-error 'https://showmytrades.com/api/public/calendar/v1?currency=EUR,USD&impact=all&days=30'
curl --fail --silent --show-error 'https://api.fxmacrodata.com/v1/calendar/usd'
curl --fail --silent --show-error 'https://www.bls.gov/schedule/news_release/bls.ics'
curl --fail --silent --show-error 'https://www.bea.gov/news/schedule/ics/online-calendar-subscription.ics'
curl --fail --silent --show-error 'https://date.nager.at/api/v3/PublicHolidays/2026/US'
curl --fail --silent --show-error 'https://openholidaysapi.org/PublicHolidays?countryIsoCode=DE&languageIsoCode=EN&validFrom=2026-12-01&validTo=2027-01-15'
curl --fail --silent --show-error 'https://www.gov.uk/bank-holidays.json'
```

## Proposed MVP selection

1. Confirm the listed USD/EUR release times with their publishing agencies. Use FXMacroData for convenient USD discovery and ShowMyTrades for cross-checking both currencies. Use the strategy's event and instrument mapping for `NEWS BLOCKED`. Aggregator impact labels provide context.
2. Cache schedule versions with publisher, release timestamp, retrieval time and status. Use `NEWS UNKNOWN` when the required eight-hour scope is incomplete, stale, or unresolved. Keep the approved four-hour entry restriction and eight-hour review horizon. Define exact freshness and what counts as a major Fed Chair speech as part of the existing open MVP decision.
3. Use Fed and ECB RSS for published headlines. Keep optional news aggregation outside the automatic scheduled-event check.
4. Use Nager.Date or the relevant official holiday lists to identify dates that need review. Use cTrader symbol metadata and dated notices from the intended broker for the actual holiday or shortened session. Retain the associated evidence for each override.
5. For point-in-time backtests, collect the version seen before each decision and record moves and cancellations. Treat older events without a pre-release snapshot as unverified. Access to a current copy of an old calendar alone cannot establish what the agent could have seen at the time.
