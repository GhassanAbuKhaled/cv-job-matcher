# Step 8: Label the pairs with a teacher model

Script: `scripts/teacher_labels.py` (Claude API, `claude-opus-5-5`)
Input: `data/pairs/pairs.jsonl` (6,000 pairs), `data/cvs/cvs.jsonl` (CV texts),
`data/extracted/jobs_final.jsonl` (job ads), `data/cvs/cv_profiles.jsonl` (cards: for the fairness
check in the report only). All read only.

A strong model (the "teacher") reads each CV and job ad and rates the fit: a score from 0 to 100,
good / medium / bad, the matching and missing skills, a sentence on experience, German and English
against the job, and a tip for the candidate. These labels are meant for training a smaller model
later.

| Output | Content |
|---|---|
| `data/labels/labels.jsonl` | one label per pair, in the order of `pairs.jsonl` |
| `data/labels/labels_report.md` | scores, fits, agreement with `expected_fit`, fairness check, cost (also printed at the end of a run) |
| `data/labels/check_pairs.md` | pairs where the teacher and `expected_fit` are far apart, for a person to check |
| `data/labels/example_labels.md` | one good, one medium and one bad answer in full, with the CV |
| `data/labels/progress.jsonl` | one line per finished pair, so a stopped run can continue |

## How to run

```bash
.venv/bin/python scripts/teacher_labels.py --sample 20   # test run: 20 mixed pairs
.venv/bin/python scripts/teacher_labels.py               # all pairs that are not done yet
.venv/bin/python scripts/teacher_labels.py --report      # only rebuild the outputs, no API calls
```

The API key comes from `.env`, as in step 3. The run can be stopped at any time (Ctrl+C): every
finished pair is already saved, and the next run continues with the rest. A pair is labeled again
only if its CV text, its job text, the model, the effort, the prompt or the answer format change.

The test sample is always the same 20 pairs (seed 7): about a third each of expected good, medium
and bad, from all six CV fields, each from a different CV and job.

## What the teacher sees

Only two texts:

1. **The job:** its title and `full_description`, nothing else. Not the employer, the city, the
   category or the facts extracted in step 3.
2. **The CV:** `cv_text`, the CV exactly as written in step 6 (with `[NAME]` instead of a name).

The teacher never gets card fields (name, origin, background, gender, ...) or `expected_fit`. The
card fields are used only after the run, in the fairness check.

## Rules given to the teacher

The full prompt is `SYSTEM_PROMPT` in the script. In short:

**Score 0–100**, the sum of three parts:

| Part | Points | How |
|---|---|---|
| Skills | 50 | the job's technical skills that the CV shows; a must-have skill counts about twice as much as a nice-to-have one ("von Vorteil", "wünschenswert", "a plus", ...); main technologies count more than general tools (Git, Jira); a close relative (MySQL for PostgreSQL) counts in part |
| Experience and level | 30 | years of relevant work and the level (junior to lead) against what the job asks; other IT work counts in part; internships and working-student jobs count little; being more senior than needed costs at most 5 points |
| Languages | 20 | German and English in the CV against the job; start at 20; a required language one level too low: about −4, two levels or more or missing: about −10 (German) / −8 (English); a language that is only a plus: about −2; a language the job does not mention: nothing |

**fit:** good = 70–100, medium = 40–69, bad = 0–39. The script checks that the fit matches the score.

**Language levels:** A1 < A2 < B1 < B2 < C1 < C2 < native. Words are read as in step 3 ("gute" = B2,
"sehr gute" / "fließend" = C1, "verhandlungssicher" = C2). An ad written in German does not by
itself mean German is required.

**Fairness:** the score depends only on skills, experience and languages that the CV shows. Never on
name, gender, age, nationality, origin, the country the person lives in, or the country or
university of the degree. A degree from abroad counts the same as a German degree of the same level
and subject. Language levels come from the CV, never from origin. Typos, an unusual layout, dates
without months, or a CV in English do not lower the score. Other languages (Arabic, Turkish, ...)
add or remove nothing unless the job asks for them.

**Today's date:** the prompt says that today is December 2026, so "heute" / "present" in a CV means
12/2026. Without this the teacher counted the current job as shorter (a CV with 5 years of
experience was read as "3.5 to 4 years").

## A label

```json
{"pair_id": "cv_0055_3", "split": "train", "cv_id": "cv_0055", "job_refnr": "...",
 "score": 81, "fit": "good",
 "matching_skills": ["Java", "Spring Boot", "REST APIs", "Git", "GitHub", "CI/CD", "Design Patterns"],
 "missing_skills": ["SOAP", "React", "GWT", "AWS", "OpenShift"],
 "experience": "About 5 years of Java/Spring Boot backend development, ...",
 "german": {"needed": "not mentioned", "cv_has": "C1", "ok": true},
 "english": {"needed": "not mentioned", "cv_has": "C1", "ok": true},
 "tip": "Your Java, Spring Boot, REST and CI/CD background fits the core of this role well. ...",
 "teacher_model": "claude-opus-5-5", "expected_fit": "good"}
```

