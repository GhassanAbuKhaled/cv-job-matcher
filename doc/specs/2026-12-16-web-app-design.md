# Design: the web page (step 15)

Status: draft for approval, 2026-12-16. Updated with the user's answers to the builder check
(privacy at launch: B, licence: MIT, no Impressum).

## Why

The page is a portfolio piece. Its first readers are **recruiters and hiring managers**, its second
**job seekers, especially internationals**, who try it with their own CV. The one thing a visitor
should take away:

> "This developer built and shipped a complete, responsible AI product end to end."

So the page has to work at once (no long first wait, fast on mobile), look modern and careful, show
how the whole thing was built with the real numbers, and visibly treat the visitor's CV with care.

## Goals

- A visitor can check a CV against a job: PDF drop or pasted text, job title and job ad.
- The CV is cleaned in the browser (name, email, phone, address) and the visitor sees, and can edit,
  exactly what will be sent, then agrees before anything is sent.
- The answer of the model (step 13, through the Edge Function of step 14) is shown as a clear,
  animated result.
- A recruiter can see a full result in a few seconds with one click ("Try an example"), without a
  cold start and without using a check.
- "How it was built" and "About this project" tell the story with the key numbers and link to the
  GitHub repo, LinkedIn and an email contact.
- English, German, Arabic (right to left). Dark and light mode. Fully responsive.
- A GitHub Actions workflow deploys `web/` to GitHub Pages.
- **At launch, only the example works** (the user's decision, see "Launch mode"). The own-CV input is
  built and tested, but switched off until the user's GDPR check.

## Non-goals

- No login, no accounts, no saving of CVs or results anywhere (also not in `localStorage`).
- No translation of the model's own sentences (`experience`, `tip`, the language `needed` texts): they
  stay English, with a small note in German and Arabic.
- No change to the backend (bewerber-cockpit's `cv-match`, the Modal API).
- No OCR for scanned PDFs.
- No Impressum for now (the user's decision).

## Anti-goals (would make this a failure even if it works)

- A first impression of waiting: a spinner for 80 s on the first click of a recruiter.
- A page that claims more than the data says (e.g. "bias-free", "perfect accuracy"). Every number on
  the page comes from the docs of steps 1–14.
- Sending anything identifying by surprise, or a saved answer passed off as a live one.
- Any key, `.env` or `data/` file in git.
- A slow, heavy first load (pdf.js or big fonts on the first paint).

## Constraints

- **Backend** (doc/14_backend.md): `POST <SUPABASE_URL>/functions/v1/cv-match`, header
  `apikey: <publishable key>`, body `{"action": "warmup"}` or
  `{"action": "match", "cv_text", "job_title", "job_description"}`. Errors are
  `{"error": <code>, "message": <text>}`; the full table is in doc 14. CORS allows only
  `https://ghassanabukhaled.github.io` and `http://localhost:<port>` / `http://127.0.0.1:<port>`.
- **Limits**: CV and job ad up to 15,000 characters each, title up to 300, all three together up to
  28,000. 5 checks per visitor and 50 in all per day (Berlin day). Client timeout at least 160 s.
- **Cold start**: about 80 s after 5 minutes without requests; about 7 s per answer when awake.
- **The answer**: `score` 0–100, `fit` good / medium / bad, `matching_skills`, `missing_skills`,
  `experience`, `german` and `english` (`needed`, `cv_has`, `ok`), `tip`, sometimes `warning`.
- **Keys**: the user said no key is ever committed. The Supabase URL and the publishable key are read
  from build-time env vars (`VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY`): locally from
  `web/.env.local` (gitignored), in GitHub Actions from repository secrets. (The publishable key is
  public by design and ends up in the built JavaScript; it is just not stored in git.) The Modal URL
  and key are never part of the page.
- **Repo**: `it-job-ads` is not a git repo yet. It will become the public repo
  `GhassanAbuKhaled/cv-job-matcher` (renamed from `it-job-ads` at deploy, the user's decision); the page then
  lives at `https://ghassanabukhaled.github.io/cv-job-matcher/`.
  `data/`, `.env`, `.venv/`, `__pycache__/`, `.github/modernize/` (a tool's runtime files),
  `web/node_modules/`, `web/dist/` and `web/.env*.local` must be ignored. A secret scan runs before
  the first push.
- **Cost**: the user wants to OK every real call to the deployed backend in this step (each wakes a
  GPU, about $0.10 per cold session).

## Approaches considered

What "Try an example" does (decided by the user: **A**).

| | What happens | Trade-off |
|---|---|---|
| **A. Instant saved answer** (chosen) | One click fills a made-up CV and a real job ad. "Check" shows a saved real answer of the model for exactly this pair after a short (~2.5 s) step animation. A clear label says it is a saved answer, with a **"Run it live"** button; editing any text turns the example into a normal live check. | No cold start, no cost, no check used. Needs an honest label. |
| B. Always live | The example is sent like any other check. | A real demo, but a recruiter may wait 80 s, and each click uses one of the 50 checks of the day. |

Privacy at launch (decided by the user: **B**).

| | What | Trade-off |
|---|---|---|
| A. Own CVs live, with a full privacy notice | needs the user's name and contact as the one responsible; GDPR check (Modal's data processing agreement) still open | job seekers can use it at once, legal side not yet checked |
| **B. Example only** (chosen) | upload and paste are hidden behind a "coming soon" note; "Run it live" works only with the example; a short privacy notice; the full notice of A is written in doc 15 and switched on later | no CV data of visitors at all; job seekers must wait |
| C. Consent + US note only | as first planned | quickest, but against the "check GDPR first" note of docs 13 and 14 |

Page structure: one scrolling page with anchors (no router), so GitHub Pages needs no SPA tricks and
the story reads top to bottom. Translations: own small dictionaries instead of an i18n library (three
languages, a few hundred strings, smaller bundle). Both are the builder's calls, accepted by the user.

## Launch mode: example only

One build-time switch, `VITE_OWN_CV` (`on` / anything else = off, default off; set as a repository
variable in GitHub Actions):

| | off (launch) | on (after the GDPR check) |
|---|---|---|
| checker | shows the example (CV preview with the "Removed: …" chips, job title, job ad), read only, and a **"Coming soon: check your own CV"** note (it waits for a privacy review) | PDF drop, paste, editable preview, as described below |
| "Check the fit" | "Show the example result" (saved answer, nothing sent) | the live check (with consent) |
| "Run it live" | sends only the example text, after the consent box | as off, plus any own text |
| hero button "Check my CV" | scrolls to the checker and its "coming soon" note | scrolls to the input |
| privacy notice | the short notice (below) | the full notice of doc 15 |
| warmup | sent when the visitor clicks "Try an example" (builder's call: waking the GPU for every page view of a recruiter who never runs a live check would cost up to ~$5 a day for nothing) | sent when the page opens, as asked |

With the switch off, the own-CV code (pdf.js, the input forms) is not in the bundle that loads first
(pdf.js is lazy anyway).

## The page, top to bottom

```
┌ header: logo/name · nav (Try it · How it was built · About) · EN/DE/AR · ☀/☾ ┐
│ HERO   "Does your CV fit the job?"  one line on what it is                    │
│        [ Try an example ]  [ Check my CV ]   small: 3 facts (4B model,         │
│        error 3.0, runs on a GPU in the US)                                     │
├ CHECKER (two cards side by side on desktop, stacked on mobile)                 ┤
│  CV: drop zone (PDF) / textarea         Job: title + description              │
│  character counters                                                           │
│  [ Review what will be sent ]                                                 │
│  PREVIEW: editable text, removed parts listed ("removed: 1 email, 1 phone…")  │
│  ☐ consent  ·  note: processed on servers in the US                          │
│  [ Check the fit ]                                                            │
├ LOADING: 3 steps with ticks                                                   ┤
├ RESULT                                                                        ┤
│  (score ring 86) [good fit]       "saved answer" label + [Run it live]        │
│  matching ● ● ● ●   missing ● ●                                               │
│  German: needed B2 · you C2 ✓     English: needed B2 · you C1 ✓               │
│  Experience card                   Tip card                                   │
├ HOW IT WAS BUILT: 5 steps with numbers                                        ┤
├ ABOUT: the exam (3 headline numbers), fairness, responsible by design, links  ┤
└ footer: GitHub · LinkedIn · Email                                             ┘
```

### Header

Name/logo, anchor nav, language switch (EN / DE / AR), theme switch. First language: the browser
language if it is de or ar, else en; theme: the system setting; both can be changed and are kept in
`localStorage` (only these two settings).

### Hero

A headline, one line, the two buttons. "Try an example" fills the checker and scrolls to it.
Three small facts under the buttons. A soft animated gradient background; nothing heavy.

### Input

- **CV**: a drop zone that takes a PDF (click or drag) and a textarea for pasted text. A PDF is read in
  the browser with pdf.js (loaded only when the first PDF arrives); its text goes into the textarea, so
  the visitor can see and fix it. A PDF without text (a scan) gives a clear message: paste the text
  instead. Only `.pdf`; up to 10 MB.
- **Job**: title (one line) and description (textarea).
- Live character counters with the limits of doc 14 (15,000 / 300 / 15,000, 28,000 together); over a
  limit, the counter turns red and the button is off.

### Cleaning and preview

On "Review what will be sent", the page cleans the CV and shows the result in an **editable** text box.
That box holds exactly what is sent; the job title and job ad are shown below it as they will be sent.

| What | How it is found | Becomes |
|---|---|---|
| name | the first non-empty line, if it looks like a name (2–4 words, letters, no digits; a Markdown `#` is allowed); lines like `Name: …`; then every other place in the CV where that same name appears | `[NAME]` (the placeholder the model saw in training: every training CV starts with `# [NAME]`) |
| email | address pattern | removed |
| phone | phone-number pattern (+49, 0…, spaces, `/`, `-`, `( )`), not dates or years | removed |
| address | a street with number (`…straße 12`, `…str. 3`, `…weg`, `…allee`, `…platz`, `…gasse`, `…ring`, `…damm`, also English `… Street/Road/Ave`) and a postal code + city (`80331 München`) | removed |
| profile links (builder's call) | linkedin / xing / github / personal URLs | removed |
| date of birth (builder's call) | lines like `Geburtsdatum`, `geboren am`, `Date of birth` | removed |

A line that becomes empty is dropped. Above the box: "Removed: 1 name, 1 email, 1 phone, 1 address"
(as chips). A short note says the rules can miss something and the visitor should check the box.
Changing the CV or job above resets the preview.

Then the **consent checkbox** ("I agree that this text is sent for the check. It goes through a
server in the EU (Supabase, Frankfurt) to the AI on servers in the US (Modal). Neither stores it.")
and the note on US servers. The check button is off until the box is ticked. (Checked: the Supabase
project `bewerber-cockpit` is in Central EU (Frankfurt); Modal is in the US, doc 13.)

**The example and consent** (builder's call, from the review): "Try an example" fills the form **and
runs the cleaning at once**, so the preview and the "Removed: …" chips are shown, and scrolls to the
checker. For the unchanged example, "Check the fit" works **without** the consent box, because
nothing is sent; the button then reads "Show the example result". Consent is asked for "Run it live"
and as soon as any text is changed. So a recruiter needs 2 clicks: "Try an example", "Show the
example result".

### Warmup

It sends `{"action": "warmup"}` once (see "Launch mode" for when) and remembers the time and the
answer. It never shows an error for it.

### Loading steps

A stepper with three steps, in this order, each with a tick when done:

1. "Waking up the AI… (~1 min)"
2. "Reading your CV…"
3. "Comparing…"

Rules (the page cannot see inside the request, so the steps follow time and the warmup):

- If the warmup answered `warming` less than 85 s ago, step 1 stays active, with a progress bar,
  until 85 s after the warmup. Otherwise step 1 ticks at once.
- Step 2 then runs for about 2 s; step 3 stays active until the answer comes.
- If step 3 has waited 15 s, a line appears under it: the AI may still be starting, up to 2 minutes.
- A `503 waking_up` answer: wait `Retry-After` (60 s) and send again, at most 2 times, with step 1
  active again. It does not use up a check (doc 14).
- An elapsed-time counter is shown after 10 s. A Cancel button stops the wait.
- Saved example: the three steps tick through in about 2.5 s.

### Result

- **Score**: a ring that fills from 0 to the score, the number counting up with it; the colour and a
  badge follow `fit`: good = green, medium = yellow/amber, bad = red (with the words, not only colour).
- **Skills**: chips, matching in green (✓), missing in red (✕).
- **German and English**: two cards each with "needed" (the model's text), "you have" and ok / not ok.
- **Experience** and **Tip**: two cards with the model's sentences.
- `warning`, if present: a small notice above the cards.
- Under the result: "This is an estimate by an AI model, not a hiring decision." In DE/AR also: "The
  model writes its sentences in English."
- **Saved answer** (example): a label "Saved answer, made by the trained model for this example" and a
  **Run it live** button that sends the same text as a real check (it asks for the consent box first).
- Errors: the `message` of the backend in a calm card, with the text kept in the form. 429: no more
  checks today, and the example still works. Network error or the 160 s timeout: one "Try again"
  button (doc 13: sending the same request again is safe).

### The example

- **CV**: test CV `cv_0138` (Senior DevOps Engineer, German, made up in step 6), with a made-up name and
  contact lines put on top so the cleaning has something to show: `Erika Mustermann`,
  `erika.mustermann@example.com`, `+49 151 00000000`, `Musterstraße 1, 80331 München`. After cleaning,
  it is the CV text of step 6 (starting with `# [NAME]`).
- **Job**: the ad of pair `cv_0138_4`, "DevOps & Developer Infrastructure (m/w/d)" (a real ad of the
  Bundesagentur für Arbeit), with the employer's name taken out ("Cs2 ITEC" → "wir", "Warum Cs2?" →
  "Warum wir?").
- **Saved answer**: for the screenshots, the answer of the same trained model for this pair from the
  exam of step 11 (score 86, good; reference label 85). After the one live check the user approves, it is
  replaced by the deployed API's answer for exactly the example text as shown.
- The example counts as "unchanged" as long as the CV preview, title and job ad are byte for byte the
  example; then "Check" shows the saved answer. Any change makes it a live check.

### How it was built

Five steps as a timeline (vertical on mobile, horizontal or zig-zag on desktop), each with an icon,
one plain sentence and its numbers:

| Step | Numbers |
|---|---|
| **Data** | 1,000 German IT job ads from the Bundesagentur für Arbeit → 839 IT ads after cleaning and fact extraction with an AI model; 1,200 made-up CVs (200 deliberately messy); 6,000 CV–job pairs |
| **AI labels + review** | The project author labeled all 6,000 pairs with a large AI model and checked a sample by hand |
| **Training** | Qwen3.5-4B with LoRA (r 16) on 5,400 pairs, 2 epochs, 66 minutes on one A100: about $2.60 |
| **Exam** | 600 pairs the model never saw: mean error 3.0 points (untrained model 12.8), same fit as the AI-generated labels 92.3% (42.7%), skills F1 0.90; new kinds of CVs and new jobs: 3.5 and 88% |
| **API** | vLLM on one L4 GPU at Modal, ~7 s per answer, ~80 s from sleep; a Supabase Edge Function in front with a daily limit; nothing stored |

The builder checks each number against doc 1–14 before it goes on the page.

### About this project

- **The exam** as three big numbers (animated count-up on scroll): mean error **3.0**, **92%** same fit,
  fairness gap **+1.8** points (AI-label reference +2.0).
- **Fairness**, in plain words: German and international candidates with the same skills get almost
  the same scores, and the trained model's gap (+1.8 points, same skill band) is not larger than the
  AI-label reference gap (+2.0). Names are never part of the input (`[NAME]` in training and on this page). Say
  that the test set is small (120 CVs), so gaps move by a few points.
- **Responsible by design**: name and contact removed in the browser; preview and consent; nothing
  stored, logs hold only lengths; daily limits cap the cost; key on the server only.
- **Links**: GitHub repo `https://github.com/GhassanAbuKhaled/cv-job-matcher`, LinkedIn
  `https://www.linkedin.com/in/ghassanabukhaled`, email.

### Privacy notice

A "Privacy" link in the footer opens a dialog (EN / DE / AR). The **short notice** (launch):

- **Who**: Ghassan Abu Khaled, contact through the email link (no postal address, no Impressum yet).
- **Hosting**: the page is served by GitHub Pages (GitHub, USA); GitHub gets the visitor's IP address
  to deliver the page (GitHub's own privacy statement, linked).
- **No cookies, no tracking, no analytics**, fonts served from the page itself. `localStorage` holds only
  the language and the theme.
- **"Run it live" and "Try an example"**: the page calls a function at Supabase (EU, Frankfurt). For the
  daily limit, the visitor's IP address is turned into a salted hash (HMAC-SHA-256); the address itself
  is not stored, and the hash is deleted when the day ends (Berlin). The example text goes on to the AI
  at Modal (USA); it is not stored there, and the logs hold only lengths and times (doc 14).
- **Only the example text** is sent; no text of the visitor at all.
- Rights (access, deletion, complaint to a supervisory authority) and the email contact.

The **full notice** for own CVs (option A) is written in doc 15, in EN, DE and AR, and is also in the
page's code, shown only when `VITE_OWN_CV` is on. It adds: the CV and job texts (what, why, where,
that they are not stored), consent as the legal basis and how to withdraw it, transfer to the USA
(Modal), and the in-browser cleaning. It is marked in doc 15 as a draft to check before switching on.

### Email link

The address is never in the HTML or as one string in the JavaScript bundle. It is put together from
parts in JavaScript when the visitor clicks (or on mount into the `href` only, never as visible text in
the static HTML). The address is the Gmail address of the user's portfolio site.

## Design direction

- Calm and modern: a soft gradient (indigo → violet → teal) behind the hero, cards with light borders
  and a subtle blur, generous spacing, rounded corners. Both themes designed, not just inverted.
- Fit colours green / amber / red that pass contrast in both themes.
- Fonts: a clean sans for Latin text (e.g. Inter) and an Arabic sans (e.g. IBM Plex Sans Arabic),
  self-hosted, only the weights used; the Arabic font is loaded only for Arabic.
- Motion with framer-motion: fade/slide-in on scroll, score ring and count-up, chips one after another.
  All motion respects `prefers-reduced-motion`.
- Right to left for Arabic: `dir="rtl"` on `<html>`, logical CSS (start/end), icons that point a way are
  mirrored. CV and job texts keep their own direction (`dir="auto"`).
- Mobile first. Target: good Lighthouse scores (performance and accessibility ≥ 90 on mobile).

## Tech

- Vite + React + TypeScript + Tailwind, framer-motion, lucide-react, pdfjs-dist (lazy). Versions: current
  stable at build time.
- `vite.config.ts` with `base: './'`, so the build works under any repo path.
- No backend code. All in `web/`.
- GitHub Actions: `.github/workflows/pages.yml`, on push to `main` when `web/**` or the workflow
  changes (and by hand): Node LTS, `npm ci`, `npm run build` in `web/` with the two env vars from
  repository secrets, upload `web/dist`, deploy to Pages.

## Testing

- Unit tests (Vitest) for the cleaning rules (names, emails, phones, addresses, dates that are not
  phones, a CV without contact data stays unchanged) and for the "example unchanged" check.
- Local run with a **mock** of `cv-match` (warmup, the saved answer, each error code), so every state
  can be shown without a real call. Screenshots of: hero (light, dark), checker in launch mode
  ("coming soon"), loading, result with the "saved answer" label, an error, How it was built, About,
  the privacy dialog, mobile, Arabic (RTL), German; and once with `VITE_OWN_CV=on` (input, preview,
  consent), so the switched-off part is seen too.
- **One real check** from `localhost`, only after the user's OK (uses 1 of today's checks, about $0.10).
  Its answer becomes the saved answer of the example.
- `npm run build` must pass with no TypeScript errors; check the bundle size of the first load.

## Order of work and approvals

1. Build `web/`, tests, the workflow, `doc/15_web_app.md` (in the plain style of the other docs), and a
   root `README.md` for recruiters who open the repo: what it is, the link to the page, the five steps
   with the key numbers, and a table of the docs 01–15 (builder's call, from the review). The Edge
   Function `cv-match` stays in bewerber-cockpit (not committed there); the README and the page
   describe it and link doc 14. Nothing in bewerber-cockpit changes. A root `LICENSE`: MIT, © 2026
   Ghassan Abu Khaled (the user's decision).
2. Local screenshots with the mock → show the user.
3. One real check → after the user's OK.
4. Deploy: `git init`, `.gitignore`, secret scan, create the public repo, push, repository secrets,
   Pages on → only after the user's OK.

## Left to the builder

Exact copy and translations, colours, fonts, icons, component structure, the cleaning regexes (with
tests), the mock, animation details, and the layout of the timeline.
