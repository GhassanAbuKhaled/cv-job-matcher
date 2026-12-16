#!/usr/bin/env python3
"""Download German IT job ads from the Arbeitsagentur Jobsuche API.

Saves each ad raw (no cleaning) as one JSON line in data/raw/jobs_raw.jsonl.
Ads already in that file (same refnr) are skipped, so a stopped run can simply
be started again.

    python3 download_jobs.py --limit 5    # test run: 5 new ads
    python3 download_jobs.py              # full run

API docs: https://github.com/bundesAPI/jobsuche-api
Checked against the live API on 2026-12-15: /pc/v4/jobs answers 403, so the
search uses /pc/v6/jobs (same header and parameters). The full text comes from
/pc/v4/jobdetails/{base64(refnr)}, field "stellenangebotsBeschreibung".
"""

import argparse
import base64
import http.client
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service"
SEARCH_URL = BASE + "/pc/v6/jobs"
DETAILS_URL = BASE + "/pc/v4/jobdetails/{code}"
PUBLIC_URL = "https://www.arbeitsagentur.de/jobsuche/jobdetail/{refnr}"
HEADERS = {
    "X-API-Key": "jobboerse-jobsuche",
    "Accept": "application/json",
    "User-Agent": "it-job-ads-downloader/1.0",
}

# category: (how many ads, search keywords)
CATEGORIES = {
    "Frontend": (200, ["Frontend Entwickler", "React", "Angular", "Frontend Developer", "Vue"]),
    "Backend": (200, ["Backend Entwickler", "Java", "Python"]),
    "Mobile": (150, ["iOS", "Android", "React Native"]),
    "Fullstack": (150, ["Fullstack Entwickler", "Full Stack", "Fullstack Developer"]),
    "Data / AI": (150, ["Data Scientist", "Machine Learning"]),
    "DevOps": (150, ["DevOps", "Cloud Engineer"]),
}
CITIES = [
    "Berlin", "München", "Hamburg", "Frankfurt", "Köln", "Stuttgart",
    "Düsseldorf", "Leipzig", "Hannover", "Nürnberg", "Dresden", "Karlsruhe", "Darmstadt",
]

PAGE_SIZE = 50
MIN_INTERVAL = 1.0  # seconds between two requests (max 1 request per second)
MAX_RETRIES = 5
MAX_FAILURES_IN_A_ROW = 10  # then the API is probably down: stop, rerun later

OUT_FILE = Path(__file__).resolve().parent / "data" / "raw" / "jobs_raw.jsonl"


def log(msg):
    print(msg, flush=True)


class ApiError(Exception):
    pass


class Api:
    """GET requests with a global rate limit and retries."""

    def __init__(self):
        self._last_request = 0.0
        self.failures_in_a_row = 0

    def get_json(self, url):
        """Return the parsed JSON, or None for 404 (ad no longer exists)."""
        for attempt in range(1, MAX_RETRIES + 1):
            wait = self._last_request + MIN_INTERVAL - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._last_request = time.monotonic()

            retry_after = None
            try:
                req = urllib.request.Request(url, headers=HEADERS)
                with urllib.request.urlopen(req, timeout=30) as resp:
                    data = json.load(resp)
                self.failures_in_a_row = 0
                return data
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    self.failures_in_a_row = 0
                    return None
                if e.code == 400:
                    raise ApiError(f"HTTP 400 for {url}") from e
                error = f"HTTP {e.code}"
                retry_after = e.headers.get("Retry-After")
            except (OSError, http.client.HTTPException, ValueError) as e:
                # network errors, timeouts, broken or non-JSON responses
                error = f"{type(e).__name__}: {e}"

            if attempt == MAX_RETRIES:
                break
            delay = min(60, 2**attempt)
            if retry_after and retry_after.isdigit():
                delay = max(delay, min(300, int(retry_after)))
            log(f"  ! {error}, retry {attempt}/{MAX_RETRIES - 1} in {delay}s")
            time.sleep(delay)

        self.failures_in_a_row += 1
        raise ApiError(f"{error} after {MAX_RETRIES} tries: {url}")

    def search(self, keyword, city, page):
        params = {
            "was": keyword,
            "wo": city,
            "angebotsart": 1,
            "page": page,
            "size": PAGE_SIZE,
        }
        return self.get_json(SEARCH_URL + "?" + urllib.parse.urlencode(params))

    def details(self, refnr):
        code = base64.b64encode(refnr.encode("utf-8")).decode("ascii")
        return self.get_json(DETAILS_URL.format(code=urllib.parse.quote(code, safe="")))


class Search:
    """One keyword + city search, read page by page."""

    def __init__(self, keyword, city):
        self.keyword = keyword
        self.city = city
        self.page = 0
        self.buffer = []
        self.done = False

    def next_hit(self, api):
        if not self.buffer and not self.done:
            self.page += 1
            try:
                data = api.search(self.keyword, self.city, self.page) or {}
            except ApiError as e:
                log(f"  ! search '{self.keyword}' in {self.city} failed, skipping it: {e}")
                data = {}
            hits = data.get("ergebnisliste") or []
            total = int(data.get("maxErgebnisse") or 0)
            self.buffer = list(hits)
            if len(hits) < PAGE_SIZE or self.page * PAGE_SIZE >= total:
                self.done = True
        return self.buffer.pop(0) if self.buffer else None


