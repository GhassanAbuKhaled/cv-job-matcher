# Step 16: Switching on "check your own CV" (GDPR)

| Part | Where | Status |
|---|---|---|
| Modal API in the EU | `scripts/api_modal.py` (app `cv-job-api-eu`) | **deployed 2026-12-16**; the live function uses it since then |
| Function pinned to Frankfurt | `web/src/lib/api.ts` (`forceFunctionRegion=eu-central-1`) | done, tested; checked on the hosted project with a preflight; goes live with the web push |
| Full privacy notice (EN, DE, AR) | `web/src/i18n/*.ts` (`privacy.*`) | written with the facts below; names Ghassan Abu Khaled with the email link as the contact, no postal address (your decision, 2026-12-17) |
| Impressum (DE, EN) | `web/src/content/impressum.ts`, `web/src/components/ImpressumDialog.tsx` | built, not used: own CVs went on without it (your decision, 2026-12-17); the link stays hidden while it is empty |
| Record of processing (Art. 30), DPIA (Art. 35) | `private/` (German; git-ignored, not in the public repository) | **drafts**; you switched own CVs on (2026-12-17); the points in brackets are still to fill in |
| Fixes before launch | `web/src/hooks/useChecker.ts`, `PrivacyDialog.tsx`, `Header.tsx`, `OwnInput.tsx` | done, with tests (156 tests pass) |
| Own CVs switched on | repository variable `VITE_OWN_CV` = `on` | **switched on and pushed 2026-12-17** (tested locally first with screenshots, no live call) |

Live since 2026-12-16 (with your OK): the Modal app `cv-job-api-eu`, the Supabase secret
`MODAL_API_URL` pointing to it, and the web changes in launch mode (own CVs still off) with the new
short notice. The US app `cv-job-api` is stopped. Not live: own CVs (the repository variable).
Nothing was accepted or signed in your name.

Until that push, the live short notice said "Modal (USA)", "Neither Supabase nor Modal stores the
text" and "The address itself is not stored". The second was wrong already before the move (Modal
keeps requests up to 7 days), and so was the third (Supabase's request log keeps IP addresses for
1 day).

## Checklist

### Done (2026-12-16)

- [x] Modal can run the API in the EU: `region="eu"` (containers in the EEA) and
      `routing_region="eu-west"` (requests enter Modal in Dublin). Tested with `modal serve`: the
      URL resolves to AWS eu-west-1, the front and the L4 ran in `eu-west` (GCP), the same score and
      fit as the US API for all 5 test pairs.
- [x] `/warmup` works without `.spawn()` (Modal allows no `.spawn()` with a routing region outside
      us-east).
- [x] The page pins the Edge Function to Frankfurt. Before, Supabase ran it in the region closest to
      the visitor, so the CV of a visitor in the US would have been handled in the US.
- [x] DPAs of Modal and Supabase found: both are part of the terms, nothing to sign (details below).
- [x] Sub-processors and Data Privacy Framework status checked: neither Modal nor Supabase is
      certified; both use the EU Standard Contractual Clauses. GitHub is certified.
- [x] Log times found: Supabase's request log keeps IP addresses for 1 day (Free plan) and cannot
      be shortened; Modal keeps the inputs and outputs of every call for up to 7 days.
- [x] Full privacy notice in EN, DE and AR with these facts; the old claim "neither stores the
      text" is gone (a test checks that no notice says it again).
- [x] Impressum (DE + EN) with placeholders; the link stays hidden and an own-CV build stops until
      they are filled in.
- [x] The four fixes, and two more found on the way (see "Fixes before launch").
- [x] Own CVs switched on locally and tested with screenshots (fake backend, no live call).
- [x] **Your decisions (2026-12-16)**: Modal's 7 days are accepted for now (the notice says so in
      the short and the full version, the consent box and "Responsible by design"); the "leave out
      sensitive data" note is enough for Art. 9; email is enough as the way to contact you; the
      Impressum gets a c/o address (placeholders stay until you have it; changed on 2026-12-17, below).
