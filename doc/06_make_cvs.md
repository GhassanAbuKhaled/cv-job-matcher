# Step 6: Write the CV texts with an AI model

Script: `scripts/make_cvs.py`
Input: `data/cvs/cv_profiles.jsonl` (the 1,200 cards from step 5, 200 of them messy; read only, never changed)
Model: an AI model, called through its API

The script turns every profile card into the text of a CV. The model writes the text; the
script decides what goes into it and checks every CV against its card.

| Output | Content |
|---|---|
| `data/cvs/cvs.jsonl` | one line per CV: facts from the card, messy features and typos, the CV text (Markdown), check results |
| `data/cvs/progress.jsonl` | one line per finished CV (text, problems of each answer, tokens) |
| `data/cvs/cvs_report.md` | counts and check results (also printed at the end of each run) |
| `data/cvs/example_cvs.md` | five CVs to read: a junior, a senior, a career changer and two messy CVs |

## How to run

Setup (venv, API key in `.env`) as in `doc/03_extract_data.md`.

```bash
.venv/bin/python scripts/make_cvs.py --limit 10          # test run: the next 10 cards
.venv/bin/python scripts/make_cvs.py --only cv_0601 ...  # only these cards (those not written yet)
.venv/bin/python scripts/make_cvs.py                     # all cards that are not done yet
.venv/bin/python scripts/make_cvs.py --show cv_0002      # print saved CVs (no API call)
.venv/bin/python scripts/make_cvs.py --plan cv_0002      # print what the model gets for a card (no API call)
.venv/bin/python scripts/make_cvs.py --redo cv_0002      # write these CVs again
.venv/bin/python scripts/make_cvs.py --redo-problems     # write again every CV that fails a check
.venv/bin/python scripts/make_cvs.py --report            # no API calls: check the saved CVs, write the report
```

**Stop and continue:** every finished CV is written to `progress.jsonl` at once. The script can
be stopped at any time (Ctrl+C) and started again: finished CVs are skipped and not paid for
twice. `cvs.jsonl`, the report and the examples are written again from the progress file at the
end of every run, in the order of the cards.

A CV is written again when its card changes or when the model, the effort level, the prompt or
the schema in the script change. The checks, the gap clean-up and the typos are not part of this:
they run again on all saved CVs at the end of every run, so `cvs.jsonl` always comes from the
current code. Normal CVs and messy CVs have their own prompt id (see "Messy CVs"), so a change to
the messy rules does not make the 1,000 normal CVs be written again.

## What the model gets

The model does not see the card itself but a **plan** made from it (`--plan` prints it):

- **Left out:** name, origin, background, group, stack, the degree summary and all internal
  flags. The model cannot write what it does not see.
- **Neutral titles.** German titles on the cards have a gender ("Webentwicklerin",
  "Hotelfachmann", "Ausbildung zum Koch"). The script rewrites them before the model sees them:

  | Card | Plan |
  |---|---|
  | Webentwicklerin / Webentwickler | Webentwickler/in |
  | Werkstudentin Data Science | Werkstudent/in Data Science |
  | Teamleiterin Softwareentwicklung | Teamleiter/in Softwareentwicklung |
  | Datenanalystin | Datenanalyst/in |
  | Einzelhandelskauffrau, Hotelfachmann | Einzelhandelskaufmann/-frau, Hotelfachmann/-frau |
  | Ausbildung zum Koch | Ausbildung: Koch/Köchin |
  | Umschulung zur Fachinformatikerin für … | Umschulung: Fachinformatiker/in für … |

  English titles ("Software Engineer", "Data Analyst", "Working Student …") have no gender and
  stay as they are. All German titles of the first 600 cards were checked by hand after the rewrite.
