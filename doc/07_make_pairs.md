# Step 7: Make CV + job pairs

Script: `scripts/make_pairs.py` (no API calls, runs in about 7 seconds)
Input: `data/cvs/cv_profiles.jsonl` (cards: field, level, skills), `data/cvs/cvs.jsonl` (CV texts, check
results), `data/extracted/jobs_final.jsonl` (839 job ads). All read only.

Every CV is paired with 5 job ads: 2 that should fit well, 2 that fit partly and 1 that does not
fit. The script saves its guess as `expected_fit` (good / medium / bad). It is only for checking
later: it comes from simple rules, not from reading the texts.

| Output | Content |
|---|---|
| `data/pairs/pairs.jsonl` | 6,000 pairs, one per line (ids and facts; the texts stay in the input files) |
| `data/pairs/pairs_report.md` | counts, job use, train / test (also printed at the end of a run) |
| `data/pairs/example_pairs.md` | one good, one medium and one bad pair from the test set, with the job ad and the CV |

## How to run

```bash
.venv/bin/python scripts/make_pairs.py
```

The script stops if a CV is missing from `cvs.jsonl` or still has a problem from step 6. Every
random choice has a fixed seed, so a second run gives the same file, byte for byte (checked, also
with another `PYTHONHASHSEED`).

## A pair

```json
{"pair_id": "cv_0001_2", "split": "train", "cv_id": "cv_0001", "job_refnr": "10001-1004153049-S",
 "expected_fit": "good", "cv_field": "DevOps", "cv_level": "mid", "cv_career_changer": false,
 "cv_messy": false, "cv_target_role": "Linux Engineer", "job_title": "MongoDB Administrator (m/w/d)",
 "job_field": "DevOps", "job_category": "DevOps", "field_relation": "same", "skill_match": 0.5,
 "matched_skills": ["..."], "missing_skills": ["..."], "level_gap": "none", "german_gap": false}
```

| Field | Meaning |
|---|---|
| `pair_id` | CV id and a number 1–5. The 5 jobs of a CV are in random order, so the number says nothing about the fit |
| `split` | `train` or `test`, the same for all 5 pairs of a CV |
| `job_refnr` | the `refnr` of the ad in `jobs_final.jsonl` |
| `job_field` | the field the script gives the job (see below); `job_category` is the search word that found the ad |
| `field_relation` | `same`, `close` or `far` (CV field vs job field) |
| `skill_match` | share of the job's skills that are on the CV (0–1) |
| `matched_skills`, `missing_skills` | the job's skills on the CV, and its must-have skills not on the CV |
| `level_gap` | `cv_below`: the job asks for clearly more experience; `cv_above`: a junior job for a senior; else `none` |
| `german_gap` | the job requires a higher German level than the CV has |

To get the texts: the CV text is `cv_text` in `cvs.jsonl` (by `cv_id`), the job ad is
`full_description` in `jobs_final.jsonl` (by `refnr`).

## The rules

### The field of a job

The ads have a `category`, but that is only the search word that found them: 71 "Frontend" ads
are full-stack jobs, and 55 "Mobile" ads are IT support, device management or product jobs that
mention iPhones and Android phones. So the script
gives each job its own field, in this order:

1. **Not a developer job** → `Other IT`. Titles with support, technician, help desk, rollout, SAP / ABAP, product
   owner / manager, project manager / lead, scrum master, tester / QA / quality, mobile device management,
   low code, VBA, data steward and similar.
2. **Field words in the title**, the first that matches: full stack → Fullstack; DevOps, SRE →
   DevOps; mobile, iOS, Android, app developer, Flutter, React Native, Swift → Mobile; frontend,
   UI, web developer → Frontend; data, machine learning, AI / KI, analyst, BI → Data / AI; cloud,
   platform, infrastructure, system administrator, Linux, network → DevOps; backend → Backend; a
   backend language together with Angular / React / Vue ("Java / Angular Entwickler") → Fullstack;
   a programming language alone ("Senior Java Developer", "C#/.NET Softwareentwickler") → Backend.
3. **The skills**: the field whose skill lists from step 5 share the most skills with the ad
   (everyday tools like Git, Docker and Jira do not count). On a tie, the ad's category, if it is one of them.
4. **Too few skills to tell** (fewer than 2 in any field): the ad's category.

Result: from the title 730 ads, from the skills 103, from the category 6.