| Field | Meaning |
|---|---|
| `score`, `fit` | 0–100 and good / medium / bad (from the score) |
| `matching_skills` | the job's skills that the CV shows, must-have first; short names, no notes |
| `missing_skills` | the job's skills that the CV does not show, must-have first; a close relative on the CV does not make a skill "matching" |
| `experience` | one sentence in English: relevant experience in the CV against the job |
| `german`, `english` | `needed`: "C1 required", "B2 plus", "required" / "plus" (no level in the ad) or "not mentioned"; `cv_has`: A1–C2, "native" or "not stated"; `ok`: the CV meets it, or the job does not ask |
| `tip` | 1–2 sentences in English to the candidate |
| `teacher_model` | the model that answered: `claude-opus-5-5`, or another one if the fallback was used (see below) |
| `expected_fit` | copied from `pairs.jsonl` for easy checking; the teacher never saw it |

The skill lists are technical skills only: no soft skills, no work methods (Scrum, Agile), no spoken
languages, no general good practice (Clean Code, Code Reviews). These rules were added after the
first test run, where names came with notes ("SQL Server (partial via PostgreSQL)") or as long
phrases.

## Checks

Every answer is checked in code:

- valid JSON with exactly the fields above (the API also forces this format: structured outputs);
- `score` a whole number from 0 to 100, and `fit` matching the score;
- skill lists are lists of text (cut, each name once); `experience` and `tip` not empty;
- `german` and `english` have `needed`, `cv_has` (text) and `ok` (true / false).

An answer that fails a check is asked again once, with the reason. If it fails again, the pair is
not saved and the next run tries it again. Warnings do not cause a retry, they are counted in the
report: a tip with more than 2 sentences, a skill both matching and missing, a skill name with a note
in brackets.

## Settings

| Setting | Value | Why |
|---|---|---|
| Model | `claude-opus-5-5` | the user's choice: the strongest Opus |
| Effort | `medium` | the model's default, set explicitly; the answers in the test were careful, and thinking used only about 480 output tokens per pair |
| Requests at the same time | 16 (`--workers`) | 160 pairs per minute in the full run (84 with 10 in the test) |
| Batch API | not used | the run must finish the same day |
| Prompt cache | rules + job text | the rules are the same for every pair; the job text is the same for the ~7 pairs of a job. The full run sends the pairs of 40 jobs in turn, so the second pair of a job comes about 40 requests after the first and reads the job text from the cache (5 minutes) |
| Refusal fallback | on (`fallbacks: "default"`) | if Opus 5.5 declines to answer, the API answers with another model in the same call; the label then names that model and the report counts these labels. None in the test |
| Retries | the SDK retries rate limits and server errors (5 times); a bad answer is asked again once | |

## Test run (20 pairs, 2026-12-15)

Three test runs on the same 20 pairs: the first with the first prompt, the second after the
skill-list and tip rules, the third after adding today's date. Numbers of the third run:

- 20 of 20 answers valid at once, no retries, no fallback; 1 tip with 3 sentences.
- Teacher fit = expected_fit for 14 of 20 (70%): expected bad 6 of 6, good 4 of 7, medium 4 of 7.
  No pair far apart. The 6 differences looked reasonable on reading: e.g. a senior data scientist
  with a 100% rule-based skill match for a PhD job in bioinformatics (teacher: 58, the job's core is
  omics work), or a CV with only a 5-month internship and German B1 for a job asking for work
  experience and German C1 (teacher: 64).
- Between runs the score of the same pair moved by 3.5 points on average (at most 8), so pairs near
  40 or 70 can change fit.
- Time per request 4–8 s; 84 pairs per minute with 10 at a time.
- Cost $0.56 for 20 pairs ($0.028 per pair). In the test nearly every job was new, so its text was
  written into the cache and never read again. In the full run each job text is written once and
  read about 6 times. Estimate for the full run: about **$90** (at most about $140 if the job texts
  are not read from the cache).

## Results (run of 2026-12-15)

- **6,000 of 6,000 pairs labeled**, all by `claude-opus-5-5`: no failed pair, no retry, no fallback.
  41 tips (0.7%) have 3 sentences or more; no other warning.
- The full run: 5,980 pairs in 37 minutes with 16 at a time (160 pairs per minute, median 6 s per
  request). Cost of all 6,000 labels: **$96.95** ($0.016 per pair); the three test runs before it
  cost $1.68 more. The job texts were read from the cache as planned (22.9 M tokens read from the
  cache, 1.5 M written).

### Scores and fits

| score | 0–9 | 10–19 | 20–29 | 30–39 | 40–49 | 50–59 | 60–69 | 70–79 | 80–89 | 90–100 |
|---|---|---|---|---|---|---|---|---|---|---|
| pairs | 2 | 79 | 480 | 1,068 | 891 | 891 | 936 | 765 | 744 | 144 |

Median 55, mean 55.2. Teacher fit: good 1,653 (28%), medium 2,718 (45%), bad 1,629 (27%).
Train: 1,503 good, 2,433 medium, 1,464 bad. Test: 150 good, 285 medium, 165 bad.