- **Dates as they must be written.** Every entry has a `period` such as `08/2024 – heute`. Each
  normal CV gets one date format, picked at random but the same on every run (seeded with the CV
  id): German `08/2024` (70%) or `08.2024` (30%), English `08/2024` or `Aug 2024` (50 / 50); "heute" /
  "present" for running entries. Because the script makes the strings, it can check them. Messy
  CVs can have other dates (see "Messy CVs").
- **Languages in the CV language**: "Deutsch: C1", "Spanisch: Muttersprache" / "German: C1",
  "Spanish: native", German first, the certificate with it. Places abroad get the country
  ("Pune, Indien").
- `years_of_experience` is the card's `experience_years` (paid IT jobs only).
- **Messy CVs** also get a `messy` block (see below).

## Rules given to the model

The full prompt is `SYSTEM_PROMPT` in the script. The main rules:

- **Only what is in the plan.** No added skills, tools, versions, companies, clients, numbers,
  percentages, team sizes or results; no soft skills, hobbies, contact data, signature. Tasks may
  be shortened, merged and rephrased. Tech goes into its own line, not into a task that does not
  name it. The only number of years of experience it may write is `years_of_experience`.
- **Anonymous.** `[NAME]` instead of the name; no age, birth date, photo, gender, nationality,
  marital status, religion, residence permit. Titles are copied as given (already neutral); no
  other word that shows a gender (German: no "Entwickler" / "Entwicklerin" on its own, no
  "erfahrener …", no "Quereinsteiger"; English: no he / she / his / her).
- **Copy exactly:** titles, companies and schools, all periods, all skill and method names (all in
  the skills section), project and certificate names, the language levels.
- **Sections**, as Markdown headings in the CV language: profile summary, work experience,
  education, skills, languages, and projects / certificates if the card has them.
- **Format** (`cv_format` of the card): classic table, modern profile, compact one page, skills
  first, Europass, project list, each with a short description of its layout.
- **Length** (`cv_length`): comes from detail, never from added facts. Short: 2-sentence summary,
  at most 2 bullets per entry, no tech lines. Long: 3–4 sentences, every task, tech lines.

## Messy CVs

200 cards of the second batch are messy (`doc/05_cv_profiles.md`): 1–3 features, as many real CVs
have. Each feature is carried out where it can be done most reliably: in the plan, by the model,
or in code after the answer.

| Feature | Where | How |
|---|---|---|
| `typos` | code | 2–3 small typos in normal words (2–4 from 200 words on), added after the answer (see below) |
| `year_only_dates` | plan | every period with years only: "2019 – 2021", "2023 – heute"; one year when both are the same ("2022") |
| `mixed_date_formats` | plan | each date in one of four formats: "03/2021", "März 2021" / "Mar 2021" / "March 2021", "2021", "03.2021"; at least two formats in the CV, also within one period ("Oktober 2023 – 06/2025") |
| `unusual_section_order` | model | the plan gives the order of the sections, shuffled until at least 3 pairs are the other way round (e.g. education, languages, experience, profile, skills) |
| `no_section_titles` | model | no headings, no section labels; parts separated by blank lines or "---" |
| `long_skill_list` | model | all skills and methods one per line, in a shuffled order the plan gives (`messy.skill_list`); no groups. The card has the normal number of skills: the list only looks long |
| `mixed_languages` | model | 1–2 parts in the other language: the section headings, the profile summary, or the tasks of the older jobs (named in the plan); the model translates them |
| `short_tasks` | model | tasks of 2–5 words, no sentences |
| `no_old_job_tasks` | plan | the oldest experience entry (the two oldest from 4 entries on) has no tasks and no tech in the plan, so the CV shows only period, title, company and place |

- **The rules for the model** are a second block of the system prompt, `MESSY_RULES`, sent only
  for messy CVs. Where a messy rule differs from a normal rule, the messy rule wins; everything
  else stays (only what is in the plan, anonymous, names, titles and periods copied exactly).
  Both blocks are cached: all CVs share the first, messy CVs also the second.
- **The plan's `messy` block** names the features for the model and gives what it needs:
  `section_order`, `skill_list`, `mixed_language` (language and parts). Typos are not in it.