- [x] **Your decision (2026-12-17)**: own CVs on **without an Impressum**. The build check that
      required it is removed. Both privacy notices name Ghassan Abu Khaled, with the page's email
      link as the contact (the same address as the footer's link), and give no postal address. The
      Impressum code stays; its link is hidden while `impressum.ts` is empty.
- [x] Record of processing drafted: `private/record_of_processing.md` (git-ignored).
- [x] Step 1: `modal deploy scripts/api_modal.py` (app `cv-job-api-eu`). Tested: all checks of
      `scripts/test_api.py` OK, the same score and fit for 5 of 5 pairs (`data/api/test_report_eu_deployed.md`).
- [x] Step 2: Supabase secret `MODAL_API_URL` = the EU URL (set from a temporary file, deleted;
      the digest in `supabase secrets list` matches the EU URL; `MODAL_API_KEY` unchanged, the
      same Modal secret). One check through the hosted function: 200, score 30 "bad" (as before), 9.1 s,
      `x-sb-edge-region: eu-central-1`, and the request is in the log of `cv-job-api-eu`.
- [x] `CV_JOB_API_URL` in `.env` points to the EU URL.

### You still must do

Legal points (your call; I am not a lawyer):

- [ ] **Data protection impact assessment (Art. 35 GDPR)**: new, found while drafting the record.
      The German authorities' list of processing that always needs one (DSK "Muss-Liste", no. 11)
      names AI that evaluates personal aspects of a person. A fit score for a CV may fall under it,
      even though the visitor asks for it and only they see it. A short DPIA is drafted in
      `private/dpia.md` (from the record). You switched own CVs on (2026-12-17); still open there:
      M2 (two-factor login on every account) and your check of the draft.
- [ ] **Record of processing**: fill in and check the points in brackets
      (`private/record_of_processing.md`): your email provider, two-factor login
      on every account, Modal plan, a short note on the transfers outside the EU.
- [x] **Impressum**: skipped (your decision, 2026-12-17). § 5 DDG asks for one from "business-like"
      digital services, usually those offered for payment; whether this free page is one is your
      call. To add it later, fill in `web/src/content/impressum.ts` with an address where legal mail
      reaches you (a c/o service works); the footer then shows the link.
- [ ] **Supervisory authority** (optional): the notice says "for example the one where you live";
      you may name your own state's authority instead.

Fill in:

- [ ] Optional: `web/src/content/impressum.ts`: `name`, `street`, `city`, `email`. They become
      public (page and git). Until then the footer has no Impressum link.
- [ ] Optional: keep copies of the two DPAs (see "Data processing agreements").

Going live, in this order (each step needs your OK):

1. [x] `modal deploy scripts/api_modal.py` (2026-12-16).
2. [x] `MODAL_API_URL` in Supabase (2026-12-16).
3. [x] Check it: one live check (above). Not run: the full `scripts/test_backend.py --label
       deployed` (it uses all 5 checks of this IP and needs a reset of today's counts in the hosted
       database afterwards, doc 14). Optional.
4. [x] Stop the US app: `modal app stop cv-job-api` (2026-12-16).
5. [x] Commit and push the web changes (2026-12-16). The page is rebuilt in launch mode (own CVs
       still off) with the new short notice, the Frankfurt pin and the EU cold-start times. The
       record of processing and the DPIA stay in `private/` (git-ignored).
6. [x] Set the repository variable `VITE_OWN_CV` to `on` and push (2026-12-17). Without a push, run
       the workflow (Actions → Deploy the web page → Run workflow).
7. [ ] Check the live page: upload, paste, preview, consent, the full notice. One real check of
       your own (uses 1 of your 5 checks).

To switch own CVs off again: delete the variable and run the workflow.

## 1. EU region (Modal)

### What Modal offers

From Modal's docs (checked 2026-12-16):

| Option | Values | What it does |
|---|---|---|
| `region=` on `@app.function` / `@app.cls` | broad: `"eu"` (EEA), `"us"`…; narrow: `"eu-west"`, `"eu-north"`, `"eu-south"`, `"uk"`… | where the containers run. "Neither is ever moved elsewhere, even if the region runs out of capacity." |
| `routing_region=` | `us-east` (Virginia, default), `us-west`, `eu-west` (Dublin), `ap-south` | "where requests enter Modal's network". Payloads up to 2 MiB "stay in the routing region". Can only be set on a function's **first deploy**; with it, `.spawn()` is not allowed |

So `region="eu"` alone is not enough: without a routing region, every request (with the CV) first
enters Modal in Virginia. Both are set now, for the front and for the GPU class.

What stays in the US whatever the region (Modal, "Data residency"): the app logs (stdout), metadata,
and the storage of images, volumes and secrets. Our logs hold no text and no IP address (doc 13);
the image and the model weights are not personal data.

### Price

Modal: "A multiplier … will be applied to any Function or Sandbox that has a container region
defined": **1.15×** for a broad region (`"eu"`), 1.75× for a narrow one (`"eu-west"`). Nothing is
said about a surcharge for the routing region.

| | US (now) | EU (`region="eu"`) |
|---|---|---|
| GPU container (L4 + 2 cores + 8 GiB) | $0.90 per hour | $1.03 per hour |
| front (0.25 core + 1 GiB) | $0.020 per hour | $0.023 per hour |
| one answer, warm | $0.0017 | $0.0019 |
| a session (wake up, answer, 5 min until sleep) | ~$0.10 | ~$0.11 |
| worst case per day (100 lone sessions, doc 14) | ~$10 | ~$11.50 |

`"eu"` lets Modal pick any EEA region; in the test it chose `eu-west` on GCP.

### Changes in `scripts/api_modal.py`

- `APP_NAME = "cv-job-api-eu"`: a new app, because the routing region of the deployed app
  `cv-job-api` cannot be changed.
- `region=REGION` (`"eu"`) and `routing_region=ROUTING_REGION` (`"eu-west"`) on both parts.
- `/warmup` no longer uses `.spawn()`: it starts `Model.ping.remote()` as a background task in the
  front and answers `202` at once, as before. The result is logged (`ping_result`). The `503` for
  "could not start the call" is gone (a failure now shows only in the log).
- At start, both parts log Modal's `MODAL_REGION` and `MODAL_CLOUD_PROVIDER` (`front_ready`,
  `model_ready`), as proof of where they run.

`scripts/test_api.py` got `--label` (own output files) and `--price-factor` (the 1.15).

### The test (`modal serve`, 2026-12-16)

| Check | Result |
|---|---|
| URL | `https://<workspace>--cv-job-api-eu-api-dev.eu-west.modal.run` |
| where the URL resolves | 3 addresses, reverse DNS `ec2-….eu-west-1.compute.amazonaws.com` (Dublin). The deployed US URL resolves to `compute-1` (us-east-1, Virginia) |
| where the containers ran | front and GPU: `"region": "eu-west", "cloud": "CLOUD_PROVIDER_GCP"` |
| `/health`, `/warmup` without key, with key | 200, 401, **202 in 0.15 s**; then `ping_result ok` |
| first start of the GPU container in the EU | **158 s** from the warmup to ready (model load 121.7 s; in the US: 72–96 s). The first start in a new region also pulls the image |
| cold start after sleeping (front and GPU asleep) | **110 s** for the first request (model load 76.9 s, answer 6.4 s). US, doc 13: 82 s (load 72 s). Under the backend's 140 s, with less margin |
| `scripts/test_api.py --label eu` | **all checks OK** (`data/api/test_report_eu.md`) |
| 5 test pairs | the same score and fit as the US run for **5 of 5** (86 good, 88 good, 42 medium, 58 medium, 30 bad); skills F1 0.97 / 0.91 |
| warm answer | 6.6 s (US: 7.0 s); 5 at the same time 1.7 s each |
| long input (4,932 tokens) | answer + warning, 8.7 s |

Cost of the test: about **$0.40** (the GPU was awake about 22 minutes at $1.03 per hour). The serve
app was stopped afterwards with `modal app stop` (doc 14: stopping `modal serve` alone leaves it
running).