def candidates(api, keywords):
    """Yield (keyword, search hit), taking turns over all keyword x city searches,
    so the ads of a category come from all keywords and cities."""
    searches = [Search(kw, city) for kw in keywords for city in CITIES]
    while searches:
        for s in list(searches):
            hit = s.next_hit(api)
            if hit is None:
                searches.remove(s)
            else:
                yield s.keyword, hit


def load_saved(path):
    """Return (set of saved refnrs, number of saved ads per category)."""
    seen, counts = set(), {cat: 0 for cat in CATEGORIES}
    if not path.exists():
        return seen, counts
    with path.open(encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                log(f"  ! line {n} of {path.name} is broken (run stopped mid-write?), ignoring it")
                continue
            seen.add(rec["refnr"])
            if rec.get("category") in counts:
                counts[rec["category"]] += 1
    # a line cut off by a crash must not run into the next ad
    with path.open("rb") as f:
        f.seek(0, 2)
        if f.tell() > 0:
            f.seek(-1, 2)
            ends_with_newline = f.read(1) == b"\n"
    if path.stat().st_size > 0 and not ends_with_newline:
        with path.open("a", encoding="utf-8") as f:
            f.write("\n")
    return seen, counts


def first_location(ad):
    locations = ad.get("stellenlokationen") or []
    return (locations[0].get("adresse") or {}) if locations else {}


def build_record(refnr, category, keyword, hit, details):
    return {
        "refnr": refnr,
        "title": details.get("stellenangebotsTitel") or hit.get("stellenangebotsTitel"),
        "employer": details.get("firma") or hit.get("firma"),
        "city": first_location(details).get("ort") or first_location(hit).get("ort"),
        "category": category,
        "search_keyword": keyword,
        "published_date": (
            details.get("datumErsteVeroeffentlichung")
            or hit.get("datumErsteVeroeffentlichung")
            or (hit.get("veroeffentlichungszeitraum") or {}).get("von")
        ),
        "url": PUBLIC_URL.format(refnr=refnr),
        "full_description": details.get("stellenangebotsBeschreibung"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--limit", type=int, help="stop after this many new ads (for a test run)")
    args = parser.parse_args()

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    seen, counts = load_saved(OUT_FILE)
    log(f"Already saved: {len(seen)} ads " + str(counts))

    api = Api()
    streams = {
        cat: candidates(api, keywords)
        for cat, (target, keywords) in CATEGORIES.items()
        if counts[cat] < target
    }
    new = skipped = 0
    start = time.monotonic()

    try:
        with OUT_FILE.open("a", encoding="utf-8") as out:
            # take turns over the categories: one new ad each per round
            while streams and not (args.limit is not None and new >= args.limit):
                for cat in list(streams):
                    if args.limit is not None and new >= args.limit:
                        break
                    if api.failures_in_a_row >= MAX_FAILURES_IN_A_ROW:
                        raise ApiError(f"{MAX_FAILURES_IN_A_ROW} failed requests in a row")
                    target = CATEGORIES[cat][0]
                    saved_one = False
                    for keyword, hit in streams[cat]:
                        refnr = hit.get("referenznummer") or hit.get("refnr")
                        if not refnr or refnr in seen:
                            continue
                        seen.add(refnr)
                        try:
                            details = api.details(refnr)
                        except ApiError as e:
                            log(f"  ! details for {refnr} failed, skipping it: {e}")
                            skipped += 1
                            continue
                        if not details or not details.get("stellenangebotsBeschreibung"):
                            log(f"  - {refnr}: no ad or no description, skipping it")
                            skipped += 1
                            continue
                        rec = build_record(refnr, cat, keyword, hit, details)
                        out.write(json.dumps(rec, ensure_ascii=False) + "\n")
                        out.flush()
                        counts[cat] += 1
                        new += 1
                        saved_one = True
                        log(f"[{cat} {counts[cat]}/{target}] {refnr} | {rec['title']} | "
                            f"{rec['employer']} | {rec['city']} (via '{keyword}')")
                        break
                    if not saved_one:
                        log(f"  ! {cat}: no more search results, stopping at {counts[cat]}/{target}")
                        del streams[cat]
                    elif counts[cat] >= target:
                        del streams[cat]
    except KeyboardInterrupt:
        log("\nStopped. Start again to continue where it stopped.")
    except ApiError as e:
        log(f"\nStopped: {e}. Start again later to continue.")

    minutes = (time.monotonic() - start) / 60
    log(f"\nNew ads: {new}, skipped: {skipped}, time: {minutes:.1f} min")
    log("Per category: " + ", ".join(f"{c} {counts[c]}/{t}" for c, (t, _) in CATEGORIES.items()))
    log(f"File: {OUT_FILE}")


if __name__ == "__main__":
    sys.exit(main())