- **Prompt id.** A messy CV's prompt id includes `MESSY_RULES`; a normal CV's does not. CVs with
  only `typos` are normal CVs for the model.
- Everything is seeded with the CV id, so the plan of a card is the same on every run.

**Typos in code.** The model is not asked to make typos: a model's typos are hard to control and
could hit a skill name. `add_typos()` changes 2–4 words after the answer (after the gap clean-up):
two letters swapped, one left out, or one doubled (not next to the same letter, so no "sss"). The
first and last letter stay. Only words of 6+ letters, not in caps, not joined by "-" or "/", not in
headings, and never a word of a skill (of all 269 skill names), method, title, company, school,
place, project, certificate, language, level or period. The progress file keeps the model's
answer; `cvs.jsonl` has the text with the typos and a list of them (`typos`: word and typo).
Examples: "Jahren" → "Jaahren", "Dokumentation" → "Doukmentation", "include" → "incude".

## Clean-up in code

Before the checks, one thing is fixed in code in every CV, with no API call: **gap labels**. The
model often writes a gap as "Lücke: Umzug nach Deutschland", "Lücke im Lebenslauf: Jobsuche",
"Pause: Deutsch-Intensivkurs" or "Gap: Job search". A real CV gives only the period and the
reason, so `remove_gap_labels()` takes the label off and keeps the rest:

| Model wrote | In the CV |
|---|---|
| `**05/2023 – 09/2023** · Lücke: Reise / Sabbatical` | `**05/2023 – 09/2023** · Reise / Sabbatical` |
| `Lücke im Lebenslauf: Umzug nach Deutschland` (line below the period) | `Umzug nach Deutschland` |
| `### 07/2026 – heute: Lücke (Jobsuche)` | `### 07/2026 – heute: Jobsuche` |
| `**Gap:** Job search` | `Job search` |
| `Gap: caring for a family member` | `Caring for a family member` |
| `08/2026 – present · Job search (gap)` | `08/2026 – present · Job search` |
| `### 10/2026 – heute · Lücke` (reason on the next line) | `### 10/2026 – heute` |

Only the lines of a gap are changed: a line with the gap's reason or period, or the line right
after its period. "Gap-Analyse" or "Pause-Funktion" in a task stays. A messy period with one year
only ("2023") is not used to find gap lines, as it would match every line of that year. The
progress file keeps the model's answer; `cvs.jsonl` gets the cleaned text (`gap_labels_removed`
counts the lines). It runs on every run and on `--report`, so a CV written again is cleaned too.

Tested on the perfect CVs of all 133 gap cards of the first 600, each gap given a random label in
one of ten forms the model used: no label left, all checks pass afterwards. The last two forms of
the table were found in the second run and added.

## Checks

Every answer is checked in code against its card (after the clean-up and the typos). A broken
rule is a **problem**:

