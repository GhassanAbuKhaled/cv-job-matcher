# Step 15: The web page (GitHub Pages)

| Part | Where | Status |
|---|---|---|
| Web page | `web/` (Vite, React, TypeScript, Tailwind, framer-motion) | **live** at https://ghassanabukhaled.github.io/cv-job-matcher/ since 2026-12-16 |
| Deploy workflow | `.github/workflows/pages.yml` | runs on every push to `web/**`; first run 2026-12-16: 134 tests passed, deployed |
| The example's saved answer | `web/src/example/saved_answer.json` | the deployed API's answer, 2026-12-16 (the one real check, below) |
| Own CVs (upload, paste) | `web/src/components/checker/OwnInput.tsx`, `web/src/lib/pdf.ts` | built and tested, **switched off** (`VITE_OWN_CV`) until the steps of doc 16 |
| Privacy notice | the "Privacy" dialog in the footer | short notice live (first version); both notices rewritten after the GDPR check, **not yet live**: doc 16 |

The page lets anyone try the model of steps 1–14 in the browser. It never calls Modal itself: it calls
the Edge Function `cv-match` of step 14, which checks the input, counts the check and only then asks
the Modal API of step 13.

```
page (GitHub Pages)  ──►  Supabase Edge Function cv-match (EU, Frankfurt)  ──►  Modal API (EU since 2026-12-16, doc 16)
  │ removes name and contact in the browser
  │ shows exactly what is sent
  └ asks for consent before any text is sent
```

## Launch mode: example only

One build-time switch, `VITE_OWN_CV` (`on`, or anything else = off; default off). In GitHub Actions it
is a repository **variable** (not a secret).

| | off (launch) | on (after the GDPR check) |
|---|---|---|
| checker | the example (cleaned CV with the "Removed in your browser" chips, job title, job ad), read only, and a "Checking your own CV is coming soon" note | PDF drop, paste, title and ad, editable preview |
| check button | "Show the example result": the saved answer, no text sent | the live check, after the consent box |
| "Run it live" | sends only the example text, after the consent box | the same; own texts go through the check button |
| hero button "Check my CV" | scrolls to the checker and its "coming soon" note | scrolls to the input |
| privacy notice | the short notice | the full notice (below) |
| warmup | sent when the visitor clicks "Try an example" | sent when the page opens |

The warmup waits for "Try an example" in launch mode because waking the GPU for every page view of a
recruiter who never runs a live check would cost money for nothing. With the switch off, the own-CV
forms and pdf.js are not in the code that loads first (`OwnInput-*.js` and `pdf-*.js` are separate
files, loaded only when the switch is on and a PDF is dropped).

A recruiter needs two clicks: **Try an example** (fills and cleans the example, scrolls to it) and
**Show the example result** (about 2.5 s of steps, then the saved answer). The answer is labelled
"Saved answer, made by the trained model for this example", with **Run it live** below it.

## The example

| Part | Source |
|---|---|
| CV | test CV `cv_0138` of step 6 (Senior DevOps Engineer, made up), as in the training data: it starts with `# [NAME]`. The page shows it with a made-up name, email, phone and street (Erika Mustermann, `example.com`, a `+49 151 0000…` number, Musterstraße 1, 80331 München), so the cleaning has something to remove: its result is byte for byte the step-6 text (a test checks this). |
| Job | ad `13645-283945-S` (DevOps & Developer Infrastructure) from the Bundesagentur für Arbeit, with the employer's name taken out ("Warum Cs2?" → "Warum wir?", "Cs2 ITEC bietet" → "Wir bieten"). |
| Saved answer | the deployed API's answer for this pair, 2026-12-16 (the one real check, below): score 86, good fit. Before that it was the step-11 exam answer for `cv_0138_4`, with the same score and fit. |

The files are in `web/src/example/`. Editing any text of the example turns it into a normal live
check (own-CV mode only).

## The one real check (2026-12-16)

One live check from the local page (`npm run dev` with `web/.env.local`, no fake backend), after the
user's OK, exactly as a visitor would do it:

