"""
Probe script for marchespublics.gov.tn procurement results.

Purpose: verify the data-fetch flow end-to-end with ONE real request, so the
Proposal's technical claims are backed by actual evidence — not guesses.

Findings this probe confirms (run it to reproduce):
  1. The results table is jQuery DataTables in serverSide mode.
  2. The AJAX call is a GET (not POST, despite what some specs assume) to the
     same /fr/resultats URL, with draw / start / length query params.
  3. Laravel CSRF is handled via a session cookie (XSRF-TOKEN) auto-sent by
     requests.Session — no manual token plumbing needed for GET reads.
  4. The response is standard DataTables JSON: {recordsTotal, recordsFiltered, data:[...]}.
  5. Real total record count as of probe time is printed.

Zero third-party deps beyond `requests` (already in the scanner venv).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import requests

BASE = "https://www.marchespublics.gov.tn"
RESULTS_URL = f"{BASE}/fr/resultats"

# Mirrors a real browser visit. The session persists cookies (incl. XSRF-TOKEN),
# which Laravel expects on subsequent requests in the same session.
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    ),
    "Accept-Language": "fr-FR,fr;q=0.9",  # ask for the French version
    "Referer": RESULTS_URL,
}


def probe(page_size: int = 2) -> dict:
    """One GET to warm the session, one GET to fetch a page of results."""
    sess = requests.Session()
    sess.headers.update(HEADERS)

    # Step 1: GET the page once. This sets the XSRF-TOKEN cookie and lets the
    # server see a normal browsing session before we hit the AJAX endpoint.
    warm = sess.get(RESULTS_URL, timeout=30)
    warm.raise_for_status()
    print(f"[warm]  GET {RESULTS_URL} -> {warm.status_code}, {len(warm.text)} bytes")

    # Step 2: DataTables serverSide expects draw/start/length. draw is just a
    # correlation id the server echoes back; any int works.
    params = {"draw": 1, "start": 0, "length": page_size}
    resp = sess.get(RESULTS_URL, params=params, headers={"X-Requested-With": "XMLHttpRequest"}, timeout=30)

    # Be loud about failures — a silent 404 in a probe is worse than no probe.
    if resp.status_code != 200:
        print(f"[fetch] FAILED: HTTP {resp.status_code}")
        print(resp.text[:500])
        sys.exit(1)

    data = resp.json()
    print(f"[fetch] GET ?draw=1&start=0&length={page_size} -> 200")
    print(f"        recordsTotal   = {data.get('recordsTotal')}")
    print(f"        recordsFiltered= {data.get('recordsFiltered')}")
    print(f"        rows returned  = {len(data.get('data', []))}")
    return data


def show_sample(data: dict) -> None:
    """Pretty-print one row so we can eyeball field names + French integrity."""
    rows = data.get("data", [])
    if not rows:
        print("[sample] no rows")
        return
    print("\n--- sample row (first) ---")
    print(json.dumps(rows[0], ensure_ascii=False, indent=2))

    # Quick French-accent integrity check on whatever text fields exist.
    row = rows[0]
    lot = row.get("lot") or {}
    texts = {
        "lot.title_fr": lot.get("title_fr"),
        "lot.tender.title_fr": (lot.get("tender") or {}).get("title_fr"),
        "org.name_fr": ((lot.get("tender") or {}).get("organization") or {}).get("name_fr"),
    }
    print("\n--- text / accent check ---")
    for k, v in texts.items():
        if v is None:
            continue
        # Flag replacement chars / mojibake that would fail the client's UTF-8 gate.
        bad = "???" in str(v) or "\ufffd" in str(v)
        flag = "  <-- MOJIBAKE" if bad else ""
        print(f"  {k:24} = {str(v)[:80]}{flag}")


def main() -> None:
    data = probe(page_size=2)
    show_sample(data)

    # Persist the raw sample so the Proposal's claims are auditable.
    out = Path(__file__).parent / "sample_response.json"
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[saved] {out}  (attach this as evidence)")


if __name__ == "__main__":
    main()
