# Step 13: The API (the trained model on Modal)

| Part | File | Status |
|---|---|---|
| Server | `scripts/api_modal.py` | **deployed** 2026-12-16 after the OK (URL in `.env` as `CV_JOB_API_URL`). Check after the deploy: `/health` OK, one `/match` 200 after a cold start of 85 s. Deployed again on 2026-12-16 with `POST /warmup` (step 14), same URL |
| Test | `scripts/test_api.py` | 4 runs on 2026-12-16; the last run passed all checks. About $0.35 for all four (estimate from the GPU container times, about 20 minutes) |

The app sends one CV and one job ad. The API answers with the trained model's JSON (score, fit,
skills, languages, tip), the same JSON as in step 11. The model is the merged model of step 11
(`cv-job-models:/qwen35-4b-cv-merged`), run with vLLM 0.35.0 on one **L4** GPU.

## How it works

One Modal app with two parts. Since 2026-12-16 it is `cv-job-api-eu`, in Modal's EU region (doc 16);
the first app, `cv-job-api`, ran in the US. The numbers in this doc were measured in the US:

| Part | Runs on | What it does |
|---|---|---|
| **api** (the front) | a small CPU container (0.25 core, 1 GiB) | checks the API key and the input, builds the prompt exactly as in training, counts its tokens, applies the limits, then asks the model |
| **Model** | one L4 GPU (+ 2 CPU cores, 8 GiB) | vLLM with the merged model. Answers up to 8 requests at the same time (vLLM batches them) |

A wrong key, a bad input or a too long text is answered by the front **without starting the GPU**.
`/health` never starts the GPU either. Both parts **sleep after 5 minutes** without requests (no
cost while asleep) and never run more than **1 container** each.

The prompt is built exactly as in training (`scripts/make_train_data.py`):

- system message: `config/system_prompt.txt`. At start, the front checks that it is the same as the copy
  saved with the model.
- user message: `Today: <Month Year>\n\nCV:\n<cv_text>\n\nJob:\n<job_title>\n<job_description>`
  (each text stripped). The month is the current month in UTC, in English (`December 2026`).
- the chat template with `enable_thinking=False`. The prompt ends with the empty thinking block.
- greedy decoding, at most 512 new tokens, stop at `<|im_end|>`.

Check: the API's prompt for the 5 test pairs has the same SHA-256 as step 11's prompt (5 of 5).
On the Mac, all 600 test prompts rebuilt this way are the same as step 11's.

## Calling the API

`modal deploy` prints the URL: `https://<workspace>--cv-job-api-eu-api.eu-west.modal.run` (the US app, stopped 2026-12-16:
`https://<workspace>--cv-job-api-api.us-east.modal.run`).
(`modal serve` gives a temporary URL with `-dev` in it.) Put it in `.env` as `CV_JOB_API_URL`.

### `POST /match`

Header `Authorization: Bearer <key>`, body JSON:

| Field | What |
|---|---|
| `cv_text` | the CV as plain text |
| `job_title` | the job title |
| `job_description` | the full text of the job ad |

```bash
curl -L --max-time 300 -X POST "$CV_JOB_API_URL/match" \
  -H "Authorization: Bearer $CV_JOB_API_KEY" -H "Content-Type: application/json" \
  -d '{"cv_text": "...", "job_title": "DevOps Engineer (m/w/d)", "job_description": "..."}'
```

```python
import requests   # or any HTTP client that follows redirects
r = requests.post(f"{url}/match", headers={"Authorization": f"Bearer {key}"}, timeout=300,
                  json={"cv_text": cv, "job_title": title, "job_description": description})
answer = r.json()   # r.status_code 200: the answer; otherwise {"error": ...}
```

**Answer (200)**: the model's JSON with the 8 keys in the training order. This is a real answer
from the test (pair cv_0138_4, teacher: 85 good):

```json
{"score": 86, "fit": "good",
 "matching_skills": ["Linux", "CI/CD", "Build Automation", "Monitoring", "Python", "Git", "Jenkins", "Docker"],
 "missing_skills": ["Release Management", "C/C++", "Rust", "GCC", "Ethernet"],
 "experience": "About 8 years of DevOps and cloud engineering work with CI/CD, Linux administration and monitoring fits the multi-year DevOps requirement, though dedicated software development experience is not shown.",
 "german": {"needed": "B2 required", "cv_has": "C2", "ok": true},
 "english": {"needed": "B2 required", "cv_has": "C1", "ok": true},
 "tip": "Your DevOps, CI/CD, Linux and monitoring background fits this role well. ..."}
```

