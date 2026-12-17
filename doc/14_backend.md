# Step 14: The backend (a Supabase Edge Function in front of the Modal API)

| Part | Where | Status |
|---|---|---|
| Edge Function `cv-match` | project bewerber-cockpit: `supabase/functions/cv-match/` | **deployed** 2026-12-16 (version 2) after the OK |
| Counter table `cv_match_usage` | bewerber-cockpit: `supabase/migrations/20261216082313_cv_match_usage.sql` | in the hosted database (`supabase db push`, 2026-12-16) |
| `POST /warmup` in the Modal API | `scripts/api_modal.py` | **deployed** 2026-12-16 (`modal deploy`; same URL as before) |
| Test | `scripts/test_backend.py` | local and deployed on 2026-12-16; the last deployed run passed 15 of 15 checks |

The web page (next step) will never call Modal itself. It calls the Edge Function `cv-match` in the
existing Supabase project bewerber-cockpit. The function checks the input, counts the check, and only
then asks the Modal API of step 13. So the Modal key stays on the server, and the number of checks
per day (and with it the GPU cost) has a hard limit.

```
page (GitHub Pages)  ──►  Supabase Edge Function cv-match  ──►  Modal API /match, /warmup (step 13)
                             │
                             └─ table cv_match_usage (only counts and times)
```

Nothing else in bewerber-cockpit was changed, apart from 4 added lines in `supabase/config.toml`
(`[functions.cv-match]`, `verify_jwt = false`) and 4 in `supabase/functions/.env.example` (the two
secrets). The changes there are **not committed**. Note: every push to `main` of bewerber-cockpit
deploys all its Edge Functions (`.github/workflows/deploy.yml`), so also `cv-match`; the migration is
not part of that (it is applied by hand with `supabase db push`, done).

## Calling it

`POST https://<project-ref>.supabase.co/functions/v1/cv-match` (the project URL is
`VITE_SUPABASE_URL` in bewerber-cockpit's `.env.hosted`), header `apikey: <publishable key>` (the
project's public key `sb_publishable_...`, the same one the bewerber-cockpit page uses; it keeps
random scanners out, it is not a secret). No login.

| `action` | body | answer |
|---|---|---|
| `match` | `{"action": "match", "cv_text": ..., "job_title": ..., "job_description": ...}` | **200**: the model's JSON from step 13, unchanged (8 keys, sometimes a 9th, `warning`). Header `X-Request-Id` = Modal's request id |
| `warmup` | `{"action": "warmup"}` | **200** `{"status": "warming"}`, or `{"status": "skipped", "reason": "recent" \| "limit_warmup" \| "limit_total"}` |

```js
const r = await fetch(`${SUPABASE_URL}/functions/v1/cv-match`, {
  method: 'POST',
  headers: { apikey: PUBLISHABLE_KEY, 'Content-Type': 'application/json' },
  body: JSON.stringify({ action: 'match', cv_text, job_title, job_description }),
  signal: AbortSignal.timeout(160_000),
})
const data = await r.json()   // r.ok: the answer; otherwise { error, message }
```

**Errors** always have the form `{"error": "<code>", "message": "<text for people>"}`. The page can show
`message` as it is, or its own text per `code`:

| Status | `error` | `message` | When |
|---|---|---|---|
| 413 | `too_long` | Please shorten the CV or the job ad. Each may have up to 15,000 characters (28,000 together), the job title up to 300. | a text is over its limit (also gives `fields` and `limits`), the body is over 200 KB, or Modal counted more than 7,500 tokens (then also `prompt_tokens`, `max_prompt_tokens`) |
| 422 | `missing_fields` | Please paste the CV, the job title and the job ad. | a field is missing or empty (gives `fields`) |
| 429 | `limit_ip` | You have used your 5 checks for today. Please come back tomorrow. | this visitor had 5 checks today. Header `Retry-After`: seconds until midnight in Berlin |
| 429 | `limit_total` | This demo has reached its limit of 50 checks for today. Please come back tomorrow. | 50 checks today in all. `Retry-After` as above |
| 503 | `waking_up` | The matcher is waking up. This takes about 1–2 minutes. Please try again in a minute. | no answer from Modal within 140 s, Modal 503/504, or Modal not reachable. Header `Retry-After: 60` |
| 502 | `bad_answer` | The matcher did not give a valid answer. Please try again. | Modal 502 (no valid JSON even after its retry) |
| 502 | `warmup_failed` | The matcher could not be woken up. The first check may take 1–2 minutes. | `/warmup` at Modal failed |
| 503 | `unavailable` | The matcher is not available right now. Please try again later. | the secrets are missing or the Modal key is wrong (our fault: see the log) |
| 400 | `invalid_request` | The request could not be read. | not JSON, or no known `action` |
| 403 | `origin_not_allowed` | This website may not use the matcher. | called from a browser on another website |
| 405 | `method_not_allowed` | Please send a POST request. | not POST |
| 500 | `internal` | Something went wrong on our side. Please try again later. | anything else (for example the database) |
| 401 | (from Supabase) | | no or a wrong `apikey` |

