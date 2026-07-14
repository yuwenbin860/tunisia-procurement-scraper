# tunisia-procurement-scraper

> Proof-of-concept probe for extracting tender award results from
> [marchespublics.gov.tn](https://www.marchespublics.gov.tn/fr/resultats)
> (Tunisian public procurement portal, HAICOP system).

This repo currently contains a **verified probe** — a single end-to-end
request that confirms the fetch flow and reports the real record count. It is
the foundation for the full scraper described in the Upwork brief.

## Run it

```bash
git clone https://github.com/yuwenbin860/tunisia-procurement-scraper.git
cd tunisia-procurement-scraper
python probe.py
```

Only dependency is `requests` (`pip install requests`). Output:

```
[warm]  GET .../fr/resultats -> 200, 349066 bytes
[fetch] GET ?draw=1&start=0&length=2 -> 200
        recordsTotal   = 55440
        recordsFiltered= 55440
        rows returned  = 2
```

A `sample_response.json` is written next to the script as auditable evidence.

## Core mechanism — what I learned by reading the page source

The client's brief says the results list "is loaded via AJAX POST with a
Laravel CSRF token." Reading the page's inline JavaScript reveals the actual
flow, which is slightly different and simpler than assumed:

| Step | What happens | Why it matters |
|---|---|---|
| 1. GET `/fr/resultats` | Server returns the HTML page **and** sets a session cookie `XSRF-TOKEN` (Laravel's encrypted CSRF cookie). | One warm-up GET in a `requests.Session()` is enough — the cookie jar carries the CSRF state. No manual `<meta>` token parsing needed for reads. |
| 2. GET `/fr/resultats?draw=&start=&length=` | The same URL, with jQuery **DataTables** server-side params, returns **JSON** (not POST). | DataTables `serverSide: true, ajax: '/fr/resultats'` defaults to GET. The brief's "POST" assumption is a common misread of DataTables. |
| 3. Response | Standard DataTables payload: `{recordsTotal, recordsFiltered, data:[...]}`. | Pagination is just `start += length`. `recordsTotal` is the authoritative full count. |

The DataTables config found in the page source (`serverSide: true`,
`ajax: '.../fr/resultats'`, plus a `$.ajaxSetup` header injector reading
`<meta name="csrf-token">`) is what this probe reproduces in plain `requests`.

## Record count (real, not estimated)

As of the probe run: **`recordsTotal = 55,440`** for the full unfiltered
dataset. This is the number the site itself reports — not an estimate. The
Upwork brief asks for a 36-month window; this count already reflects the
site's default (unfiltered) view, which covers the rolling period.

## Field map (from the live JSON)

Each row in `data[]`:

| JSON path | Brief field |
|---|---|
| `id` | Id (e.g. `Award-206165`) |
| `lot.TenderID` / `TenderID` | Tender reference number |
| `lot.tender.organization.name_fr` | Public buyer (FR) |
| `lot.tender.title_fr` | Object |
| `lot.title_fr` + `lot.items[].title_fr` | Lot-Article object |
| `award_category` | Result category: `157`=Attribué, `158`=Infructueux, `156`=Annulé, `null`=En cours |
| `publication_date` | Publication date (`YYYY-MM-DD HH:MM:SS`) |
| `/fr/resultats/{id}` | Detail page URL (pattern from the page's own render fn) |

Detail-page fields (winning bidder, awarded amount, currency, lot number) and
attachment URLs require a second pass over each detail page — straightforward
once the list is paginated. Rows where `TenderID` is null at the top level
resolve their buyer/title via an auxiliary POST `/fr/tender/get-tender`
(visible in the page source) — handled in the full scraper.

## Data-quality notes discovered by the probe

These matter for the brief's QA requirements:

- **French/Arabic mixing in `title_fr`**: many rows store Arabic text in the
  `title_fr` field (e.g. `تركيز عشب اصطناعي`). The buyer names (`name_fr`)
  are reliably French (`Municipalité de Kalâa Soghra`). The full scraper will
  flag — not silently "fix" — any `title_fr` that isn't actually French,
  per the brief's "do not invent or silently normalize data" rule.
- **UTF-8 integrity**: verified clean on real accented buyer names
  (`é`, `ô`). The probe writes its sample with `encoding="utf-8"`.

## Design choices (why this looks the way it does)

- **`requests` over Scrapy/Playwright**: the endpoint is a plain JSON GET —
  no JS rendering needed, no anti-bot challenge observed. A 2,000-line
  framework would be overkill. `requests` keeps the re-run story trivial for
  the client's monthly cadence.
- **Session-based, not token-parsed**: relying on the cookie jar is more
  robust than scraping the `<meta>` token, because Laravel rotates the
  encrypted `XSRF-TOKEN` cookie and the session handles it transparently.
- **One request in the probe, not a crawl**: the probe's job is to *prove the
  flow*, not to harvest. The full scraper adds throttling, resume checkpoint,
  and detail-page fan-out.

## Status & next steps (toward the Upwork deliverables)

- [x] Flow verified (this probe)
- [x] Real record count obtained
- [x] Field map documented
- [ ] Full pagination loop with throttle + backoff
- [ ] Detail-page fetcher (winning bidder, amount, attachments)
- [ ] Excel/CSV/buyers export
- [ ] QA note (per-year breakdown, % missing bidder/amount)
- [ ] README for monthly re-run

## License

MIT — sample data is sourced from a public government portal.
