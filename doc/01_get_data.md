# Step 1: Get the data

Script: `download_jobs.py`
Output: `data/raw/jobs_raw.jsonl` (1,000 job ads, raw, no cleaning)

The script downloads German IT job ads from the job search API of the Bundesagentur für Arbeit
and saves each ad as one JSON line.

## How to run

```bash
python3 download_jobs.py --limit 5    # test run: 5 new ads
python3 download_jobs.py              # full run
```

Only the Python standard library is used, so nothing has to be installed.

The script can be stopped at any time (Ctrl+C) and started again: ads that are already in the
file (same `refnr`) are skipped, and every category continues from its current count.

## API

Docs: https://github.com/bundesAPI/jobsuche-api

| What | Endpoint |
|---|---|
| Search (list of ads) | `GET https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v6/jobs` |
| Details (full text) | `GET https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v4/jobdetails/{base64(refnr)}` |

- Header for both: `X-API-Key: jobboerse-jobsuche`
- Search parameters: `was` (keyword), `wo` (city), `angebotsart=1` (employment), `page`, `size=50`
- The details endpoint takes the reference number encoded in Base64,
  e.g. `10001-1003921312-S` → `MTAwMDEtMTAwMzkyMTMxMi1T`.
- The full text is in the field `stellenangebotsBeschreibung`.

**Why v6 and not v4 for the search:** `/pc/v4/jobs` answered **403** when this was built
(2026-12-15). `/pc/v6/jobs` takes the same header and parameters, but the response is different:
the ads are in `ergebnisliste`, and the reference number is `referenznummer`.

## What is downloaded

| Category | Ads | Keywords |
|---|---|---|
| Frontend | 200 | Frontend Entwickler, React, Angular, Frontend Developer, Vue |
| Backend | 200 | Backend Entwickler, Java, Python |
| Mobile | 150 | iOS, Android, React Native |
| Fullstack | 150 | Fullstack Entwickler, Full Stack, Fullstack Developer |
| Data / AI | 150 | Data Scientist, Machine Learning |
| DevOps | 150 | DevOps, Cloud Engineer |

Cities: Berlin, München, Hamburg, Frankfurt, Köln, Stuttgart, Düsseldorf, Leipzig, Hannover,
Nürnberg, Dresden, Karlsruhe, Darmstadt.

**Order:** the script takes turns over the categories (one new ad each per round), and inside a
category over every keyword × city search. So if it stops early, every category, keyword and
city already has some ads.

## Output format

One JSON object per line:

| Field | Source in the API | Note |
|---|---|---|
| `refnr` | `referenznummer` | unique ID of the ad |
| `title` | `stellenangebotsTitel` | |
| `employer` | `firma` | |
| `city` | `stellenlokationen[0].adresse.ort` | first listed work location of the ad, not the searched city |
| `category` | from the script | the category whose search found the ad first |
| `search_keyword` | from the script | the keyword that found the ad |
| `published_date` | `datumErsteVeroeffentlichung` | first publication |
| `url` | built | `https://www.arbeitsagentur.de/jobsuche/jobdetail/{refnr}` |
| `full_description` | `stellenangebotsBeschreibung` | raw text, unchanged |

## Rules

- **Rate limit:** at most 1 request per second (search and details together, retries included).
- **Retries:** network errors, timeouts, HTTP 429/5xx and broken JSON are retried up to 4 times
  with growing waits (2, 4, 8, 16 s; the `Retry-After` header is respected). HTTP 404 means
  the ad is gone and it is skipped.
- **Stop when the API is down:** after 10 failed requests in a row the script stops cleanly.
  Start it again later.
- **No double ads:** an ad that several searches find is saved once, under the first category
  that found it.
- **Ads without a description** are skipped and do not count toward a category.
- **Safe file writes:** each line is written and flushed on its own. A line cut off by a crash
  is ignored on the next start.

## Result

| Run | Change | New ads | Time |
|---|---|---|---|
| Test | 5 ads | 5 | 12 s |
| 1 | first 6 cities, first keywords | 862 | 15.8 min |
| 2 | + 4 keywords (Frontend Developer, Vue, Full Stack, Fullstack Developer), + 7 cities | 133 | 3.9 min |

In run 1, Frontend (138/200) and Fullstack (79/150) ran out of search results: there were not
enough matching ads for these keywords in the first six cities. After run 2, every category was
full: **1,000 ads**, all with a description. No request failed and no ad was skipped.

"TypeScript" was tested as a keyword and not used: it is too loose, because backend jobs
mention it too.

## Known limits

- The search also returns ads from nearby towns (e.g. Bonn for Köln, Eschborn for Frankfurt).
- `city` is the first location of an ad. An ad found in Berlin can say "Jena" if Jena is
  listed first.
- The keyword search is not exact. A few ads are not IT jobs at all (e.g. a care assistant
  found by a Frontend search).
- Some ads are old: publication dates go back to 2021.
- `data/` is in `.gitignore`. The data is not meant for the repository.