**A check that fails on the server side does not count**: on `waking_up`, `bad_answer`, `unavailable`,
`internal` after the Modal call, and on Modal's own `too_long`, the function gives the check back.

## What the function does, in order

For `match` (cheapest first; nothing is counted before step 4, nothing reaches Modal before it):

1. **Body**: JSON, at most 200 KB. A bigger body is still read to the end (up to 1 MB) before the 413:
   see "What the tests found" below.
2. **Fields**: `cv_text`, `job_title`, `job_description` are text and not empty.
3. **Sizes**: CV up to 15,000 characters, job ad up to 15,000, title up to 300, all three together up
   to 28,000 (about 7,000 tokens; Modal's limit is 7,500 tokens, so Modal's own 413 is rare).
4. **Limits**: 5 checks per visitor and 50 in all per day. The day is the calendar day in Berlin.
5. **Modal** `POST /match` with the API key, at most **140 s** (Supabase ends a request without an answer
   after 150 s with a 504). Modal's JSON goes back unchanged.

For `warmup`: at most **once per 5 minutes** and **50 times a day**, for all visitors together, and not
when today's 50 checks are used up (waking the GPU then would only cost money). Without the daily cap,
a script calling every 5 minutes could keep the GPU awake all day (about $22). The function calls
Modal `POST /warmup` (at most 25 s) and does not wait for the model.

## Modal: `POST /warmup`

New in `scripts/api_modal.py`. Header `Authorization: Bearer <key>` as for `/match` (without it: 401,
and nothing starts). It starts the GPU container **without waiting for it** (`Model.ping.spawn`) and
answers `202 {"status": "warming"}` at once: 0.06 s in the server, 0.5 s at the client when the
front is awake (the front's own cold start adds 5–12 s). The model then loads in the background
(77 s in the test) and stays awake for 5 minutes after its last request, as always.

So the page should send `warmup` when a visitor opens the CV page. By the time the visitor has pasted
a CV and a job ad, the model is often awake. Checked with `modal serve`: `/warmup` at 09:31:04, model
ready at 09:32:33 (`load_seconds` 77). In the deployed test, the warmup was sent only about 10 s before
the first check, so that check still waited 87 s for the model.

## The table `cv_match_usage`

Only counts and times. Never a CV, a job ad, an answer or an IP address.

| Column | What |
|---|---|
| `day` | the calendar day in Berlin |
| `bucket` | `total` (all checks), `warmup` (GPU wake-ups) or `ip:<64 hex>` (one visitor) |
| `count` | how many that day |
| `last_at` | time of the last one (used for "once per 5 minutes") |

`<64 hex>` is the HMAC-SHA-256 of the visitor's IP address with a secret salt (the same method as the
existing rate limit of bewerber-cockpit, `_shared/http.ts` `hashIp`). The address itself is never
stored, and a check constraint refuses anything else in `bucket`. The visitor's IP comes from the
header `cf-connecting-ip` (secret `TRUSTED_IP_HEADER`, already set for bewerber-cockpit). The `ip:` rows
are deleted once their day is over; the `total` and `warmup` rows stay 90 days as a cost record. No
cron job: the function deletes the old rows when it counts.

Access: RLS on, no policy, no grants for `anon` and `authenticated`. Only the Edge Function (with the
`service_role` key, which exists only on the server) reads and writes it, through three database
functions (`security invoker`, `search_path = ''`, executable only by `service_role`):

| Function | Returns |
|---|---|
| `cv_match_take(ip_bucket)` | `ok`, `limit_ip` or `limit_total`; counts the check if `ok`. Check and count happen under one lock, so parallel requests cannot slip past the limit together |
| `cv_match_refund(ip_bucket)` | gives a failed check back |
| `cv_match_warmup_due()` | `ok` (counts the wake-up), `recent`, `limit_warmup` or `limit_total` |

Checked on the hosted project: reading the table and calling the three functions with the publishable
key all end in `permission denied` (42501). `supabase db advisors` reports nothing about them.

**Daily counts** (for the cost), in the Supabase SQL editor:
`select day, bucket, count from cv_match_usage where bucket in ('total', 'warmup') order by day desc;`

**Reset today's counts** (for example after a test):
`supabase db query --linked "delete from public.cv_match_usage where day = (now() at time zone 'Europe/Berlin')::date"`
(in bewerber-cockpit, with `SUPABASE_DB_PASSWORD` from `.env.hosted`).

## CORS