| Job field | Ads |
|---|---|
| Fullstack | 199 |
| Data / AI | 164 |
| DevOps | 158 |
| Backend | 152 |
| Other IT | 102 |
| Frontend | 45 |
| Mobile | 19 |

All 45 Frontend and 19 Mobile jobs were read by hand (they are scarce, see below), along with
all Other IT jobs and every job whose field changed while the rules were being tuned.

### Close fields

| CV field | close job fields |
|---|---|
| Frontend | Fullstack, Mobile |
| Backend | Fullstack, DevOps, Data / AI |
| Mobile | Frontend, Fullstack |
| Fullstack | Frontend, Backend, Mobile |
| Data / AI | Backend |
| DevOps | Backend |

Everything else is far. Other IT is far from every CV field.

### Skill match

`skill_match` = the job's skills that are on the CV ÷ all the job's skills. A nice-to-have skill
counts half, on both sides. Names are compared ignoring capitals, with a few spellings joined
("Kotlin Coroutines" = "Coroutines", "Apple iOS" = "iOS", "Azure Kubernetes Service" = "AKS").
All 269 skill names on the cards also appear in the job ads, so the names mostly match already.

Everyday tools (Git, GitHub, GitLab, Jira, Confluence, Docker, CI/CD, Linux, Postman, VS Code,
Copilot, AI coding assistants, Cursor) and the methods (Agile, Scrum, Kanban) count in the share. But
they are not enough on their own: good and medium pairs need at least 2 matching skills that are
not on this list.

### expected_fit

| expected_fit | Rule |
|---|---|
| **good** | same field; skill match at least 40%; at least 2 real skills in common; for developer jobs (Frontend, Backend, Mobile, Fullstack) the CV has one of the job's programming languages, if the job names any |
| **medium** | skill match 20–39% with at least 2 real skills in common, in a same or close field (a far field only when nothing else is left); never an Other IT job |
| **bad** | far field; skill match at most 15%; at most 1 real skill in common |

Pairs that fit none of the rules (for example a close field with 60% of the skills, or a far
field with 30%) are not used: they are in between, and a guess would be unreliable.

The language rule came from reading samples: without it, a .NET developer was "good" for a
Python / OpenCV job, through Microservices, Kubernetes and everyday tools. For DevOps and data jobs
the language is a tool (Python for scripts), so the rule does not apply there.

**Picked first** among the jobs that qualify:

- good: jobs with at least 50% skill match, then jobs without a level or German gap.
- medium: same or close field before far field.
- then always the job used least so far, then a fixed random order.

The level and the German level are not part of the rules, only of the order. They are saved in
the pair (`level_gap`, `german_gap`) for the check later.

### Using the jobs evenly

- No job is used more than 15 times.
- **Good jobs are picked first**: they are the scarcest. CVs with the fewest good jobs go first. If
  a CV finds all its good jobs full, the script tries to move another CV from a full job to a free
  one.
- **Then medium, then bad**, each time the least-used job. The bad picks, which have the most
  choice, fill the jobs that are used least.
- **Other IT jobs** can only be bad pairs. If every job counted the same, they would fill more
  than half of the bad pairs: a developer next to an IT support job, every time. So they fill at
  most a third (445 of 1,335). Most bad pairs put a developer CV next to a developer job of a far
  field. Because of this rule, Other IT jobs are used less: 4.4 times on average, against 7.2 overall.
- No CV gets two ads with the same title and employer (5 title + employer pairs appear twice in the data).

### When the plan cannot be met

The plan is 2 good, 2 medium and 1 bad per CV. Some CVs cannot get that under the limit of 15:

- **Mobile.** The ads have 184 mobile CVs to serve but only 19 mobile jobs, and few per platform:
  5 iOS jobs, 6 Android jobs and 3 React Native jobs that a CV of that stack fits well. No job
  is a good fit for a Flutter CV: the three mobile ads that name Flutter also ask for Go, for Java
  and Kotlin, or for a Java backend, so a Flutter CV covers at most 36% of their skills or lacks
  their language.
  Giving every iOS CV 2 good jobs would need 26 uses per iOS job, and for Flutter it is not
  possible at all.
- **Go and Node.js backend.** Few ads (4 and 9 good jobs).

**What the script does:** a CV without enough good jobs gets a medium job in their place. A CV that
also runs out of medium jobs gets a bad one. The labels follow the rules in every pair. The limit
of 15 and the 5 jobs per CV hold. The report lists the CVs that are short, by stack.

## Train / test split

- **By CV:** 90% of the CVs for training (1,080), 10% for testing (120). All 5 pairs of a CV are in
  the same split, so no test CV is in training.