Because the EU cold start is longer, the page now says so: "How it was built" shows about 110
seconds after sleeping (`facts.ts`, was 80), the loading step says "Waking up the AI… (~2 min)" (was
~1 min), and the wake-up progress bar runs 105 s after the warmup (`WAKE_MS`, was 85 s). These go
live with the web push, after the Modal EU deploy.

### The deployed app (2026-12-16)

`modal deploy` with your OK. URL: `https://<workspace>--cv-job-api-eu-api.eu-west.modal.run`
(reverse DNS: AWS eu-west-1). `/health` 200, `/warmup` 401 without key, 202 with key.
`scripts/test_api.py --label eu_deployed --price-factor 1.15`: **all checks OK**, the same score and
fit as the US API and the serve test for 5 of 5 pairs (86, 88, 42, 58, 30), skills F1 0.97 / 0.91,
warm answer 6.9 s, 5 at the same time 8.7 s, long input 8.8 s (`data/api/test_report_eu_deployed.md`).
Then the Supabase secret, and one check through the hosted function (see the checklist).

### Modal keeps requests for up to 7 days

Modal's "Data retention" table (security guide): "Inputs and outputs" of Functions (".remote,
.spawn, .map, Web Functions …"): "Up to 7 days, then deleted". That covers the CV twice: the HTTP
request to the front and the prompt the front sends to the GPU. With the EU routing region these
payloads stay in Dublin. There is no setting to turn it off. The notice says so ("Modal keeps the
request and the answer for up to 7 days"), and the old "neither stores the text" is gone.

Only Modal **Servers** ("have zero data retention. Request and response payloads are never written
to disk") avoid it. A Server is a class with `@app.server(...)` that listens on a port; it cannot
use `@modal.asgi_app` or `@modal.method`, but supports GPUs and `routing_region="eu-west"`. That
would mean rebuilding the front and the model as two Servers that talk over HTTP: a bigger change,
not done. Your call (see the checklist).

## 2. Data processing agreements (DPA)

| | Supabase | Modal | GitHub (Pages) |
|---|---|---|---|
| Where | https://supabase.com/legal/dpa | https://modal.com/legal/dpa ("Effective May 2026") | https://github.com/customer-terms/github-data-protection-agreement |
| Part of the terms? | **yes**: the Terms (§7(b)): "The Parties agree to comply with the Data Processing Addendum, which is incorporated into this Agreement." | **yes**: the Terms: "Modal's Data Processing Addendum attached as Exhibit A, which is incorporated herein by reference"; you agree "by … creating an account" | **no** for free personal accounts: it "forms part of the GitHub Customer Agreement" |
| Must you sign? | **no** | **no** | not possible / not needed (GitHub is its own controller for its logs) |
| Standard Contractual Clauses | included (Modules 2 and 3); "acceptance of the Agreement shall have the same effect as signing the SCCs" | included (Modules 1–3, UK and Swiss addenda); execution of the Agreement "is deemed to constitute its execution of the SCCs" | — |
| Contract party | **Supabase Pte. Ltd. (Singapore)** | Modal Labs, Inc. (USA) | GitHub, Inc. (USA) |
| EU-US Data Privacy Framework | **not certified** (0 hits on dataprivacyframework.gov) | **not certified** (0 hits) | **certified** (active) |
| Sub-processors | https://supabase.com/legal/subprocessors (list of Oct 12, 2026: AWS, Cloudflare, Google, Vercel, Upstash, Sentry, …) | https://trust.modal.com/subprocessors (AWS, GCP, Azure, Oracle, Cloudflare, ClickHouse (logs), Datadog, Hex, Snowflake, other compute providers) | — |

**Where you click** (only to keep a copy; nothing to accept):

- Supabase: dashboard → your organization → **Legal Documents** → **View DPA** (the page says: "Our
  Data Processing Addendum is incorporated into our Terms of Service, so all organizations get its
  protections automatically. No separate signed DPA is needed."). The old "Request DPA" form
  (PandaDoc) was removed in July 2026. Note: new versions (Terms v5, DPA v2.1, dated 7 Dec 2026)
  apply from **1 January 2027**.
- Modal: open https://modal.com/legal/dpa and save it as a PDF (with the date). The Trust Center
  (https://trust.modal.com) links the same text; nothing to request.

Keep both copies with this doc: Art. 28(9) GDPR asks for the agreement "in writing, including in
electronic form", which the online terms are.

## 3. Logs and how long things are kept

| Where | What | How long | Can it be shortened? |
|---|---|---|---|
| Supabase API gateway (`edge_logs`) | every request to `/functions/v1/cv-match`: IP (`cf-connecting-ip`, `x-real-ip`), country and approximate place, user agent, path, time | **1 day** on the Free plan (Pro 7, Team 28, Enterprise 90); stored in the EU | **no** (no setting found to shorten it or to drop the IP) |
| Supabase function log (`function_edge_logs`) | our one JSON line: lengths, times, status (doc 14); headers only accept, content-length, host, user-agent; "Request and response bodies are not logged or retained" | 1 day (Free) | no, but it holds no text and no IP |
| `cv_match_usage` table | salted hash of the IP (HMAC-SHA-256 with a fixed secret salt) | until the day ends (Berlin); deleted with the first check after that, so longer when nobody checks | a nightly job could delete it at midnight (not done; the notice says "with the first check after the day ends") |
| | counts per day (`total`, `warmup`) | 90 days | — (our code) |
| Modal inputs and outputs | the request (CV, title, ad) and the answer | **up to 7 days**, in the routing region (Dublin) | **no** (only Servers keep nothing) |
| Modal app logs | our JSON lines: lengths, token counts, times, status; no text, no IP | 1 day (Starter) / 30 days (Team); in the **US** | only on Enterprise |
| Modal access logs with client IPs | not documented | not documented | open question for Modal |
| GitHub Pages | "the visitor's IP address is logged and stored for security purposes" | not published | no |

The short notice said "The address itself is not stored". That was true for `cv-match`, but not for
Supabase's gateway log: the new texts say "Supabase's request log keeps your IP address … for 1
day".

## 4. The privacy notice

Shown in the "Privacy" dialog (footer), in the page's language. With `VITE_OWN_CV=on` the **full
notice**; otherwise the short one. The texts below are generated from `web/src/i18n/*.ts`, so this
doc and the page say the same. Both name the controller the same way, with the email link and no
postal address (your decision, 2026-12-17).

### Full notice (own CVs)

**English**

- **Who is responsible**: Ghassan Abu Khaled. Contact: ✉ *Send an email* (link)
- **Hosting**: This page is served by GitHub Pages (GitHub Inc., USA). To deliver it, GitHub receives your IP address and keeps it in its logs for security purposes; GitHub does not say for how long. GitHub is certified under the EU-U.S. Data Privacy Framework. Legal basis: Art. 6(1)(f) GDPR, my interest in delivering this page safely. *GitHub’s privacy statement* (link)
- **No cookies, no tracking**: This page uses no cookies, no analytics and no fonts from other servers. Your browser keeps only your language and theme (localStorage).
- **When the page opens**: When this page opens, it wakes the AI through a function at Supabase in Frankfurt, so that your check is faster; “Try an example” does the same. No text is sent. Supabase’s request log keeps your IP address and technical data of the request (time, browser, the approximate place derived from the IP address) for 1 day.
- **Your CV and the job ad**: This page is for applicants who check their own CV, not for choosing between applicants. When you check a CV, the page sends three texts: the CV as shown in the preview, the job title and the job ad. “Run it live” sends the example’s texts in the same way. They are used only to compute this one answer, never to train a model. Please leave out what you do not want to send, above all sensitive details such as health, religion or political views.
- **Cleaning in your browser**: Before anything is sent, your browser removes the name, email, phone number, address, profile links and date of birth from the CV, and shows you the result to check and edit. The rules can miss something; what you send is your decision.
- **Where the texts go**: The texts go to a function at Supabase in Frankfurt (pinned there, wherever you are) and from there to the AI at Modal. Modal receives them in Dublin and computes the answer on servers in the EU. Supabase does not store the texts. Modal keeps the request and the answer for up to 7 days to run its service, then deletes them.
- **How long data is kept**:
  - The texts and the answer: not by this page and not by Supabase; by Modal for up to 7 days.
  - Your IP address: in Supabase’s request log for 1 day; at GitHub, see GitHub’s privacy statement.
  - The salted hash of your IP address (for the daily limit): until the day ends (Berlin time); it is deleted with the first check after that.
  - The number of checks per day, without any data about you: 90 days.
  - The logs of the function and of the AI: only lengths, times and status, no texts and no IP addresses.
- **Service providers**: Supabase (Supabase Pte. Ltd., Singapore; servers in Frankfurt) and Modal (Modal Labs, Inc., USA; servers in the EU) process the data for me, under the data processing agreements that are part of their terms (Art. 28 GDPR). Both companies, and some of their sub-processors, are outside the EU and may access data to run and support their services; Modal keeps its logs in the USA. For this, the agreements include the EU Standard Contractual Clauses (Art. 46(2)(c) GDPR). Neither company is certified under the EU-U.S. Data Privacy Framework.
- **Legal basis**: Sending the texts: your consent (Art. 6(1)(a) GDPR), given with the checkbox before each check; after an answer the box is empty again. You can withdraw your consent at any time with effect for the future, by email; texts already sent are deleted by Modal after 7 days at the latest. Waking the AI, the daily limit and the logs: my legitimate interest in a fast and safe page whose costs stay capped (Art. 6(1)(f) GDPR). Giving the texts is voluntary; without them there is no check.
- **No automated decision**: The score is an estimate by an AI model, shown only to you. It is not a decision about you and is not passed on to anyone.
- **Your rights**: You have the right of access (Art. 15 GDPR), to correction (Art. 16), deletion (Art. 17) and restriction of processing (Art. 18), to data portability (Art. 20), and to object to processing based on legitimate interest (Art. 21). You can withdraw a consent at any time (Art. 7(3)) and complain to a data protection authority, for example the one where you live (Art. 77). As this page keeps no texts and no IP addresses, I can usually not find any data about you. Write to me: ✉ *Send an email* (link)

**Deutsch**

- **Verantwortlich**: Ghassan Abu Khaled. Kontakt: ✉ *E-Mail schreiben* (link)
- **Hosting**: Diese Seite wird von GitHub Pages ausgeliefert (GitHub Inc., USA). Dafür erhält GitHub Ihre IP-Adresse und speichert sie aus Sicherheitsgründen in seinen Logs; wie lange, gibt GitHub nicht an. GitHub ist nach dem EU-U.S. Data Privacy Framework zertifiziert. Rechtsgrundlage: Art. 6 Abs. 1 lit. f DSGVO, mein Interesse, diese Seite sicher auszuliefern. *Datenschutzerklärung von GitHub* (link)
- **Keine Cookies, kein Tracking**: Diese Seite nutzt keine Cookies, keine Analyse und keine Schriften von fremden Servern. Ihr Browser speichert nur Sprache und Design (localStorage).
- **Beim Öffnen der Seite**: Wenn diese Seite geöffnet wird, weckt sie die KI über eine Funktion bei Supabase in Frankfurt, damit Ihre Prüfung schneller geht; „Beispiel ansehen“ tut dasselbe. Dabei wird kein Text gesendet. Das Anfrage-Log von Supabase speichert Ihre IP-Adresse und technische Daten der Anfrage (Zeit, Browser, der aus der IP-Adresse abgeleitete ungefähre Ort) 1 Tag lang.
- **Ihr Lebenslauf und die Stellenanzeige**: Diese Seite ist für Bewerberinnen und Bewerber, die ihren eigenen Lebenslauf prüfen, nicht für die Auswahl von Bewerberinnen und Bewerbern. Wenn Sie einen Lebenslauf prüfen, sendet die Seite drei Texte: den Lebenslauf wie in der Vorschau, den Stellentitel und die Anzeige. „Live prüfen“ sendet die Texte des Beispiels auf dieselbe Weise. Sie werden nur für diese eine Antwort verwendet, nie zum Trainieren eines Modells. Lassen Sie bitte weg, was Sie nicht senden möchten, vor allem sensible Angaben wie Gesundheit, Religion oder politische Meinungen.
- **Bereinigung im Browser**: Bevor etwas gesendet wird, entfernt Ihr Browser Name, E-Mail, Telefonnummer, Adresse, Profil-Links und Geburtsdatum aus dem Lebenslauf und zeigt Ihnen das Ergebnis zum Prüfen und Bearbeiten. Die Regeln können etwas übersehen; was Sie senden, entscheiden Sie.
- **Wohin die Texte gehen**: Die Texte gehen an eine Funktion bei Supabase in Frankfurt (dort festgelegt, egal wo Sie sind) und von dort an die KI bei Modal. Modal empfängt sie in Dublin und berechnet die Antwort auf Servern in der EU. Supabase speichert die Texte nicht. Modal bewahrt die Anfrage und die Antwort bis zu 7 Tage auf, um seinen Dienst zu betreiben, und löscht sie dann.
- **Wie lange Daten gespeichert werden**:
  - Die Texte und die Antwort: nicht auf dieser Seite und nicht bei Supabase; bei Modal bis zu 7 Tage.
  - Ihre IP-Adresse: im Anfrage-Log von Supabase 1 Tag; bei GitHub siehe die Datenschutzerklärung von GitHub.
  - Der gesalzene Hash Ihrer IP-Adresse (für das Tageslimit): bis zum Ende des Tages (Berliner Zeit); gelöscht wird er mit dem ersten Check danach.
  - Die Zahl der Checks pro Tag, ohne Daten über Sie: 90 Tage.
  - Die Logs der Funktion und der KI: nur Längen, Zeiten und Status, keine Texte und keine IP-Adressen.
- **Dienstleister**: Supabase (Supabase Pte. Ltd., Singapur; Server in Frankfurt) und Modal (Modal Labs, Inc., USA; Server in der EU) verarbeiten die Daten in meinem Auftrag, nach den Auftragsverarbeitungsverträgen, die Teil ihrer Nutzungsbedingungen sind (Art. 28 DSGVO). Beide Unternehmen und einige ihrer Unterauftragsverarbeiter sitzen außerhalb der EU und können für Betrieb und Support auf Daten zugreifen; Modal speichert seine Logs in den USA. Dafür enthalten die Verträge die EU-Standardvertragsklauseln (Art. 46 Abs. 2 lit. c DSGVO). Keines der beiden Unternehmen ist nach dem EU-U.S. Data Privacy Framework zertifiziert.
- **Rechtsgrundlage**: Senden der Texte: Ihre Einwilligung (Art. 6 Abs. 1 lit. a DSGVO), erteilt mit dem Häkchen vor jedem Check; nach einer Antwort ist das Kästchen wieder leer. Sie können Ihre Einwilligung jederzeit mit Wirkung für die Zukunft per E-Mail widerrufen; bereits gesendete Texte löscht Modal spätestens nach 7 Tagen. Wecken der KI, Tageslimit und Logs: mein berechtigtes Interesse an einer schnellen, sicheren Seite mit begrenzten Kosten (Art. 6 Abs. 1 lit. f DSGVO). Die Angabe der Texte ist freiwillig; ohne sie gibt es keinen Check.
- **Keine automatisierte Entscheidung**: Die Punktzahl ist eine Schätzung eines KI-Modells und wird nur Ihnen gezeigt. Sie ist keine Entscheidung über Sie und wird an niemanden weitergegeben.
- **Ihre Rechte**: Sie haben das Recht auf Auskunft (Art. 15 DSGVO), Berichtigung (Art. 16), Löschung (Art. 17) und Einschränkung der Verarbeitung (Art. 18), auf Datenübertragbarkeit (Art. 20) und auf Widerspruch gegen eine Verarbeitung aus berechtigtem Interesse (Art. 21). Sie können eine Einwilligung jederzeit widerrufen (Art. 7 Abs. 3) und sich bei einer Datenschutzbehörde beschweren, zum Beispiel an Ihrem Wohnort (Art. 77). Da diese Seite keine Texte und keine IP-Adressen speichert, kann ich meist keine Daten über Sie finden. Schreiben Sie mir: ✉ *E-Mail schreiben* (link)

**العربية**

- **المسؤول**: غسان أبو خالد. للتواصل: ✉ *أرسل بريدًا إلكترونيًا* (link)
- **الاستضافة**: تُقدَّم هذه الصفحة عبر GitHub Pages (شركة GitHub، الولايات المتحدة). ولتقديمها يتلقى GitHub عنوان IP الخاص بك ويحفظه في سجلاته لأغراض أمنية، ولا يذكر GitHub مدة الحفظ. وGitHub معتمدة ضمن إطار خصوصية البيانات بين الاتحاد الأوروبي والولايات المتحدة (EU-U.S. Data Privacy Framework). الأساس القانوني: المادة 6(1)(و) من اللائحة العامة لحماية البيانات، أي مصلحتي في تقديم هذه الصفحة بأمان. *بيان الخصوصية لدى GitHub* (link)
- **لا ملفات تعريف ارتباط، ولا تتبّع**: لا تستخدم هذه الصفحة ملفات تعريف الارتباط ولا أدوات تحليل ولا خطوطًا من خوادم أخرى. يحفظ متصفحك اللغة والمظهر فقط (localStorage).
- **عند فتح الصفحة**: عند فتح هذه الصفحة، توقظ الذكاء الاصطناعي عبر دالة لدى Supabase في فرانكفورت ليكون فحصك أسرع، ويفعل زر «جرّب مثالًا» الشيء نفسه. ولا يُرسَل أي نص. ويحفظ سجل الطلبات لدى Supabase عنوان IP الخاص بك وبيانات تقنية عن الطلب (الوقت والمتصفح والمكان التقريبي المستنتج من عنوان IP) يومًا واحدًا.
- **سيرتك الذاتية وإعلان الوظيفة**: هذه الصفحة للمتقدّمين إلى الوظائف الذين يفحصون سيرهم الذاتية، وليست لاختيار المتقدّمين أو المفاضلة بينهم. عند فحص سيرة ذاتية، ترسل الصفحة ثلاثة نصوص: السيرة كما تظهر في المعاينة، والمسمى الوظيفي، وإعلان الوظيفة. ويرسل زر «شغّله مباشرةً» نصوص المثال بالطريقة نفسها. ولا تُستخدم إلا لحساب هذه الإجابة الواحدة، ولا تُستخدم أبدًا لتدريب نموذج. يُرجى حذف ما لا تريد إرساله، ولا سيما البيانات الحساسة مثل الصحة أو الدين أو الآراء السياسية.
- **التنظيف في متصفحك**: قبل إرسال أي شيء، يحذف متصفحك من السيرة الذاتية الاسم والبريد الإلكتروني ورقم الهاتف والعنوان وروابط الملفات الشخصية وتاريخ الميلاد، ويعرض لك النتيجة لمراجعتها وتعديلها. قد تفوت القواعدَ أشياء؛ وما ترسله قرارك.
- **إلى أين تذهب النصوص**: تذهب النصوص إلى دالة لدى Supabase في فرانكفورت (مثبّتة هناك أينما كنت) ومنها إلى الذكاء الاصطناعي لدى Modal. تتلقاها Modal في دبلن وتحسب الإجابة على خوادم في الاتحاد الأوروبي. لا تخزّن Supabase النصوص. وتحتفظ Modal بالطلب والإجابة مدة تصل إلى 7 أيام لتشغيل خدمتها، ثم تحذفهما.
- **مدة حفظ البيانات**:
  - النصوص والإجابة: لا تحفظها هذه الصفحة ولا Supabase، وتحفظها Modal مدة تصل إلى 7 أيام.
  - عنوان IP الخاص بك: في سجل الطلبات لدى Supabase يومًا واحدًا، ولدى GitHub راجع بيان الخصوصية لديها.
  - قيمة التجزئة المملّحة لعنوان IP (للحد اليومي): حتى نهاية اليوم (بتوقيت برلين)، وتُحذف مع أول فحص بعده.
  - عدد الفحوص في اليوم، دون أي بيانات عنك: 90 يومًا.
  - سجلات الدالة والذكاء الاصطناعي: الأطوال والأوقات والحالة فقط، دون نصوص ودون عناوين IP.
- **مزودو الخدمات**: تعالج Supabase (شركة Supabase Pte. Ltd.، سنغافورة؛ خوادم في فرانكفورت) وModal (شركة Modal Labs, Inc.، الولايات المتحدة؛ خوادم في الاتحاد الأوروبي) البيانات نيابةً عني، بموجب اتفاقيات معالجة البيانات التي تُعد جزءًا من شروطهما (المادة 28 من اللائحة العامة لحماية البيانات). وتقع الشركتان وبعض المعالجين الفرعيين لديهما خارج الاتحاد الأوروبي، وقد تصل إلى البيانات لتشغيل خدماتها ودعمها، وتحفظ Modal سجلاتها في الولايات المتحدة. ولهذا تتضمن الاتفاقيات البنود التعاقدية القياسية للاتحاد الأوروبي (المادة 46(2)(ج)). ولا تحمل أيٌّ من الشركتين اعتماد إطار خصوصية البيانات بين الاتحاد الأوروبي والولايات المتحدة.
- **الأساس القانوني**: إرسال النصوص: موافقتك (المادة 6(1)(أ) من اللائحة العامة لحماية البيانات)، التي تمنحها بعلامة الاختيار قبل كل فحص، وبعد كل إجابة يعود المربع فارغًا. ويمكنك سحب موافقتك في أي وقت بأثر مستقبلي عبر البريد الإلكتروني، وتحذف Modal النصوص المرسلة بعد 7 أيام على الأكثر. إيقاظ الذكاء الاصطناعي والحد اليومي والسجلات: مصلحتي المشروعة في صفحة سريعة وآمنة بتكاليف محدودة (المادة 6(1)(و)). وتقديم النصوص اختياري، ومن دونها لا يوجد فحص.
- **لا قرار آلي**: الدرجة تقدير من نموذج ذكاء اصطناعي، تُعرض عليك وحدك. وليست قرارًا بشأنك، ولا تُرسَل إلى أي أحد.
- **حقوقك**: لك الحق في الاطلاع (المادة 15 من اللائحة العامة لحماية البيانات)، والتصحيح (المادة 16)، والحذف (المادة 17)، وتقييد المعالجة (المادة 18)، ونقل البيانات (المادة 20)، والاعتراض على المعالجة القائمة على المصلحة المشروعة (المادة 21). ويمكنك سحب أي موافقة في أي وقت (المادة 7(3))، وتقديم شكوى إلى هيئة لحماية البيانات، مثل الهيئة في مكان إقامتك (المادة 77). ولأن هذه الصفحة لا تحفظ نصوصًا ولا عناوين IP، فلا أستطيع في الغالب العثور على بيانات عنك. راسلني: ✉ *أرسل بريدًا إلكترونيًا* (link)

### Short notice (launch mode)

Updated with the same facts (EU, 7 days, 1 day). It goes live with the next push of `web/`, so that
push must come after the Modal EU deploy and the new `MODAL_API_URL` (steps 1–2, done).

**English**

- **Who is responsible**: Ghassan Abu Khaled. Contact: ✉ *Send an email* (link)
- **Hosting**: This page is served by GitHub Pages (GitHub Inc., USA). To deliver it, GitHub receives your IP address and keeps it in its logs for security purposes; GitHub does not say for how long. GitHub is certified under the EU-U.S. Data Privacy Framework. Legal basis: Art. 6(1)(f) GDPR, my interest in delivering this page safely. *GitHub’s privacy statement* (link)
- **No cookies, no tracking**: This page uses no cookies, no analytics and no fonts from other servers. Your browser keeps only your language and theme (localStorage).
- **The example and “Run it live”**: “Try an example” wakes the AI through a function at Supabase in Frankfurt; no text is sent. “Run it live” sends the example text (a made-up CV) through that function to the AI at Modal, which runs in the EU and keeps the request for up to 7 days. Supabase’s request log keeps your IP address for 1 day. For the daily limit, your IP address is also turned into a salted hash (HMAC-SHA-256), which is deleted with the first check after the day ends (Berlin time).
- **Your own texts**: Checking your own CV is switched off for now. This page sends only the example text.
- **Your rights**: You have the right of access (Art. 15 GDPR), to correction (Art. 16), deletion (Art. 17) and restriction of processing (Art. 18), to data portability (Art. 20), and to object to processing based on legitimate interest (Art. 21). You can withdraw a consent at any time (Art. 7(3)) and complain to a data protection authority, for example the one where you live (Art. 77). As this page keeps no texts and no IP addresses, I can usually not find any data about you. Write to me: ✉ *Send an email* (link)

**Deutsch**

- **Verantwortlich**: Ghassan Abu Khaled. Kontakt: ✉ *E-Mail schreiben* (link)
- **Hosting**: Diese Seite wird von GitHub Pages ausgeliefert (GitHub Inc., USA). Dafür erhält GitHub Ihre IP-Adresse und speichert sie aus Sicherheitsgründen in seinen Logs; wie lange, gibt GitHub nicht an. GitHub ist nach dem EU-U.S. Data Privacy Framework zertifiziert. Rechtsgrundlage: Art. 6 Abs. 1 lit. f DSGVO, mein Interesse, diese Seite sicher auszuliefern. *Datenschutzerklärung von GitHub* (link)
- **Keine Cookies, kein Tracking**: Diese Seite nutzt keine Cookies, keine Analyse und keine Schriften von fremden Servern. Ihr Browser speichert nur Sprache und Design (localStorage).
- **Das Beispiel und „Live prüfen“**: „Beispiel ansehen“ weckt die KI über eine Funktion bei Supabase in Frankfurt; dabei wird kein Text gesendet. „Live prüfen“ sendet den Beispieltext (einen erfundenen Lebenslauf) über diese Funktion an die KI bei Modal, die in der EU läuft und die Anfrage bis zu 7 Tage aufbewahrt. Das Anfrage-Log von Supabase speichert Ihre IP-Adresse 1 Tag lang. Für das Tageslimit wird Ihre IP-Adresse außerdem in einen gesalzenen Hash (HMAC-SHA-256) umgewandelt, der mit dem ersten Check nach Ende des Tages (Berliner Zeit) gelöscht wird.
- **Ihre eigenen Texte**: Die Prüfung eigener Lebensläufe ist vorerst ausgeschaltet. Diese Seite sendet nur den Beispieltext.
- **Ihre Rechte**: Sie haben das Recht auf Auskunft (Art. 15 DSGVO), Berichtigung (Art. 16), Löschung (Art. 17) und Einschränkung der Verarbeitung (Art. 18), auf Datenübertragbarkeit (Art. 20) und auf Widerspruch gegen eine Verarbeitung aus berechtigtem Interesse (Art. 21). Sie können eine Einwilligung jederzeit widerrufen (Art. 7 Abs. 3) und sich bei einer Datenschutzbehörde beschweren, zum Beispiel an Ihrem Wohnort (Art. 77). Da diese Seite keine Texte und keine IP-Adressen speichert, kann ich meist keine Daten über Sie finden. Schreiben Sie mir: ✉ *E-Mail schreiben* (link)

**العربية**

- **المسؤول**: غسان أبو خالد. للتواصل: ✉ *أرسل بريدًا إلكترونيًا* (link)
- **الاستضافة**: تُقدَّم هذه الصفحة عبر GitHub Pages (شركة GitHub، الولايات المتحدة). ولتقديمها يتلقى GitHub عنوان IP الخاص بك ويحفظه في سجلاته لأغراض أمنية، ولا يذكر GitHub مدة الحفظ. وGitHub معتمدة ضمن إطار خصوصية البيانات بين الاتحاد الأوروبي والولايات المتحدة (EU-U.S. Data Privacy Framework). الأساس القانوني: المادة 6(1)(و) من اللائحة العامة لحماية البيانات، أي مصلحتي في تقديم هذه الصفحة بأمان. *بيان الخصوصية لدى GitHub* (link)
- **لا ملفات تعريف ارتباط، ولا تتبّع**: لا تستخدم هذه الصفحة ملفات تعريف الارتباط ولا أدوات تحليل ولا خطوطًا من خوادم أخرى. يحفظ متصفحك اللغة والمظهر فقط (localStorage).
- **المثال و«شغّله مباشرةً»**: زر «جرّب مثالًا» يوقظ الذكاء الاصطناعي عبر دالة لدى Supabase في فرانكفورت، ولا يُرسَل أي نص. وزر «شغّله مباشرةً» يرسل نص المثال (سيرة ذاتية مختلَقة) عبر هذه الدالة إلى الذكاء الاصطناعي لدى Modal، الذي يعمل في الاتحاد الأوروبي ويحتفظ بالطلب مدة تصل إلى 7 أيام. ويحفظ سجل الطلبات لدى Supabase عنوان IP الخاص بك يومًا واحدًا. ولأجل الحد اليومي، يُحوَّل عنوان IP الخاص بك أيضًا إلى قيمة تجزئة مملّحة (HMAC-SHA-256) تُحذف مع أول فحص بعد انتهاء اليوم (بتوقيت برلين).
- **نصوصك الخاصة**: فحص سيرتك الذاتية متوقف حاليًا. ترسل هذه الصفحة نص المثال فقط.
- **حقوقك**: لك الحق في الاطلاع (المادة 15 من اللائحة العامة لحماية البيانات)، والتصحيح (المادة 16)، والحذف (المادة 17)، وتقييد المعالجة (المادة 18)، ونقل البيانات (المادة 20)، والاعتراض على المعالجة القائمة على المصلحة المشروعة (المادة 21). ويمكنك سحب أي موافقة في أي وقت (المادة 7(3))، وتقديم شكوى إلى هيئة لحماية البيانات، مثل الهيئة في مكان إقامتك (المادة 77). ولأن هذه الصفحة لا تحفظ نصوصًا ولا عناوين IP، فلا أستطيع في الغالب العثور على بيانات عنك. راسلني: ✉ *أرسل بريدًا إلكترونيًا* (link)

Other texts that changed with the facts: the consent box ("…through Supabase in Frankfurt to the AI
at Modal in the EU, which deletes it after 7 days at the latest"; for an own CV it starts with "I am
checking my own CV."), the note under it ("The AI runs
on servers in the EU"), the hero fact ("Runs on a GPU in the EU") and "Responsible by design" ("This
page and its server keep no CV, job ad or answer; the AI service deletes them after 7 days at the
latest").

## 5. Impressum

Not used: own CVs went on without it (your decision, 2026-12-17). The build check that stopped an
own-CV build while it was empty (`ownCvBuildError` in `vite.config.ts`) is removed, and the full
notice no longer takes the controller's address from it.

`web/src/content/impressum.ts` holds four fields: `name`, `street`, `city` (postal code and city),
`email`. While any is empty, the footer shows no Impressum link (the dialog is not even rendered).

Once filled, the footer shows "Impressum" (German page) or "Legal notice" (English; "البيانات
القانونية" on the Arabic page). The dialog is in German on the German page ("Angaben gemäß § 5
DDG", name, street, city, "Kontakt", "E-Mail: …" as a link) and in English otherwise ("Information
according to § 5 DDG (German Digital Services Act)"). The email address is rendered only while the
dialog is open, so it is not in the page before the click. The values are public: they are in git
and in the page.

## 6. Fixes before launch

| Fix | What changed | Test |
|---|---|---|
| The consent box resets after a check | An answer uses up the consent: after a live answer the box is unticked and "Check the fit" / "Run it live" need a new tick. After an error or a cancel it stays, so "Try again" sends the same text. (`useMatch.runLive(input, onAnswer)`) | `checker.test.tsx`: own CV and "Run it live" |
| The privacy dialog covers the email link | The dialog has its own email link under "Who is responsible" and "Your rights" ("Send an email"); the texts no longer point to "the bottom of this page" | `shell.test.tsx` |
| An old result is cleared when the text is edited | Any edit of the CV, title, ad or preview removes an old result or error card. While a check runs, all fields and the preview are read-only, "Load the example", the PDF input and "Review what will be sent" are disabled, and "Try an example" in the hero does not swap the texts | `checker.test.tsx` (5 tests) |
| The Arabic button shows "عربي" correctly | Chrome showed it right already (checked in the browser, EN and AR pages); the letters were stored in the right order. A "reversed" look most likely came from a terminal or text dump, which do not lay out right-to-left text. Each language button now has its own `dir` (`rtl` for Arabic), so it reads right to left in every browser | `shell.test.tsx` (code points ع ر ب ي, `dir="rtl"`) |
| (new) The function ran near the visitor, not always in Frankfurt | `?forceFunctionRegion=eu-central-1` on every call | `api.test.ts`; on the hosted project a preflight answered `x-sb-edge-region: eu-central-1` (and `us-east-1` when asked for that) |
| (new) "Review what will be sent" during a check | It rebuilt the preview while the check ran; now disabled | `checker.test.tsx` |
| (DPIA, M1) Only your own CV | The own-CV consent box starts with "I am checking my own CV." ("Ich prüfe meinen eigenen Lebenslauf." / "أفحص سيرتي الذاتية الخاصة بي."); the box of "Run it live" (the made-up example) does not. The full notice starts "Your CV and the job ad" with "This page is for applicants who check their own CV, not for choosing between applicants." In the live code since 2026-12-16 (commit 7f69ffe), shown since own CVs are on | `checker.test.tsx` (en, de, ar; the example box), `shell.test.tsx` (en, de, ar) |
| (2026-12-17) Own CVs without an Impressum | The full notice names the controller like the short one: "Ghassan Abu Khaled. Contact:" with the email link, no address and no "[to fill in]". The build check that required the Impressum is removed | `legal.test.tsx` (en, de, ar); `VITE_OWN_CV=on npx vite build` stopped before and passes now |

## 7. Own CVs switched on (local test)

```bash
cd web
VITE_OWN_CV=on VITE_MOCK=on VITE_SUPABASE_URL=http://127.0.0.1:9 VITE_SUPABASE_PUBLISHABLE_KEY=x \
  npx vite --port 5180 --strictPort --bypass-lock
```

The fake backend answers; the dummy Supabase URL makes sure nothing could reach the real one. The
browser's resource list showed **no request that left localhost**. Checked in Chrome:

| What | Result |
|---|---|
| paste CV (name, phone, email, street), title, ad → "Review what will be sent" | name, email, phone, address removed (4 chips); consent box unticked; "Check the fit" disabled until ticked |
| check | loading steps; during it all fields read-only, "Load the example", the PDF input disabled; "Try an example" did not swap the CV |
| answer | the result; **consent box unticked again**, "Check the fit" disabled |
| edit the preview | the result disappears |
| Privacy (EN, DE, AR) | the full notice, the email link inside the dialog, "[to fill in]" for name and address (removed on 2026-12-17), Arabic right to left |
| Impressum | no link while empty; with made-up data (Erika Mustermann, filled in for the screenshot and emptied again) the German and English dialogs |
| Arabic button | "عربي" right to left |

Screenshots (local, not in git): `data/screens/16_own_cv/` (01 input … 13 language buttons).

`npm test`: 156 tests in 19 files pass; `npm run typecheck` passes; `npm run lint`: no errors (the
same 7 warnings as before, none in the changed files); `npm run build` passes with own CVs off and,
since the Impressum check is gone (2026-12-17), with own CVs on.

## Open questions (not answered by the docs)

- Does Modal keep access logs with client IP addresses for web endpoints, and for how long? Not in
  its docs; ask Modal support if you want the notice to be exact.
- Modal's Terms say "Modal will not process Customer Data on servers in other regions, except with
  Customer's prior written consent", while its docs say logs, metadata, images and payloads over
  2 MiB are kept in the US. Our logs hold no personal data and our payloads are far under 2 MiB.
- How long GitHub keeps Pages access logs is not published.