Only `https://ghassanabukhaled.github.io` (every repository page of the GitHub account) and
`http://localhost:<port>` / `http://127.0.0.1:<port>`. A browser request from any other website gets
**403 before anything runs or is counted**, and without `Access-Control-Allow-Origin`, so the browser
does not show the answer to that website either. Never `*`. Requests without an `Origin` header (curl,
servers) pass: CORS is a rule for browsers, not a protection against scripts. Against those, the
publishable key and the limits apply. The answers expose `Retry-After` and `X-Request-Id` to the page.

## Privacy

- **Logs**: one JSON line per request: action, status, error code, the lengths of the three texts,
  times, Modal's status and request id. Never a CV, a job ad, an answer, an IP address or its hash. On
  unexpected errors only the error type; for database errors the function name and the error code.
  Checked locally: none of 166 pieces of 30 characters of the test CVs and job ads is in the function
  log or in the Modal log. An example line:
  `{"fn":"cv-match","action":"match","cv_chars":2109,"title_chars":41,"job_chars":2738,"modal":200,"modal_ms":6611,"request_id":"576700d373e2","status":200,"ms":6617}`
  The hosted log is in the Supabase dashboard: Edge Functions → cv-match → Logs.
- **Secrets**: `MODAL_API_URL` (since 2026-12-16 the EU app `cv-job-api-eu`, doc 16) and
  `MODAL_API_KEY` (= `CV_JOB_API_KEY` of step 13) are Supabase secrets, set with `supabase secrets set --env-file <file>` from a temporary file that was deleted
  afterwards. Never in git, never on a command line. **New Modal key**: after the steps in doc 13, also
  `supabase secrets set MODAL_API_KEY=...` (from a file, as above).
- **Where the data goes**: the CV passes through Supabase (bewerber-cockpit's project) and Modal.
  The function stores no text. But Supabase's API gateway logs every request with the visitor's IP
  address (1 day on the Free plan, not adjustable), and Modal keeps the inputs and outputs of each
  call for up to 7 days. Supabase runs a function in the region closest to the caller unless it is
  pinned: the page pins it to Frankfurt (`forceFunctionRegion=eu-central-1`). All of this, and the
  move of the Modal API to the EU: doc 16.

## Tests

**Unit tests** (bewerber-cockpit, `supabase/functions/cv-match/handler.test.ts`, 55 tests, part of
`npm run check`): every error code and its status, that nothing is counted or sent to Modal before the
limits, that failed checks are given back, that oversized bodies are read to the end, CORS (also
look-alikes such as `https://ghassanabukhaled.github.io.evil.example`), the Modal client (timeout and
network errors are results, not exceptions), and that no log line holds a text. `npm run check`: 485
tests, lint and typecheck pass.

**Database** (local, SQL): browser roles have no access; 5 checks for one IP then `limit_ip`; a refund
frees one; another IP still gets in; at 50 in all `limit_total` for everyone and for warmups; warmup
`ok` then `recent`; after 50 warmups `limit_warmup`; a raw IP address in `bucket` is refused.

**`scripts/test_backend.py`** against the function, with 2 test pairs of step 13 (AI-generated reference labels: good and bad):

| | local (`supabase start`, model from `modal serve`) | deployed |
|---|---|---|
| warmup / second warmup right after | `warming` 1.6 s / `skipped: recent` 0.01 s | `warming` 6.1 s / `skipped: recent` 0.3 s |
| CORS: Pages origin, localhost, another website | see below / see below / 403 | 204 with the right `Allow-Origin` / 204 / 403 without `Allow-Origin` |
| no apikey, unknown action, missing fields | 401, 400, 422 | 401, 400, 422 |
| CV of 15,001 characters | 413 in 0.01 s | 413 in 0.3 s |
| body over 200 KB | 413 | 413 (after the fix below) |
| cv_0138_4 (reference label 85 good) | **86 good**, 6.6 s (model awake) | **86 good**, 87.2 s (cold start) |
| cv_0403_1 (reference label 28 bad) | **30 bad**, 6.6 s | **30 bad**, 7.7 s |
| rate limit | 5 answers, then 429 `limit_ip`, `Retry-After` 52,005 s | 5 answers, then 429 `limit_ip`, `Retry-After` 50,695 s |
| checks | 10 of 14 (the 4 CORS header checks: see below) | **15 of 15** |

The answers are the same as in step 13 (skills F1 0.94 / 0.91 and 1.00 / 0.93). Locally, also with
Modal unreachable: 503 `waking_up` with `Retry-After: 60`, and the check was given back (count 0
afterwards); at 50 in all: 429 `limit_total`, and warmup `skipped: limit_total`; a failed wake-up: 502
`warmup_failed`. After each deployed run, today's rows were deleted (the counts were exactly 5 for the
IP, 5 in all and 1 warmup: the ~50 refused calls did not count).

## What the tests found

