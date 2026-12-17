# Step 3: Extract data with an AI model

Script: `scripts/extract_jobs.py`
Input: `data/clean/jobs_clean.jsonl` (read only, never changed)
Model: an AI model, called through its API

The script sends every clean ad to an AI model and gets back a fixed set of facts as JSON: is it an IT
job, seniority, years of experience, skills, German and English level, degree, remote work.

## Setup

This is the first step that needs a package outside the standard library, so it runs in a
virtual environment:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

The API key goes into `.env` in the project folder. Use the variable name expected by
`scripts/extract_jobs.py`; create the key in your AI provider account.

`.env` and `.venv/` are in `.gitignore`. The key is never written into code or output files.
`.env.example` shows the format without a key.

## How to run

```bash
.venv/bin/python scripts/extract_jobs.py --limit 10   # test run: the next 10 ads
.venv/bin/python scripts/extract_jobs.py              # all ads that are not done yet
```

| Output | Content |
|---|---|
| `data/extracted/jobs_extracted.jsonl` | IT ads: all fields of the clean file + the extracted fields |
| `data/extracted/removed_non_it.jsonl` | ads with `is_it_job = false`, same fields, so each decision can be checked |
| `data/extracted/progress.jsonl` | one line per finished ad (answer, retries, warnings, tokens) |

**Stop and continue:** every finished ad is written to `progress.jsonl` at once. The script can
be stopped at any time (Ctrl+C) and started again: finished ads are skipped and not paid for
twice. The two output files are written again from the progress file at the end of every run,
in the order of the clean file.

An ad is extracted again when its text changes (new clean run) or when the model, the effort
level, the prompt or the schema in the script change. So all ads in the output always follow the
same rules.

## Extracted fields

| Field | Values |
|---|---|
| `is_it_job` | `true` / `false` |
| `seniority` | `junior` / `mid` / `senior` / `unknown` |
| `min_years_experience` | number or `null` |
| `must_have_skills` | list |
| `nice_to_have_skills` | list |
| `methods` | list of work methods (Scrum, Kanban, Agile ...) |
| `german_level` | `A1` `A2` `B1` `B2` `C1` `C2` `native` `not_mentioned` |
| `german_required` | `required` / `plus` / `not_mentioned` |
| `german_text` | the exact words from the ad about German (`""` if none) |
| `english_level` | same values as `german_level` |
| `english_required` | same values as `german_required` |
| `degree_required` | `yes` / `no` / `or_equivalent` / `not_mentioned` |
| `remote` | `yes` / `hybrid` / `no` / `unknown` |

## Rules given to the model

The full prompt is `SYSTEM_PROMPT` in the script. The main rules:

**Don't guess.** If the ad does not say something clearly, the answer is `unknown`
(seniority, remote), `not_mentioned` (languages) or `null` (years).

**is_it_job:** `true` if the main work is technical IT work (development, data / ML, DevOps,
cloud, operations, administration, security, QA, IT support, architecture, IT consulting,
software project / product management; also apprenticeships, internships, working students).
`false` for sales (also of IT products), recruiting, HR, marketing, office work, engineering
without software, production, logistics, care, teaching. If it is not clear: `true`, so the ad is
kept.

**seniority**, first step that fits:
1. Title: Junior, Trainee, Werkstudent, Praktikant, Ausbildung, Einsteiger, Graduate → `junior`;
   Senior, Lead, Principal, Staff, Head of, Architect, Expert → `senior`
2. Years asked for: 0–2 → `junior`, 3–4 → `mid`, 5+ → `senior`
3. For beginners / graduates ("Berufseinsteiger", "erste Berufserfahrung") → `junior`
4. Anything else → `unknown`, also "mehrjährige Berufserfahrung" without a number

**min_years_experience:** a range gives the lower number (3–5 → 3); several numbers → the
highest; no number → `null`.