| Check | Problem when |
|---|---|
| skills, methods | a skill or method of the card is not in the CV (spaces / hyphens and capitals ignored; "agil…" counts for Agile) |
| jobs | the title or company of an experience entry is missing |
| education | the title or school of an education entry is missing |
| dates | the period of a job, study or gap is missing (`08/2024 – heute`; the dash may also be "-", "bis", "to"). Messy CVs: the period with years only ("2019 – 2021") is accepted too |
| projects, certificates | a name from the card is missing |
| German level | no line with "Deutsch" / "German" and the planned level; another CEFR level right after "Deutsch" (the text up to the next language name counts, so "Deutsch (C1), Englisch (B2) und …" is read correctly); or the German certificate missing (its words in order, punctuation free: "TestDaF, TDN 4" counts for "TestDaF (TDN 4)"). The same check runs for English and the other languages |
| sections | a needed section has no heading (not for `no_section_titles`) |
| name | `[NAME]` missing, another placeholder, or a part of the card's name in the text |
| personal data | words like Geburtsdatum, Staatsangehörigkeit, Familienstand, Foto, Führerschein, Hobbys, E-Mail, LinkedIn, date of birth, nationality, `@`, links; soft-skill words (teamfähig, belastbar, team player, …). Mixed-language CVs: the German and the English list |
| gender | German: female forms ("Entwicklerin", "Studentin", "Kauffrau"), male person nouns without "/in" ("Fachinformatiker", "Systemadministrator", "Werkstudent"), "erfahrener …" / "erfahrene … Engineer", an article before a neutral title ("zur Fachinformatiker/in", "eine Werkstudent/in"); English: he, she, his, her, Mr, Ms, … Words that are on the card itself are not counted. Mixed-language CVs: both checks ("student" counts as English in an English CV) |
| added skill | a skill name from any of the 1,200 cards (269 names) is in the CV but not in this plan. Names that are also everyday words (Go, R, Express, Combine, …) are left out |
| added company | one of ~60 well-known real companies (Google, SAP, Siemens, Zalando, Infosys, …) is named but not on the card |
| added number | a number that is not in the plan (dates, months and years of each entry count as in the plan); a percentage |
| years of experience | "N Jahre Berufserfahrung" / "N years of experience" with N ≠ `years_of_experience` (or the years of a job outside IT) |
| messy | a messy feature of the plan is not in the CV (table below) |

**Messy checks.** A messy CV must really have its features:

| Feature | Problem when |
|---|---|
| `year_only_dates`, `mixed_date_formats` | (the dates check) a planned period is missing |
| `unusual_section_order` | the `## ` headings are not in the planned order (a heading counts for the first section it names, most specific first: "Sprachkenntnisse" is languages, not skills) |
| `no_section_titles` | a heading, bold line or "Label:" line of at most 4 words names a section ("## Berufserfahrung", "**Skills**", "Sprachen:"); entry lines with a title or company do not count |
| `long_skill_list` | no block (text between blank lines) has all skills and methods, or that block has fewer lines than 80% of the items |
| `short_tasks` | a task bullet has more than 8 words (lines with a project, certificate or language name, tech lines, and skill lists are not tasks) |
| `mixed_languages` | headings part: fewer than 2 `## ` headings with a word of the other language only ("Experience", "Education" / "Berufserfahrung", "Kenntnisse"); summary or tasks part: no small word of the other language ("and", "with", "the" / "und", "mit", "der") beyond those in the plan's texts |
| `no_old_job_tasks`, `typos` | not checked: the plan has no tasks for the old entry, and typos are added in code |

The length is only a **warning** (short: 100–400 words, long: 180–900).

**Fixes:** if an answer has problems, the model gets its own CV back with the list of problems
and writes it again, up to 3 answers. The answer with the fewest problems is kept. The
conversation only grows (plan, answer 1, problems, answer 2, problems): the configured model API
requires the prior messages and answers 400 if an earlier answer is left out. If no answer
is usable (not JSON, cut off, declined), the CV is not saved and is tried again on the next run.
A CV that is saved with problems is listed in the report; `--redo-problems` writes them again.

**Checks on the whole set** (in the report):

- **Similarity:** for every two CVs in the same language, the share of 5-word sequences they
  have in common. From 50% on, two CVs count as almost the same; the report lists the 5 most
  similar pairs.
- **Repeated sentences:** sentences of 6+ words that are not from the cards and appear in more
  than one CV (stock phrases of the model).
- Counts per field and level, German level, CV language, format, batch, words per length, and a
  table of the messy features.