If the prompt has more than 4,000 tokens, the answer has a 9th key, `"warning"`: `"Long input: the
prompt has 4,932 tokens. The model was trained on prompts of up to about 3,000 tokens, so this answer
may be less accurate."`

Before it answers, the API checks the model's JSON: exactly the 8 keys; `score` a whole number 0–100;
`fit` good / medium / bad; the skills lists of text; `experience` and `tip` not empty; `german` and
`english` with `needed`, `cv_has` (text) and `ok` (true / false). If the first answer fails the check,
the model tries **once more**. A greedy retry would give the same answer, so the second try samples
a little (temperature 0.3). If that also fails: error 502. In the tests no retry was needed.

**Response headers** (for the app's logs): `X-Request-Id`, `X-Prompt-Tokens`, `X-Output-Tokens`,
`X-Attempts` (1 or 2), `X-Model-Seconds`, `X-Model-Load-Seconds` (how long the model container took to
start), `X-Prompt-SHA256` (first 16 hex characters).

**Errors** always have the form `{"error": "<text for people>"}`:

| Status | When |
|---|---|
| 400 | the body is not JSON |
| 401 | no key or a wrong key |
| 413 | `Please shorten the CV or the job ad.` The prompt has more than 7,500 tokens (also gives `prompt_tokens` and `max_prompt_tokens`), a field has more than 100,000 characters, or the body is over 1 MB |
| 422 | a field is missing, empty or not text (gives `required`) |
| 502 | the model gave no valid JSON, even after one retry |
| 503 | the model is not available (for example, Modal has no L4 free) |
| 504 | the model needed more than 60 seconds, or did not start in time |
| 500 | any other error |

### `POST /warmup`

Header `Authorization: Bearer <key>` as for `/match`; no body needed. Added in step 14
(doc/14_backend.md). It starts the GPU container **without waiting for it** and answers at once
`202 {"status": "warming"}` (0.06 s in the server; plus 5–12 s if the front itself was asleep). The model
then loads in the background (77 s in the test) and, as always, sleeps 5 minutes after its last
request. Without the key: 401, and nothing starts. Errors: 503 if Modal cannot start the call.

The public page does not call it directly: the Edge Function `cv-match` (step 14) calls it at most once
per 5 minutes and 50 times a day.

### `GET /health`

No key needed. Answers `{"status": "ok", "model": "qwen35-4b-cv-merged", "gpu": "L4", "limits": {...}}`.
It only shows that the front is running. It does **not** start or check the GPU.

## Limits

| Limit | Value | Why |
|---|---|---|
| prompt up to 4,000 tokens | normal answer | training prompts: up to about 3,000 tokens; step 12 still worked at 3,918 |
| 4,001–7,500 tokens | answer + `warning` | longer than anything the model was trained or tested on |
| over 7,500 tokens | 413, no answer | 7,500 + 512 answer tokens fit the model length of 8,192 |
| answer | at most 512 tokens | answers have about 160–190 tokens |
| time per request | 60 s of model time, both tries together | does **not** count the cold start or the wait in the queue |
| at the same time | 8 requests on the GPU | more wait in Modal's queue |
| containers | at most 1 front + 1 GPU | cost safety |

The token count is the whole prompt: system message, CV, job ad and chat template. As a rule of
thumb, 1 token is about 4 characters. So 4,000 tokens ≈ 15,000 characters of CV + job ad together,
and 7,500 ≈ 29,000.

Strings that are special tokens of the model (`<|im_start|>`, `<|im_end|>`, `<think>`, ... 33 in all)
are **removed from the input** before the prompt is built. They are never in a real CV, and they
would let a text end the user message early and write its own "answer". No training text contains one.

## Cold start

When the API has slept (5 minutes without requests), the first request starts the GPU container
and waits for it.

| Start | Model container loads | First request in all |
|---|---|---|
| the very first ever (vLLM compiles the model) | 246 s | 259 s |
| after sleeping (the compile is cached) | **72 s** (once 96 s) | **82 s** |
| the front only (`/health` after sleep) | – | 5–12 s |

Where the 246 s of the first start went: Python and vLLM imports about 80 s, weights 12 s,
`torch.compile` 134 s, kernel warm-up 16 s, CUDA graphs 2 s. The compile result is kept in the Volume
`cv-job-vllm-cache`, so later starts skip it. After a vLLM upgrade or a change of the model settings,
the first start compiles again.

**What the app should do:**

- Set the HTTP timeout to **at least 5 minutes** and follow redirects. Modal answers a request that
  takes over 150 seconds with a `303` redirect to the result (curl needs `-L`; Python's `requests`
  and `urllib` follow it).
- Show "the matcher is waking up, about 1–2 minutes" when an answer takes longer than about 10 s.
- If no answer comes within the timeout, send the same request again: it is safe and gives the same
  answer. In 1 of 4 test runs, the answer of a first request (107 s) never reached the client, though
  the server had sent it. The next request was answered normally.
- To hide the wait: call `/warmup` when a user starts, for example on opening the CV upload page
  (added in step 14; the page does it through the Edge Function `cv-match`). The real request then
  often finds the model awake.

Ways to shorten or avoid the cold start (not done): keep one container always awake
(`min_containers=1`: about $0.90 per hour, about $650 per month), or Modal's memory / GPU snapshots
(not tested with vLLM 0.35).

## Speed (L4)

| | seconds |
|---|---|
| one answer, model awake, one at a time (median of 5) | **7.0** (6.2–7.3) |
| of which the model | 6.4 (5.8–6.9); the rest is the front and the network |
| 5 answers at the same time, all 5 | **8.9** (1.8 per answer) |
| long input (4,932 tokens) | 9.1 |
| too long input, rejected by the front (GPU asleep) | 0.5 |

The L4 is about 5 times slower per answer than the A100 of step 11 (1.4 s). Writing the answer
takes most of the time: about 35 ms per token, about 180 tokens. Requests at the same time hardly slow
each other down. Busy, one L4 can give about 500 answers per hour one at a time, or about 2,000 with 5 at
the same time.

## Cost

Prices: `modal billing rates`, 2026-12-16. L4 $0.74 per hour, CPU $0.0473 per core-hour, memory
$0.008 per GiB-hour. Modal bills CPU and memory on the higher of the request and the use.

| While awake | per hour | per second |
|---|---|---|
| GPU container: L4 + 2 cores + 8 GiB | **$0.90** | $0.00025 |
| front: 0.25 core + 1 GiB | $0.02 | $0.0000055 |
| asleep | **$0** | |

| Cost per answer | |
|---|---|
| busy, one at a time (7.0 s) | **$0.0017** |
| busy, 5 at the same time (1.8 s each) | **$0.0004** |
| one lone request after sleeping: cold start 82 s + answer + 5 min until sleep | **$0.10** |

Light use costs more per answer because of the **5 minutes awake after the last request**: each
"session" costs about $0.10 plus $0.0017 per answer. Example: 20 sessions a day with 10 answers each
≈ 20 × (82 + 10 × 7 + 300) s × $0.00025 ≈ $2.30 a day, about $68 a month. The same 200 answers
in one go would cost about $0.45. The waiting time (`IDLE_S` in the script) can be made shorter to
save money, but then more users meet a cold start.

**Upper limit:** with at most one GPU container, the API can never cost more than about $0.90 per
hour, about $22 per day, even under heavy use. Requests without the key cannot start the GPU.
Also: the model in the Volume (9.3 GB) costs about $0.80 per month for storage, as since step 11.

Modal's free monthly credit is on modal.com/pricing.

## Answers: the test

`.venv/bin/python scripts/test_api.py --url <URL>` on 5 test pairs (2 good, 2 medium, 1 bad by the
teacher; seed 3407). The test pairs were never used in training. Last run (2026-12-16, all checks OK):

| pair | teacher | API | diff | fit same | matching skills F1 | missing skills F1 | languages same |
|---|---|---|---|---|---|---|---|
| cv_0138_4 | 85 good | 86 good | +1 | yes | 0.94 | 0.91 | yes |
| cv_0905_3 | 84 good | 88 good | +4 | yes | 1.00 | 0.82 | yes |
| cv_0227_4 | 46 medium | 42 medium | −4 | yes | 0.91 | 0.91 | yes |
| cv_0666_5 | 54 medium | 58 medium | +4 | yes | 1.00 | 1.00 | yes |
| cv_0403_1 | 28 bad | 30 bad | +2 | yes | 1.00 | 0.93 | yes |

Mean score difference 3 points, fit 5 of 5, every answer valid with the 8 keys in order, no retry.
This matches step 11 (mean error 3.0 on 600 pairs).

**Same answer every time?**

- **One request at a time: yes.** The same pair, once cold and once warm, gave word for word the same
  answer. That needed vLLM's prefix caching **off**. With it on (run 2), the repeat reused cached
  prompt state and the wording changed (the score did not). Turning it off cost no visible time
  (median 7.3 s with it, 7.0 s without).
- **Several at the same time: almost.** Requests in one batch are computed a little differently, so a
  greedy answer can take another word. Seen: the score moved by 2 points in 3 of 10 answers, and the fit
  stayed the same.
- **The same as step 11 (A100): almost.** The prompt is the same. The answer was word for word the same
  in 1 of 5, and the scores were the same or 2 points apart. The L4 and the A100 round a little
  differently.

The test also checks: `/health`; no key and a wrong key → 401; missing fields → 422; a text of 9,594
tokens → 413 in 0.5 s while the GPU sleeps; a text of 4,932 tokens → an answer with `warning`.
Since step 14 also `/warmup` without a key → 401 (this check was added after the runs above; `/warmup`
itself was tested with `modal serve` and through the Edge Function, doc/14_backend.md).

## Privacy and safety

- **The key** is a random 43-character string. It is in the Modal Secret `cv-job-api-key`
  (`CV_JOB_API_KEY`) and, for the test script, in `.env` (in `.gitignore`). Never in git. The front
  compares it in constant time. **New key:**
  `modal secret create cv-job-api-key CV_JOB_API_KEY=<new> --force`, update `.env`, then `modal deploy`
  again so that running containers pick it up.
- **Logs**: one JSON line per request with only the lengths (characters, tokens), times, status and
  the number of tries. Never a CV, job or answer text. On errors only the error type is logged, because
  a message could quote the input. Checked: no 30-character piece of the 5 test CVs or job ads is
  anywhere in the server log.
- vLLM's request logging is off. vLLM's usage statistics are off (`VLLM_NO_USAGE_STATS`, `DO_NOT_TRACK`).
- No `/docs` page. The model Volume is mounted read-only.
- **Where the data goes:** the texts are processed by Modal, a US company. The first app
  (`cv-job-api`) entered Modal in `us-east`, and the GPU could be in any Modal region. CVs are
  personal data, so **doc 16** moved the API to the EU: `region="eu"` and `routing_region="eu-west"`
  (Dublin), as a new app `cv-job-api-eu`, deployed 2026-12-16 (1.15 × the price; cold start 110 s
  instead of 82 s). Modal keeps the inputs and outputs of every call for up to 7 days, in any region
  (doc 16).

## How to run

```bash
.venv/bin/modal serve scripts/api_modal.py                   # temporary URL (…-dev…), until Ctrl+C
.venv/bin/python scripts/test_api.py --url <URL>             # full test: 2-5 minutes, about $0.10
.venv/bin/python scripts/test_api.py --url <URL> --cold-only # one request: time a cold start again
.venv/bin/modal deploy scripts/api_modal.py                  # permanent URL (after the OK)
.venv/bin/modal app stop cv-job-api-eu                       # switch the deployed API off
```

Run the full test while the model sleeps (a fresh `modal serve`, or 5 minutes after the last request),
so the first request measures the cold start. Changes to the script while `modal serve` runs reload
the app and stop the GPU container. Once, a request then waited 147 s for the new front container
(with at most 1 container, the new one waits for the old one to stop).

## Where things are

| What | Where |
|---|---|
| server | `scripts/api_modal.py` (app `cv-job-api-eu`; before 2026-12-16 `cv-job-api` in the US) |
| test | `scripts/test_api.py` |
| the model | Volume `cv-job-models`: `/qwen35-4b-cv-merged/` (step 11), mounted read-only |
| compile cache (faster cold starts) | Volume `cv-job-vllm-cache` |
| the key | Modal Secret `cv-job-api-key`; `.env` (`CV_JOB_API_KEY`, `CV_JOB_API_URL`) |
| test results | `data/api/test_report.md`, `data/api/test_results.json` (last run); `data/api/test_report_run2_prefix_cache.md` (the run with prefix caching on) |

## Known limits

- **The cold start**: 82 s after sleeping. A user who comes first waits that long. Show a message, or
  wake the model early.
- **L4 speed**: 7 s per answer, 5 times the A100's 1.4 s. An A10G ($0.99 per hour) or 8-bit weights would be
  faster, but neither was tested.
- **The month in the prompt**: the model was trained only with `Today: December 2026`. From January
  2027, the API writes the new month, as asked. Experience is counted up to "today", so that is right,
  but the model has never seen another month. Check a few answers in January.
- **Long inputs** over 4,000 tokens get a warning. Above 3,918 tokens (step 12) the model was never
  checked against the teacher.
- **One lost answer** in 4 test runs: a 107 s request whose answer did not arrive. The app should
  ask again after its timeout (see Cold start).
- vLLM 0.35 warns `Passing raw prompts to InputProcessor is deprecated`. This is harmless now; a future vLLM
  version may need the prompt in another form.