**Skills:** technologies and tools with their own name (languages, frameworks and libraries,
databases, cloud platforms and services, tools, protocols like REST or GraphQL) and technical
fields and concepts (Machine Learning, CI/CD, DevOps, Microservices, Test-Driven Development).
Left out: work methods (they go into `methods`), general good practice (Clean Code, Code
Reviews, Pair Programming, Refactoring), standards (ISO 27001, WCAG), soft skills, spoken
languages, degrees. Marked as optional ("wünschenswert", "von Vorteil", "idealerweise", "ein
Plus", "nice to have") → nice to have; everything else → must have.

**methods:** the work methods the ad names, required or optional, in one list: Scrum, Kanban,
Agile, SAFe, Lean, Design Thinking, Waterfall, V-Model, ITIL, PRINCE2. A name that is in
`methods` is removed from the skill lists. Names in English, standard spelling ("JavaScript" not "JS", "Visual Studio Code" not "VS
Code"). The script trims them, removes duplicates (ignoring capitals) and removes skills from the
nice list that are already in the must list. Different names for the same skill are merged in
the next step (`doc/04_merge_skills.md`).

**German level guide** (the same every time; English uses the same guide):

| Words in the ad | Level |
|---|---|
| a CEFR level (A1–C2); "B2/C1" → the lower one | that level |
| "Grundkenntnisse", "Basiskenntnisse", "basic" | A2 |
| "gute Deutschkenntnisse", "good German" | B2 |
| "sehr gute", "fließend", "very good", "fluent" | C1 |
| "verhandlungssicher", "business fluent" | C2 |
| "Muttersprache", "muttersprachlich", "native" | native |
| "Deutschkenntnisse" with no word for how good | not_mentioned (the quote is still in `german_text`) |
| German not mentioned | not_mentioned |

"in Wort und Schrift" and "von Vorteil" don't change the level. The language the ad is written in
does not count.

**german_required / english_required:** whether the language is needed at all, whatever the
level.

| Words in the ad | Value |
|---|---|
| asked for with no softening word: "Sehr gute Deutschkenntnisse erforderlich", "Deutsch C1", a list item under the requirements | `required` |
| "von Vorteil", "wünschenswert", "idealerweise", "ein Plus", "nice to have" | `plus` |
| German **or** English is enough ("sehr gute Deutsch- oder Englischkenntnisse") | `plus` for both |
| one level required, a higher one a plus ("gute, idealerweise sehr gute Deutschkenntnisse") | `required` |
| not mentioned, or "German is not required" | `not_mentioned` |

**degree_required:** about a university degree.

| Value | When |
|---|---|
| `yes` | a degree is required, no alternative named |
| `or_equivalent` | a degree or a named alternative ("oder vergleichbare Qualifikation", "oder Ausbildung", "or equivalent experience") |
| `no` | the ad says no degree is needed, asks only for vocational training, or names a degree only as "von Vorteil" |
| `not_mentioned` | the ad says nothing about a degree or vocational training |

**remote:** `yes` = fully remote possible; `hybrid` = some home office; `no` = the ad says on
site only (an office address alone is not enough); `unknown` = not mentioned.

## How the answers are checked

- **Structured outputs:** the request sends a JSON schema (`output_config.format`), so the
  model can only answer with JSON of that shape and with the allowed values.
- The script still parses and checks every answer: all fields present, values allowed, years
  a number between 0 and 40 or `null`. If the answer is not valid JSON, is cut off, or the model
  declines, **the request is sent once more**, with a note saying what was wrong. If the second
  answer also fails, the ad is not saved and is listed as failed. The next run tries it again.
- **Seniority check:** if the ad gives a number of years, `seniority` must not be `unknown`
  (rule 2 applies). Otherwise the ad is retried once.
- **German checks:** every part of `german_text` must appear in the ad word for word
  (punctuation and capital letters ignored). The language fields must fit together: a level or
  `required` / `plus` needs a quote, and a level needs `required` or `plus`. If a check fails,
  the ad is retried once as well. If it still fails after that, the answer is kept and counted
  as a warning (listed in `progress.jsonl`). The same goes for the seniority check.
- Errors that would hit every ad (wrong key, no credit, unknown model) stop the run at once.
  After 10 failed ads in a row the script stops too. Rate limits and server errors are retried
  by the SDK (up to 5 times, with waits).

## Settings

| Setting | Value | Why |
|---|---|---|
| Model | AI model configured in the script | fast and cheap for high-volume extraction |
| Effort | `medium` | how much the model thinks before it answers; the default of this model, set explicitly |
| `max_tokens` | 16,000 | thinking counts toward it, so it must not be small |
| Parallel requests | 4 (`--workers`) | about 4× faster than one at a time |
| Prompt caching | on | the system prompt is the same for every ad; a cache read costs 0.1× |

## Cost

The configured AI model's recorded prices (prompts up to 100,000 tokens, checked 2026-12-15): $0.10 per
million input tokens, $0.01 cache read, $0.125 cache write, $0.50 output. Thinking is billed as
output. The script counts the tokens of every request and prints the cost of the run and an
estimate for all ads, from the measured average per ad.

## Model comparison

Script: `scripts/compare_models.py`

```bash
.venv/bin/python scripts/compare_models.py       # compare two configured AI models on 50 random ads
```

It runs the same 50 random ads (seed 42, so always the same ads) through both AI models, with the
same prompt and checks as `extract_jobs.py`, and writes `data/extracted/compare/compare_models.md`:
how often the models give the same answer for each field, and every ad where they differ.
Answers are cached in `data/extracted/compare/<model>.jsonl`, so a second run costs nothing.

For the higher-capability model the request uses the server-side refusal fallback: if it declines an
ad, another model answers in the same call. Such an answer is not from the selected model, so that ad is
left out of the comparison and listed separately.

## Results (run of 2026-12-15)

**918 ads → 839 IT ads, 79 non-IT ads removed** (reception, facility management, procurement,
marketing, engineering without software, …; listed in `removed_non_it.jsonl`).
0 ads failed, 9 were retried once, 0 kept with a warning.

| Seniority (IT ads) | Ads | % |
|---|---|---|
| junior | 88 | 10.5% |
| mid | 37 | 4.4% |
| senior | 291 | 34.7% |
| unknown | 423 | 50.4% |

Half the ads are `unknown`: they have no level word in the title and no number of years
("mehrjährige Berufserfahrung" does not count, see "Don't guess").

| German level (IT ads) | Ads | % |
|---|---|---|
| B1 | 3 | 0.4% |
| B2 | 90 | 10.7% |
| C1 | 383 | 45.6% |
| C2 | 65 | 7.7% |
| native | 1 | 0.1% |
| not_mentioned | 297 | 35.4% |

A1 and A2: 0 ads. German is `required` in 560 IT ads (67%), a `plus` in 28, `not_mentioned` in 251.

Skills and methods after merging the names: see `doc/04_merge_skills.md`.

### Model comparison (before the full run)

50 random ads, the lower-cost model vs the higher-capability model, with the prompt of that time (before
the `methods` field and the last skill rules). Same answer: `is_it_job` and all language fields
100%, `min_years_experience`, `german_text` and `degree_required` 98%, `remote` 96%, `seniority`
92%. Skill lists: 77% (must) and 91% (nice) of the skills shared on average; most differences were
names ("VS Code" / "Visual Studio Code") and how many general items were listed. Neither model was
clearly more accurate in the checked disagreements, and the higher-capability model costs about 10×
more, so the full run uses the lower-cost model.

### Cost

| Run | Answers | Cost |
|---|---|---|
| test, 10 ads | 10 | $0.01 |
| full run, stopped to change the skill rule | 218 | $0.14 |
| full run | 918 | $0.63 |
| model comparison, lower-cost model | 50 | $0.03 |
| model comparison, higher-capability model | 50 | $0.31 |
| **total** | | **$1.11** |

Full run: 1.63M input tokens, 3.74M cache-read tokens (the system prompt), 0.85M output tokens
including thinking; $0.00068 per ad; about 17 minutes with 4 requests at a time.

## Known limits

- The model reads the ad. Unclear ads can still be rated differently; the model comparison
  shows how often two models disagree.
- There is no `english_text`: the English level is not checked against a quote.