- **Messy CVs** are split on their own: 180 train, 20 test (17% in both).
- Inside each group, the CVs are sorted by field, level and group (career changers), and every
  10th is taken from a random start. So the test set has the same mix as the whole, within one CV
  per field.
- **Job ads are shared:** 430 ads appear in test pairs, all of them also in train pairs. The
  split tests new CVs, not new jobs. A split by job as well would need its own set of job ads.

## Checks

The script checks its output and stops with an error if any check fails:

- 5 different jobs per CV, at most 2 good, at most 4 good + medium, at least 1 bad;
- the label of every pair, computed again from the card and the ad, follows the rules;
- no job used more than 15 times;
- every CV has pairs; no CV is in both train and test; every pair has the split of its CV.

Read by hand: samples of each kind (good under 50% and over, medium same / close / far field,
bad with a developer job and with an Other IT job), 4–7 each, after every change of the rules.

## Results (run of 2026-12-15)

**6,000 pairs, all checks pass.** 835 of the 839 job ads are used. The other 4 have no skills
in the ad, so no rule can judge them.

| expected_fit | pairs | share | plan |
|---|---|---|---|
| good | 2,147 | 36% | 2,400 |
| medium | 2,518 | 42% | 2,400 |
| bad | 1,335 | 22% | 1,200 |

| CVs by their mix | CVs |
|---|---|
| 2 good, 2 medium, 1 bad | 1,003 |
| 1 good, 3 medium, 1 bad | 75 |
| 0 good, 4 medium, 1 bad | 62 |
| fewer than 4 good + medium (more bad) | 60, all mobile |

191 CVs have fewer than 2 good jobs: 153 mobile, 29 backend (Go, Node.js, Python), 9 DevOps.

| CV field | CVs | good | medium | bad |
|---|---|---|---|---|
| Frontend | 220 | 440 | 440 | 220 |
| Backend | 212 | 378 | 470 | 212 |
| Mobile | 184 | 176 | 425 | 319 |
| Fullstack | 198 | 396 | 396 | 198 |
| Data / AI | 196 | 392 | 392 | 196 |
| DevOps | 190 | 365 | 395 | 190 |

- **Good pairs:** median skill match 53%, 1,871 with at least 50%, 276 with 40–49%. 6% have a
  level gap, 5% a German gap.
- **Medium pairs:** 1,160 same field, 1,275 close field, 83 far field; median skill match 25%.
- **Bad pairs:** 1,100 of 1,335 share no skill with the job. Job fields: Other IT 445, DevOps 300,
  Data / AI 284, Backend 212, Fullstack 79, Frontend 15.
- **Job use:** median 7 per ad, mean 7.2. 734 ads are used 4–9 times, 38 ads 10–12, 63 ads 13–15.
  Frontend (11.4 on average) and Mobile (14.2) jobs are near the limit: there are few of them
  and many CVs of those fields.
- **Train:** 1,080 CVs, 5,400 pairs (1,930 good, 2,268 medium, 1,202 bad). **Test:** 120 CVs, 600
  pairs (217 good, 250 medium, 133 bad).

Examples: `data/pairs/example_pairs.md`. A junior ML engineer and a BMW PhD position on model
compression (good, 70%), an Android developer and a Java / Kotlin / Angular full-stack job
(medium, close field, 33%), a Cloud engineer and a PHP / TypeScript full-stack job (bad, 0%).

## Known limits

- **expected_fit is a guess from skill names and fields**, not from reading the texts. A job
  whose ad lists few skills is judged on those few. The tasks, the industry and the experience
  are not looked at (the level and German gaps are only saved).
- **The skill lists of the ads are wish lists.** A job with 12 must-have skills is hard to reach
  50% for, even for a perfect candidate, and a junior with 6 skills rarely does. This is why
  good starts at 40%.
- **Medium is the fuzzy class.** Some medium pairs rest on general skills like REST, GraphQL or
  GitHub Actions ("some skills match"), which a reader may call bad.
- **Mobile CVs have fewer good pairs** (176 for 184 CVs, instead of 368). This comes from the data:
  the job ads are from searches with few mobile results.
- **Device names count as skills.** "iOS" in an IT support ad (the phones) is the same skill name
  as "iOS" for a developer. Other IT jobs are therefore never used as medium pairs.
- **The job field rules were tuned on these 839 ads.** New ads would need the same check by hand.
- **Jobs are shared between train and test** (see above).