| Step | What happened |
|---|---|
| "Try an example" | `warmup` → **200** `{"status": "warming"}` (the answer took 10.4 s) |
| "Show the example result", then a wait of 90 s | nothing sent |
| consent box, "Run it live" | one `match` (2,109 + 41 + 2,733 characters) → **200** after **9.4 s**, `X-Request-Id` `73088847ef16` |

In all: 1 warmup and 1 match request; no `waking_up`, no retry. It used 1 of the 5 checks of this IP
address and 1 of the 50 of the day.

The answer is valid (8 keys, no `warning`) and is now the example's saved answer. Compared with the
step-11 exam answer for the same pair:

| | Step 11 (exam) | Deployed API |
|---|---|---|
| score, fit | 86, good | 86, good |
| experience, German, English | — | the same text |
| matching skills | 9 (Linux, CI/CD, Build Automation, Monitoring, Python, Unix, Git, Jenkins, Docker) | 8: the same without Unix |
| missing skills | 4 (C/C++, Rust, GCC, Ethernet) | 5: Release Management added |
| tip | — | reworded, same advice (release and build automation, C/C++ or Rust) |

So the deployed model (vLLM on the L4, doc 13) gives the same score and fit as in the exam. The
decoding is greedy in both; the small differences in the skill lists and the tip's wording come from
the L4 and the A100 rounding a little differently in bfloat16, as doc 13 found ("The same as step 11
(A100): almost").

## Cleaning in the browser

`web/src/lib/redact.ts`, run on "Review what will be sent" and on "Try an example". The result goes
into an editable box that holds exactly what is sent.

| What | How it is found | Becomes |
|---|---|---|
| name | a `Name:` line, or the first line (after a title like `Lebenslauf`) if it looks like a name (2–5 words of letters, 2–4 main words, particles like `von`/`al` allowed, no job or organisation words); then every place in the CV where that name appears, as whole words | `[NAME]`, the placeholder of the training data |
| email | address pattern | removed |
| phone | `+49…`, `0…`, `(0…)` with spaces, `/`, `-`, `( )`; at least 7 digits; never a date range like `01/2018 – 07/2021` | removed |
| address | a street with a number (`…straße 12`, `…str. 3`, `…weg`, `…allee`, `…platz`, `…gasse`, `…ring`, `…damm`, `Am …`, `Im …`, English `Street`, `Road`, `Ave`…), followed by a separator, a postal code or the line end; a postal code with a city at the start of a line or after a separator | removed (an address over two lines counts once) |
| profile links | `http(s)://…`, `www.…`, `linkedin.com/…`, `xing.com/…`, `github.com/…`, `gitlab.com/…` | removed |
| date of birth | lines with `Geburtsdatum`, `geboren am`, `Date of birth`… | the line is removed |

A line that is left with only labels (`Tel.:`, `E-Mail:`, `Adresse:`, `LinkedIn:`…) or separators is
dropped. The chips above the box count what was removed.

**Limits:** the rules work on patterns, so they can miss things (a name in an unusual place, a
nickname, an address without a number, a phone number written in words) and, rarely, remove too much.
That is why the box is editable and the page says to check it. A name is only found on the first
line (or the line after a title such as `Lebenslauf`) or after `Name:`.

## Loading

Three steps, in this order: "Waking up the AI… (~1 min)", "Reading your CV…", "Comparing…". The page
cannot see inside the request, so the steps follow the clock and the warmup (`web/src/lib/loading.ts`):

- If the warmup was sent less than 85 s ago and answered `warming` (or has not answered yet: its
  first answer took 10 s in the real check), step 1 stays active with a progress bar until 85 s after
  the warmup was sent. Otherwise it ticks at once.
- Step 2 runs for 2 s, then step 3 stays active until the answer comes. After 15 s on step 3 a line
  says the AI may still be starting (up to 2 minutes).
- An elapsed-time counter appears after 10 s; a Cancel button stops the wait. Screen readers hear
  only the active step (and the slow hint), not the seconds; keyboard focus moves to the heading.
- `503 waking_up`: the page waits `Retry-After` (60 s) and sends again, at most 2 times, with step 1
  active again. This does not use up a check (doc 14).
- The page gives up after 160 s (the backend's limit is 140 s). Sending the same check again is safe.
- A second click while a check runs is ignored, so a double click never uses two checks.
- The saved example ticks through the three steps in about 2.5 s under the heading "Showing the saved
  answer" (a live check says "Checking"); no text is sent.

Errors show a calm card: the page's own text for each code of doc 14 (in the page's language), the
backend's `message` for an unknown code. "Try again" appears only where sending again can help
(network, timeout, `waking_up`, `bad_answer`, `internal`…), not for the daily limits or a too-long
text. When the example was checked, the error card also offers the saved example; with own text it
does not, because loading the example would replace that text.

## The result

An animated score ring with the fit badge (good = green, medium = amber, bad = red, always with the
words), matching skills (green, ✓) and missing skills (red, ✕), German and English cards (needed, you
have, fits or not), experience and tip. Under it: "This is an estimate by an AI model, not a hiring
decision." The model writes its sentences in English; in German and Arabic a note says so. The
labels around them are translated (English, German, Arabic right to left).

## How to run

```bash
cd web
npm install
VITE_MOCK=on npm run dev           # fake backend, no keys: http://localhost:5173/?mock=cold
VITE_OWN_CV=on VITE_MOCK=on npm run dev   # the same with own CVs switched on
npm test                           # Vitest: 156 tests
npm run typecheck && npm run lint
npm run build                      # web/dist
```

`?mock=` scenarios (dev only; the fake is not in the production build): `warm` (default, answer after
7 s), `cold` (30 s), `waking` (one `503 waking_up`, then the answer), `limit` (`429 limit_ip`), `bad`
(`502 bad_answer`), `html` (a `504` HTML page), `network` (no connection).

| Variable | Where the value comes from | Where it is set |
|---|---|---|
| `VITE_SUPABASE_URL` | bewerber-cockpit's `.env.hosted` (the project URL) | `web/.env.local` locally; repository **secret** in GitHub |
| `VITE_SUPABASE_PUBLISHABLE_KEY` | bewerber-cockpit's `.env.hosted` (`sb_publishable_…`, a public key) | as above |
| `VITE_OWN_CV` | `on` to switch own CVs on | `web/.env.local`; repository **variable** in GitHub |
| `VITE_MOCK` | `on` for the fake backend | dev only, never in a build |

`web/.env.example` lists them; `.env`, `web/.env` and `web/.env*.local` are gitignored. The publishable key ends up in the page
(that is what it is for: it keeps random scanners away from the function, doc 14), but it is still
kept out of git.

## Deploy

`.github/workflows/pages.yml` runs on a push to `main` that changes `web/**` or the workflow, and by
hand (`workflow_dispatch`). Job **build**: checkout, Node LTS, a check that the two secrets are set
(it fails with a clear message otherwise), `npm ci`, `npm test`, `npm run build` with the secrets and
the `VITE_OWN_CV` variable, upload `web/dist`. Job **deploy**: `actions/deploy-pages` to the
`github-pages` environment. Only the deploy job may publish (`pages: write`, `id-token: write`); the
build job, which runs third-party install scripts in `npm ci`, can only read.

Once per repository:

1. Settings → Pages → Source: **GitHub Actions**.
2. Settings → Secrets and variables → Actions → Secrets: `VITE_SUPABASE_URL`,
   `VITE_SUPABASE_PUBLISHABLE_KEY` (with `gh secret set NAME` reading the value from stdin, never on
   the command line).
3. Optional, later: Variables → `VITE_OWN_CV` = `on`.

The page lives at `https://ghassanabukhaled.github.io/cv-job-matcher/`. `cv-match` already allows the
origin `https://ghassanabukhaled.github.io` (doc 14, CORS). Vite builds with `base: './'`, so the
same build also works under another path.

Checked on the live page after the first deploy (2026-12-16): every file loads under
`/cv-job-matcher/`, `og.png` too; the console is clean; "Try an example" sent the warmup and got
**200** `{"status": "warming"}` with `Access-Control-Allow-Origin: https://ghassanabukhaled.github.io`;
the saved example shows 86; nothing is wider than the screen at 390 px. No live `match` was sent.

## Privacy

The "Privacy" link in the footer opens a dialog in the page's language. In launch mode it shows the
**short notice**; with `VITE_OWN_CV=on` it shows the **full notice**. The texts below are the page's
own (generated from `web/src/i18n/*.ts`), so this doc and the page say the same thing.

The live short notice is the version of the first deploy (see git history). Both notices were
rewritten with the facts of the GDPR check (the Modal API in the EU, Modal keeps requests up to 7
days, Supabase's request log keeps IP addresses for 1 day, the function pinned to Frankfurt). The
texts as the page will show them, in English, German and Arabic: **doc 16, section 4**. The dialog
now has its own email link, because the open dialog covers the footer.

## Switching own CVs on

See the checklist in **doc/16_own_cv_launch.md**: the Modal EU deploy, the new `MODAL_API_URL`, the
Impressum (`web/src/content/impressum.ts`; an own-CV build stops while it is empty), then the
repository variable `VITE_OWN_CV` = `on`. To switch off again, delete the variable and run the
workflow.

## Tests

`npm test` (Vitest with jsdom and Testing Library), 156 tests in 19 files (doc 16 added 22: consent,
"only your own CV", edits and locks during a check, the region pin, the Arabic button, the email link,
the Impressum):

- **cleaning**: names, emails, phones, streets, postal codes, links, dates of birth, and what must stay
  (date ranges, `24/7`, `TU Darmstadt, 64289 Darmstadt`, years); the example cleans to the step-6 text
  byte for byte;
- **API client**: a backend error with `Retry-After`, a network error, a non-JSON or HTML answer, a
  wrong-shaped answer, the 160 s timeout, cancel, the warmup once per page (pending until it answers);
  every code of doc 14 has its own text and is sorted into "Try again" or not (`errors.test.ts`);
- **loading**: the step timing, the `waking_up` retries, a double click sends once, a background tab;
- **checker**: launch mode has no input fields; the example in two clicks sends nothing; "Run it live"
  needs consent and sends exactly the example; focus moves to the loading heading; own-CV mode:
  paste, review, edit, consent, check; a change resets the preview and consent; an error keeps the
  own text; the limits;
- **result**: score, fit words, chips, empty lists, 18 long skills, "not stated", the warning, the
  saved label, error cards;
- **page**: a language or theme switch keeps the result and sends nothing; every number of "How it was
  built" and "About" is on the page and formatted for German; the email address is not in the HTML.

The numbers on the page all come from `web/src/content/facts.ts`, which names the doc of each one.

## Known limits

- **The cleaning can miss things** (see "Cleaning in the browser"); the visitor checks the box.
- **One IP, 5 checks**: visitors behind the same address share them; the 50 per day are for everybody.
- **Cold start**: about 80 s after 5 minutes without requests; the first click of a visitor may wait.
- **Model sentences are English only**; the labels are translated.
- **PDFs**: text only; a scanned PDF has no text and the page says so. Columns can come out in an odd
  order.
- **Size**: the first load is about 163 kB of gzipped JavaScript (React and framer-motion most of it)
  plus fonts. Lighthouse (mobile, local build served with gzip, 2026-12-16): performance 99,
  accessibility 100, best practices 100, SEO 100; LCP 0.8 s, blocking time 140 ms, CLS 0.
- **The hero's glow is static on purpose**: an endless animation of the blurred layer kept the main
  thread busy (10 s of blocking time on Lighthouse's mobile profile, performance 63).

## Where things are

| What | Where |
|---|---|
| The page | `web/src/App.tsx`, `web/src/components/` |
| Checker state, the check | `web/src/hooks/useChecker.ts`, `web/src/hooks/useMatch.ts` |
| Call to `cv-match`, warmup | `web/src/lib/api.ts` |
| Cleaning | `web/src/lib/redact.ts` |
| PDF text | `web/src/lib/pdf.ts` |
| Loading rules | `web/src/lib/loading.ts` |
| Fake backend (dev) | `web/src/lib/mock.ts` |
| Texts (EN, DE, AR) | `web/src/i18n/` |
| Numbers on the page | `web/src/content/facts.ts` |
| The example | `web/src/example/` |
| Deploy | `.github/workflows/pages.yml` |
| Design and plan | `doc/specs/2026-12-16-web-app-design.md`, `doc/plans/2026-12-16-web-app.md` |