**How the checks were tested.** A CV built in code straight from the plan (all entries, all
skills, the given dates) was checked for all 600 first cards: 0 problems, so the checks raise no
false alarms on correct CVs. Then CVs were broken on purpose, one thing each: a skill, a date, a gap
and a company removed or changed, a certificate and a project renamed, a female title, a male
title, "Erfahrener / Erfahrene Linux Engineer", "She", a wrong German level (German and English
CV), added Kubernetes and Terraform, "Siemens", "40 %", "6 Jahre" instead of 4, a birth date, an
e-mail, the real name, a missing section, "teamfähig und belastbar", "zur Fachinformatiker/in",
a wrong level inside "Deutsch (C1) und Englisch (B2)", a shortened certificate. Each one was
found. Neutral forms ("Erfahrene/r", "Entwickler/innen", "erfahrene Teams", "erfahrene
Fachkraft", "als Fachinformatiker/in", "die Fachinformatiker/in-Ausbildung") and correct
variants (languages in one sentence, "TestDaF, TDN 4") were not flagged.

**The messy checks were tested the same way** (no API calls): a correct CV built in code for all
600 cards of the second batch, with every messy feature carried out, passes all checks (600 / 600),
and no typo is in a skill, title or company. Then the features were broken: sections in the usual
order (20 / 20 found), a section title in a no-titles CV (20 / 20), the skill list in two blocks
(20 / 20) or in one line (20 / 20), full tasks in a short-tasks CV (9 / 9), headings not in the
other language (6 / 6), no text in the other language (14 / 14). Year-only periods are accepted in
messy CVs (20 / 20) and found as missing dates in normal CVs (20 / 20).

## Settings

| Setting | Value | Why |
|---|---|---|
| Model | AI model configured in the script | the model of steps 3 and 4; cheap for 1,200 texts |
| Effort | `medium` | as in step 3 |
| `max_tokens` | 16,000 | thinking counts toward it |
| Output | JSON with one field `cv_text` (structured outputs) | no "Here is the CV:" before the text |
| Answers per CV | up to 3 | first answer + 2 fixes |
| Parallel requests | 4 (`--workers`) | |
| Prompt caching | on; two breakpoints for messy CVs | the system prompt is the same for every CV; `MESSY_RULES` for every messy CV |

## Cost

The configured AI model's recorded prices (checked 2026-12-15): $0.10 per million input tokens, $0.01 cache
read, $0.125 cache write, $0.50 output (thinking is billed as output). The report shows the cost
of the run and an estimate for all CVs, from the measured average per CV.

## Results (runs of 2026-12-15)

**1,200 of 1,200 CVs pass all checks.** 0 CVs failed. 1,105 passed with the first answer, 80
needed a second, 15 a third.

### First run: cv_0001 – cv_0600

The prompt was tried in three rounds of the first 10 cards (cv_0001 – cv_0010: 5 junior, 3 mid,
2 senior, one career changer; 7 German, 3 English):

| Round | Pass all checks | Fixes needed | What was changed after it |
|---|---|---|---|
| 1 | 10 / 10 | 3 CVs | the model put tools into tasks that did not name them ("Backup-Konzepte (Ansible, Python)"), wrote "paid IT experience", repeated "Ausbildung Ausbildung: …" in the summary; the word counts asked for were too high for the cards |
| 2 | 10 / 10 | 3 CVs | all three fixes were "added skill: DevOps": the prompt itself suggested a skill group "cloud & DevOps" |
| 3 | 10 / 10 | none | (the current prompt) |

- **Stopped once after 101 CVs** with a 400 error. A CV needed a third answer, and the script
  sent answer 2 without answer 1; the model API rejected a thinking block whose earlier
  messages were missing. Fixed (the conversation now only grows) and tested with a forced third
  answer; the run then went on from CV 102. A 400 error stops the whole run on purpose, so the
  bug cost only the 4 requests that were running.
- **Two checks were wrong** and flagged 3 correct CVs: a summary sentence "Deutsch (C1), Englisch
  (C1) und Spanisch (Muttersprache)" was read as "Spanisch C1", and "TestDaF, TDN 4" did not count
  for "TestDaF (TDN 4)". Both checks were fixed; these errors had also caused about 17 unneeded
  second answers.
- **A gender leak was found by reading CVs, not by the checks:** 8 German CVs of career changers
  said "Umschulung zur Fachinformatiker/in" (7×) or "zum" (1×): the title is neutral, the article
  is not. The article check was added and the 8 CVs were written again; all 8 pass now.

### Second run: cv_0601 – cv_1200 and the messy CVs

- **Test round:** 10 new cards, 4 of them messy and together covering all 9 features, 6 normal
  (junior / mid / senior, career changer, German and English). All 10 passed with the first
  answer. Read by hand: every messy feature was done as planned, nothing was added.
- **Two changes after the test** (asked for after reading the test CVs):
  1. The long skill list first had 5–9 skills more than the level's maximum on the card. Now the
     card has the normal number and the CV only shows the skills one per line, unsorted.
  2. **"Junior" only up to 3 years in the same job** (step 5). This took "Junior" off 90 cards of
     the first 600 (jobs of 37–118 months, e.g. "Junior Android Developer" for 7 years). Their
     plans changed, so these **90 CVs were written again**; the other 510 of the first 600 were
     kept. 6 test CVs whose cards changed were written again too.
- **Full run:** 680 CVs (590 new, 90 first-batch, the 6 test CVs again; 4 test CVs were kept),
  4 at a time, about 32 minutes, 0 failed.
- **One messy check was wrong** and flagged 8 correct CVs: "no text in the other language" counted
  small words like "of" in the JSON keys of the plan ("years_of_experience") as already there and
  asked for at least 3 more. Short CVs with one or two translated bullets ("REST interfaces for
  client projects") did not reach that. The model had translated the right parts in all 8. The
  check now counts only the texts of the plan and needs one such word; the 8 CVs pass without
  being written again. This error caused 18 unneeded second and third answers.
- **Two more gap label forms** were found in the report ("Job search (gap)", "### 10/2026 – heute ·
  Lücke"): added to the clean-up (see above). No gap label is left in any of the 1,200 texts.
- Problems that the model fixed with a second or third answer in this run: added skill 34,
  messy 20 (18 of them the wrong check above, 2 section order), gender 15, not allowed 2,
  name 1, missing date 1.

### All 1,200 CVs

| Field | junior | mid | senior | total |
|---|---|---|---|---|
| Frontend | 76 | 70 | 54 | 200 |
| Backend | 76 | 70 | 54 | 200 |
| Mobile | 70 | 64 | 46 | 180 |
| Fullstack | 70 | 64 | 46 | 180 |
| Data / AI | 70 | 64 | 46 | 180 |
| DevOps | 70 | 64 | 46 | 180 |
| Career changer | 48 | 24 | 8 | 80 |
| **total** | **480** | **420** | **300** | **1,200** |

- German level: B1 150, B2 210, C1 240, C2 140, native 460 (as on the cards, the same split in
  both batches)
- CV language: German 922 (77%), English 278 (23%)
- format: classic table 394, modern profile 304, compact one page 171, skills first 142,
  Europass 106, project list 83
- words: short 68–285 (median 150), long 110–397 (median 208); median first batch 176, second
  batch 172. 183 CVs are outside the warning range (short ones under 100 words, long ones under
  180): cards with few entries, and messy CVs with short tasks.
- **Gap labels removed in code:** 178 lines in 178 CVs. No "Lücke", "Gap" or "Pause" label is
  left in the texts.
- **Similarity:** 463,084 pairs compared, highest 14% (two Angular juniors; also a first-batch and
  a second-batch Data Scientist), median 0%. **0 pairs are almost the same.**
- **Repeated sentences:** only short ones, at most 10 times in 1,200 CVs ("Ausbildung als
  Fachinformatiker/in für Anwendungsentwicklung (IHK)." 10×, "Projekt: Code-Reviews und
  Pair-Programming" 3×).

**Messy CVs: 200 of 200 pass all checks.**

| Feature | CVs |
|---|---|
| typos | 65 (170 typos, 2–4 per CV) |
| mixed_languages | 62 |
| long_skill_list | 61 |
| short_tasks | 38 |
| unusual_section_order | 32 |
| year_only_dates | 31 |
| no_section_titles | 30 |
| mixed_date_formats | 27 |
| no_old_job_tasks | 23 |

1 feature: 77 CVs, 2: 77, 3: 46. Words 68–363, median 164 (normal CVs: 176). Checked in all 23
CVs: the old entries without tasks have no bullets.

**Read by hand:** the 4 messy test CVs, the skill lists of 2 of them after they were written
again, 3 more
messy CVs of the full run (mixed languages with no section titles and typos, short tasks, year-only
dates with mixed languages and short tasks) and a first-batch CV written again for the Junior rule
(cv_0011: its 66-month first job is now "Frontend Engineer"). No invented facts were found. A scan
of all 1,200 texts found no words of the plan ("messy", "skill_list", "years_of_experience"), no
mention of typos, and no "Junior" job of more than 3 years.

Examples: `data/cvs/example_cvs.md` (cv_0005 junior, cv_0006 senior, cv_0002 career changer;
messy: cv_0619 with typos, no section titles and a long skill list; cv_0612 with mixed languages
and short tasks).

### Cost

| Run | Answers | Cost |
|---|---|---|
| first run: test rounds, 600 CVs, 8 written again, lost requests | 600 CVs | about $0.99 |
| second run: test of 10 CVs | 10 CVs | $0.02 |
| 6 test CVs written again after the two changes | 6 CVs | $0.01 |
| full run (590 new, 90 first-batch for the Junior rule, 6 test CVs again) | 680 CVs | $1.10 |
| **total** | | **about $2.12** |

The 1,200 CVs in the output cost $1.91 ($0.00159 per CV); the rest were replaced answers and tests.
Full run: 1.06M input tokens, 1.87M cache-read tokens, 1.96M output tokens including thinking. A
messy CV costs about $0.0019, a normal one about $0.0015.

## Known limits

- **Length comes from the cards.** A card has 2–4 short tasks per entry and the model must not
  add anything, so "long" CVs have about 200–350 words, not the 500+ of a real long CV.
- **Checks look for strings, not meaning.** A skill counts as there if its name is anywhere in
  the text, not only in the skills section. A task that is rephrased so that it says something
  new is not found, unless it adds a skill, company or number from the lists.
- **The number check is loose for small numbers:** 1–12 are always in the plan (months), so a
  made-up "3 Projekte" is not found. In CVs with year-only dates the months are not in the plan,
  so a "(6 Monate)" the model works out is flagged.
- **The gender check uses word lists.** It knows the person nouns of the cards and the common
  CV adjectives; a gendered word outside these lists is not found.
- **"Added skill" only knows the 269 skill names of the cards**, not the 1,439 names in the job
  ads.
- **Things from the cards are kept**, also odd ones: a doctorate at a Technische Hochschule
  (cv_0004), the same fake company name in two cities on different cards, or a study abroad that
  shows where the person comes from.
- The similarity check compares CVs of the same language only.
- **The gap clean-up knows the labels Lücke, Lücke im Lebenslauf, Gap and Pause** in the forms of
  the table. If a CV written again uses another one ("Auszeit", "Unterbrechung"), it stays; the
  report counts only the four known labels left in the texts.
- **Messy checks are rough.** The mixed-language check only needs one small word of the other
  language, so a CV with one translated bullet out of three passes. A year-only period of one year
  ("2022") counts as found if that year is anywhere in the text. "Unsorted" is not checked: the
  plan gives a shuffled order, and the check only looks for one item per line.
- **Typos are only in words of 6+ letters**, never in skills, names, titles or dates. Real typos
  also hit short words and names; these do not.
- In the summary, some CVs (18 of 1,200, in both batches) write the target role as "Target role:
  …", which reads like a form.