- **Hosted Supabase sometimes never answers a request whose body the function did not read.** The
  first deployed run had one failure: a body of 210 KB got a 503 from the platform instead of the 413.
  The shared helper `readJson` refuses a body by its declared length without reading it. Repeated:
  bodies of 190 KB (read in full, then refused for their characters) got their 413 8 of 8 times; bodies
  of 210 KB (refused unread) only 4 of 8 times, the other 4 got no answer within 20 s. `cv-match` now
  reads its own body (`readBody` in `handler.ts`): an oversized body is read to the end, up to 1 MB,
  and dropped. After that: 12 of 12 (210 KB) and 6 of 6 (900 KB) answered 413 within 1.3 s. The other
  functions of bewerber-cockpit still use `readJson` (limit 10 KB) and may have the same problem with
  oversized bodies; they were not changed.
- **Locally, the API gateway (Kong 2.8.1 of `supabase start`) answers CORS itself**: preflights never
  reach the function (200 instead of 204), and every answer gets `Access-Control-Allow-Origin: *`. So
  the CORS headers can only be checked on the deployed function (they are right there).
  `test_backend.py --local` shows those checks as INFO.
- **`supabase start` failed** because bewerber-cockpit's `supabase/.temp/rest-version` (written by
  `supabase link`) asks for PostgREST `v17.1`, an image that exists neither on public.ecr.aws nor on
  Docker Hub. It started after moving that file away for the start (and back afterwards).
- **`modal serve` stopped with Ctrl+C / kill does not always stop the app**: it stayed "ephemeral" with
  2 containers until `modal app stop -y <app id>`.

## Cost

About **$0.40** for all tests (estimate from the time the GPU was awake: `modal serve` about 10 minutes,
two deployed runs about 8 minutes each, at $0.90 per hour). Supabase: free plan, nothing extra.

In use, the limits cap the cost: at most 50 checks and 50 warmups a day. A session (the model loads,
about 80 s, then stays awake 5 minutes) costs about $0.10, plus $0.0017 per answer (doc 13). Normally a
warmup and the checks after it share one session. Worst case, every warmup and every check comes alone,
more than 5 minutes apart: 100 sessions, about **$10 a day**. Typical: a few sessions, well under $1.

## How to run

In bewerber-cockpit:

```bash
npm run check                                            # lint, typecheck, unit tests (with cv-match)
supabase start                                           # local stack (Docker); see the PostgREST note above
supabase migration up --local                            # the table, if the local database is older
supabase functions serve --env-file <file>               # <file>: MODAL_API_URL, MODAL_API_KEY (not in git)
supabase db push                                         # migration → hosted (SUPABASE_DB_PASSWORD from .env.hosted)
supabase secrets set --env-file <file>                   # MODAL_API_URL, MODAL_API_KEY → hosted
supabase functions deploy cv-match                       # only this function
```

In it-job-ads:

```bash
.venv/bin/modal deploy scripts/api_modal.py              # the Modal API with /warmup
.venv/bin/python scripts/test_backend.py --url http://127.0.0.1:54321/functions/v1/cv-match --apikey <local key> --local
.venv/bin/python scripts/test_backend.py --url https://<project-ref>.supabase.co/functions/v1/cv-match --apikey <publishable key> --label deployed
```

The local publishable key is printed by `supabase status`. The test uses up to 5 checks of this
computer's IP and of the 50 per day: reset today's counts afterwards (see the table section).
Results: `data/api/backend_test_local.json`, `data/api/backend_test_deployed.json` (no CV or job
text).

## For the web page (next step)

- Send `{"action": "warmup"}` when the CV page opens. Ignore its answer.
- Client timeout at least **160 s**. After about 10 s without an answer, show "The matcher is waking up,
  about 1–2 minutes".
- On 503 `waking_up`: wait `Retry-After` (60 s) and ask again (it does not use up a check).
- On 429: show `message`; no more checks today.
- Show `message` for every other error. Keep the CV in the page, so the visitor does not lose it.
- Check the lengths in the page as well (15,000 / 300 / 15,000, 28,000 together), so that the visitor
  sees the limit while typing.

## Known limits

- **One IP, 5 checks**: visitors behind the same address (an office, a mobile network) share them.
- **The 50 per day are for everybody**: one visitor with many IP addresses can use them up for the day.
  The cost stays capped.
- **The day is Berlin's**; `Retry-After` is off by an hour on the two days the clocks change.
- **Warmup is shared**: a second visitor within 5 minutes gets `skipped: recent`; the model is then
  already awake or loading.
- A body **declared larger than 1 MB** is refused without being read, so on the hosted platform it may
  get no answer (see "What the tests found"). The page never sends one.
- A **first start ever** after a vLLM change takes about 260 s (doc 13), longer than the 140 s: the
  visitor then gets `waking_up` once or twice.