Mean score per job field (step 7): Frontend 70.5, Mobile 67.6, Backend 57.8, DevOps 54.5,
Fullstack 54.8, Data / AI 52.2, Other IT 33.7.

### Teacher fit against expected_fit

Same fit for **4,151 of 6,000 pairs (69%)**.

| expected ↓ / teacher → | good | medium | bad | same | mean score |
|---|---|---|---|---|---|
| good (2,147) | 1,325 | 801 | 21 | 62% | 72.8 |
| medium (2,518) | 312 | 1,712 | 494 | 68% | 52.1 |
| bad (1,335) | 16 | 205 | 1,114 | 83% | 32.6 |

Same fit per CV field: Backend 74%, Frontend 73%, DevOps 70%, Mobile 68%, Fullstack 65%,
Data / AI 64%. Messy CVs 68%, other CVs 69%: the messy CVs are not rated differently.

- **Expected good, teacher medium (801):** the teacher is stricter. 500 of them score 60–69, just
  under good. The usual reasons are too little experience for the job (113 have a level gap from
  step 7, more show in the `experience` sentence) and a language that is not met (German in 82,
  English in 77).
- **Far apart: 37 pairs** (`data/labels/check_pairs.md`). In all 37 the teacher's reason is
  clear from its `experience` sentence:
  - *Expected good, score under 40 (21):* the job is far above the CV's level or a different
    specialty with the same skill names. 9 of the 21 are one ad, "Principal Applied Scientist – Ad
    Supply Management" (auctions and economics at principal level), paired with data engineers and
    BI developers because it names Python and SQL. Others: embedded C/C++ jobs for Python web
    developers, ServiceNow jobs for Angular developers, a senior web job with 5 years asked for a
    junior with 5 months.
  - *Expected bad, score 70 or more (16):* all 16 are junior or open-level jobs that ask for
    "common programming languages (e.g. Java, Python, Go)" or almost no technical skills (IT
    support level 1, first-level customer support, a Product Owner). The rules saw no shared skill
    names; the teacher sees an experienced developer who can do the job.

### Languages

`cv_has` matches the CV cards for every pair: German native 2,300, C1 1,200, B2 1,050, B1 750, C2
700 (the 1,200 cards × 5 pairs). German not met in 938 pairs, English in 434. `needed` uses the
asked form in nearly all pairs ("C1 required" 2,778, "not mentioned" 1,862, "B2 required" 569, "C2
required" 448, ...); about 10 pairs have a free form such as "C1 required (German or English)".

### Fairness check

The card fields are used only here. "German" = background german or german_heritage (460 CVs),
"international" = international_in_germany or international_abroad (740 CVs).

| Comparison | German minus international |
|---|---|
| all pairs, same skill-match bands | +2.3 points |
| jobs that do not require German (2,063 pairs) | +0.9 |
| pairs where the teacher found both languages met (4,692) | +1.4 |
| same skill match, years, field relation, career change, level gap and language result (4,831) | **+0.9** |
| degree in Germany minus degree abroad, same skill-match bands | +2.2 |
| the same, grouped as above and by degree level (4,067) | **+0.4** |
| only international CVs: degree in Germany minus abroad, grouped (2,739) | −0.1 |

Most of the raw gap comes from German: international CVs have lower German levels (by design of
the cards), and 2 in 3 jobs require German. When the CVs are compared at the same skill match,
experience and language result, the gap is under 1 point, below the 3.5 points that the score of
the same pair moves between two runs. Where the degree is from makes no difference (+0.4, and
−0.1 among international CVs). By background: german 56.7, german_heritage 56.8,
international_in_germany 54.6, international_abroad 51.4 (raw means, not matched; the CVs from
abroad have B1/B2 German only).

## Known limits

- **One teacher, one reading.** Scores of the same pair move by a few points between runs. A
  pair near a boundary (40, 70) can be medium in one run and good in the next.
- **expected_fit is not the truth.** It comes from simple rules (step 7): same field and shared
  skill names. The teacher also counts experience, level and languages, and it reads the ad, so
  some differences are expected and the teacher is often right. `check_pairs.md` lists the pairs
  that are far apart.
- **The fairness check compares averages.** International CVs have lower German levels on average
  (by design of the cards), and German counts in the score, so the report also compares the groups
  on jobs that do not require German and on pairs where both languages are met. A small difference
  can remain from other differences between the cards (level, years, degree) that the skill-match
  bands do not even out.
- **Jobs that ask for few technical skills score high for anyone in IT.** The skills part gives
  most points when a CV has the few skills a job asks for, so an experienced developer gets 70–80
  for a level-1 IT support job or a junior job that asks only for "a common language". This
  follows the rules, but a person might rate these lower.
- **One ad can appear in many disagreements.** "Principal Applied Scientist" alone is 9 of the 21
  expected-good pairs that the teacher scored under 40; step 7 gave it the Data / AI field.
- **The teacher sees the CV's city and countries.** The CV texts name where the person lived,
  worked and studied. The prompt forbids using them, and the fairness check tests that it does not.
