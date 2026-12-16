# Step 12: The new-style test (new CVs, new jobs)

| Part | Script | Status |
|---|---|---|
| 1. New jobs | `scripts/ood_jobs.py` | done 2026-12-16: 72 downloaded, **61 new IT ads**, $0.04 |
| 2. New CVs | `scripts/ood_make_cvs.py` | done 2026-12-16: **30 CVs**, all checks pass, $0.95 |
| 3. Pairs | `scripts/ood_make_pairs.py` | done 2026-12-16: **150 pairs**, no cost |
| 4. Teacher | `scripts/ood_teacher.py` | done 2026-12-16: **150 labels**, $3.54 |
| 5. Exam | `scripts/eval_modal.py --mode ood`, `scripts/ood_eval_report.py` | done 2026-12-16: trained + base, $0.43 |

Everything is in `data/ood/`.

The test of step 11 used new CVs, but CVs of the same kind as the training data: written by the same
script from the same kind of cards, with the same layouts, lengths and skill lists, and paired with
the same 839 job ads. This step asks whether the trained model still works when **both sides are
new**: job ads it has never seen, and CVs written in a way it has never seen.

## 1. New jobs

```bash
python3 scripts/ood_jobs.py download          # step 1, ads whose refnr is not in data/raw/jobs_raw.jsonl
python3 scripts/ood_jobs.py clean             # step 2 + copies of old ads removed
.venv/bin/python scripts/ood_jobs.py extract  # step 3 (claude-haiku-5-5)
python3 scripts/ood_jobs.py merge             # step 4 (config/skill_aliases.txt)
```

The scripts of steps 1–4 run **unchanged**: `ood_jobs.py` only points their file paths to
`data/ood/` (same searches, same cleaning rules, same prompt, model and checks for the facts, same
skill-name mapping).

- **Download:** 12 ads per category (72), with the keywords and cities of step 1. Every `refnr` of
  `data/raw/jobs_raw.jsonl` is skipped. Run on 2026-12-16 (one day after step 1), 5 minutes.
- **Clean:** step 2 removed 2 short ads. Then one extra step for this test: **a new refnr can still be
  an old job** (posted again, or the same text for another city). An ad is removed when it has the
  same title and employer as an old ad (any city), or at least 90% of its text is the same as an old
  ad (5-word sequences, as in step 2). This removed **6 ads** (in `data/ood/clean/removed_ads.jsonl`,
  step 8), e.g. a PwC DevOps ad and an esveo full-stack ad posted again with a new number. 64 ads left.
- **Extract:** 3 ads are not IT (a sales job, two wind-turbine technician jobs). **61 new IT ads**
  in `data/ood/extracted/jobs_final.jsonl`. 1 ad was retried once, none kept with a warning. Cost $0.04.

| Job field (step 7 rules) | Fullstack | Data / AI | Backend | DevOps | Frontend | Mobile | Other IT |
|---|---|---|---|---|---|---|---|
| new ads | 15 | 12 | 9 | 9 | 6 | 5 | 5 |

## 2. New CVs

```bash
.venv/bin/python scripts/ood_make_cvs.py --limit 3     # test run
.venv/bin/python scripts/ood_make_cvs.py               # all 30
.venv/bin/python scripts/ood_make_cvs.py --report      # no API calls: check the saved CVs again
```

**Model `claude-sonnet-5-5`** (effort medium), not Haiku and **not the cards of step 5**. The model
gets only a short persona and writes a free CV: it invents the employers, tasks, projects, skills,
results and layout itself. Example (ood_28):

```
Target job: Linux / DevOps Engineer (DevOps); main stack: Linux, networking, Ansible, Docker, Zabbix
Level: mid, 3 years of paid IT work
Career change into IT, earlier career: 8 years as an electrician
Education: Ausbildung Elektroniker/in für Energie- und Gebäudetechnik; Linux and network certificates (LPIC-1, CCNA)
Where: vocational training and work in Germany, lives in Kassel
Languages: German: native; English: B1
CV language: German
Length: about 2 pages
Format: classic German tabular Lebenslauf: dates in a left column, entries on the right
Messy: dates with years only, no months; no section headings at all; parts only separated by blank lines
```

The persona has no name, no gender and no group label. The 30 personas are written by hand in the
script (`PERSONAS`) and saved to `data/ood/cvs/personas.jsonl`, with fields the model never sees
(`background`, degree level and country): **these are used only for the fairness check**.

### The mix

| | |
|---|---|
| field | 5 per field: 4 regular CVs + 1 career changer each (Frontend, Backend, Mobile, Fullstack, Data / AI, DevOps) |
| level | junior 10, mid 12, senior 8 |
| career changers | 6: graphic designer, lab technician, maths teacher, electrician, hotel manager, mechanical engineer |
| background | german 11, german_heritage 4, international_in_germany 10, international_abroad 5: **half international** |
| German | native 15, C1 2, B2 5, B1 3, A2 3, none 2 (training CVs: B1 to native only) |
| CV language | German 18, English 12 |
| length | 1 page 11, 2 pages 14, 3 pages 5 |
| format | 14 kinds: tabular Lebenslauf, modern resume, consultant project profile, two-column PDF copied to text, Europass, US resume, skill matrix, plain Word text, compact, skills-first, student CV, academic CV, bootcamp resume, timeline |
| messy | 11 CVs: PDF-to-text artifacts (broken lines, page footers, odd bullets), typos, mixed date formats, years only, a long skill dump, mixed German / English, no headings |

### Rules for the model (`SYSTEM_PROMPT` in the script)

The same rules as before, written as rules and not as a template:

- `[NAME]` for the name. No age, birth date, gender, photo, nationality, marital status, religion,
  permit or visa, driving licence, hobbies. Contact data only as `[EMAIL]` and `[PHONE]` (new: real
  CVs have a contact line, so the placeholders are allowed).
- Gender-neutral German titles (`/in`), no "erfahrener …", no article before a title.
- **Invented employers and clients only.** Real universities, technologies and certificates are fine.
- German and English exactly at the persona's level (CEFR or the usual words).
- Today is December 2026.

### Checks (in code, `check_cv`)

The word lists of step 6 (personal data, gender forms, real companies) plus: `[NAME]` present, no
other placeholder, no link, e-mail or phone number, ~60 more real companies (Indian, Brazilian,
Ukrainian, Nigerian, ... employers and big German ones), the German and English level as in the
persona, the years of experience said in the text. A CV with a problem goes back to the model with
the list (up to 3 answers), as in step 6.

### Result

30 of 30 CVs pass all checks: 21 on the first answer, 8 on the second, 1 on the third. Words: min 197,
median 464, max 957 (step 6: median about 170, max 397). The CVs often came out shorter than the
page count asked for (17 of 30 under the word range, a warning only). Cost **$0.95** for all answers
($0.027 per saved CV; Sonnet thinks before it writes, about 2,500 output tokens per CV). The two
3-page CVs of the last round took about 10 minutes each: the first request ran into the 10-minute
timeout and was sent again.

Reading the employer lines by hand found 2 real companies the word list did not know (Mainova,
Bayernwerk). Both names were added to the list and the 2 CVs written again. ood_28 was written again
too: before the check change below, the model had replaced "Cisco-Switches" with the odd
"CCNA-relevante Hersteller-Hardware".

Two check changes after the test round of 4 CVs (2026-12-16): "MS SQL" was read as "Ms" (titles are
now case-sensitive), "student" in an English CV was read as a German male noun, and "Cisco switches" was read
as an employer: names that CVs use for products (Cisco, Oracle, Intel, Nvidia, Meta) are not in
the company list, and the employer lines of all 30 CVs were read by hand instead.

## 3. Pairs

```bash
.venv/bin/python scripts/ood_make_pairs.py     # no API calls
```

Each CV gets 5 of the new jobs with the rules of step 7 (`make_pairs.py` is imported, not copied):
the job field from its title / skills, same / close / far field, the skill match, good / medium /
bad, the least-used job first. Differences:

- **No card, so the CV's skills are found in its text**: every skill name of the 61 new ads (and its
  aliases in `config/skill_aliases.txt`) that the CV names. Short names (Go, R, C, Swift, ...) must
  match in the right case and not be part of another word ("Go-Live", "C#", "C1"). Field, level,
  years and German level come from the persona.
- At most 4 uses per job (150 pairs on 61 jobs).
- All pairs are test pairs. German "none" counts as lower than any level for the German gap.

The script also writes the exam file `data/ood/test/prompts.jsonl`: exactly the prompt of step 9
(`config/system_prompt.txt` and `Today: December 2026\n\nCV:\n...\n\nJob:\n<title>\n<text>`), and
counts its tokens.

### Result

150 pairs, all checks of step 7 pass, all 61 new ads used (at most 4 times each).

| expected_fit (rule guess) | good | medium | bad |
|---|---|---|---|
| plan | 60 | 60 | 30 |
| made | 54 | 63 | 33 |

25 CVs got 2 good, 2 medium, 1 bad. 5 CVs have fewer good jobs, because the 61 new ads have few
that fit them: a senior .NET developer (0 good, 4 medium), an iOS developer (1 good, 0 medium,
4 bad: only 5 mobile ads, mostly Android or Flutter), and three with 1 good, 3 medium.

**Prompt length** (system + user with the chat template, Qwen3.5-4B tokenizer; what vLLM gets):

| | pairs | min | median | 95% | max | over 3,114 | over 3,584 | over 4,096 |
|---|---|---|---|---|---|---|---|---|
| step 11 test | 600 | 625 | 1,409 | 2,088 | 2,601 | 0 | 0 | 0 |
| **new style** | 150 | 887 | **1,802** | 3,003 | **3,918** | 6 | 1 | 0 |

3,114 is the longest training line (step 9, with the answer). The new prompts are about 30% longer
in the middle, and 6 are longer than anything the model was trained on. One prompt (3,918) does not
fit next to 512 answer tokens in step 11's `max_model_len` of 4,096, so the exam runs with 5,120
(the script picks it from the longest prompt).

## 4. Teacher

```bash
.venv/bin/python scripts/ood_teacher.py --estimate     # free: tokens counted by the API, cost estimate
.venv/bin/python scripts/ood_teacher.py --sample 10    # paid
.venv/bin/python scripts/ood_teacher.py                # paid: all 150
.venv/bin/python scripts/ood_teacher.py --make-test    # data/ood/test/test.jsonl (step 9 format)
```

`scripts/teacher_labels.py` runs unchanged (claude-opus-5-5, effort medium, the same prompt, checks,
retry and refusal fallback); only the paths point to `data/ood/`. The teacher sees only the job title
and text and the CV text. The personas replace the cards in its fairness check.

`--estimate` counts the input tokens of every request with the token-counting endpoint (free) and
takes the output tokens from step 8: **$3.30 to $6.00** was the estimate. After the OK (2026-12-16),
a test of 10 pairs first ($0.37, all checks pass, no retries), then the other 140 ($3.17, 1 minute).

### Result

150 of 150 labeled. No refusal, no retry, no answer kept with a warning. **Cost $3.54**
($0.024 per pair; step 8: $0.016, the CVs here are about 2.7 times longer).

| teacher fit | good | medium | bad |
|---|---|---|---|
| new style (150) | 39 (26%) | 67 (45%) | 44 (29%) |
| step 8 (6,000) | 28% | 45% | 27% |

The teacher agrees with the rule guess of step 7 for 104 of 150 pairs (**69%**, step 8: also 69%).
No pair is far apart (guess good and score under 40, or guess bad and score 70 or more). The new CVs
are written freely, so a CV often names fewer of a job's exact skill words than a card-based CV, and
20 of the 54 "good" guesses became medium.

Fairness (same check as step 8, persona fields only): German minus international, at the same
skill-match mix, **+1.4 points** over all pairs (step 8: +2.3) and **−1.6** for the 50 jobs that do
not require German. With 15 CVs per group these differences are noise.

## 5. Exam

```bash
.venv/bin/modal run scripts/eval_modal.py --mode ood    # trained + base on Modal, then the report
.venv/bin/python scripts/ood_eval_report.py              # only rebuild the report (no Modal, no cost)
```

`eval_modal.py` got a third mode, `ood`, that calls **the same `generate()` function as step 11**:
same image (vLLM 0.35.0), the merged model in `cv-job-models:/qwen35-4b-cv-merged/`, the base model
`unsloth/Qwen3.5-4B`, the same prompt check, greedy decoding, 512 new tokens, A100 40GB. Two
parameters were added with the old values as defaults (the data file, and `max_model_len`), so step
11 runs exactly as before. No merge (the model is already merged) and no embeddings. The new files
go to the Volume under `/ood/`, so the step-11 data is not overwritten.

The report puts every measure next to the step-11 results and splits the new pairs by messy / clean,
CV language, length, prompt length, field, level, career change, German level, background and job
field.

### Result

Full report: `data/ood/eval/eval_report.md` (numbers in `data/ood/eval/metrics.json`). The 150 new
pairs next to the 600 pairs of step 11:

| | trained, step 11 | **trained, new** | base, step 11 | **base, new** |
|---|---|---|---|---|
| valid JSON | 100% | **100%** | 63.8% | 65.3% |
| score: mean error | 3.0 | **3.5** | 12.8 | 13.5 |
| score: median error | 2 | **3** | 11 | 12.5 |
| score: mean (system − teacher) | 0.0 | **−0.3** | −8.9 | −9.3 |
| score within 5 points | 84.8% | **76.7%** | 16.0% | 18.0% |
| score within 10 points | 98.8% | **98.0%** | 29.8% | 29.3% |
| fit same as teacher | 92.3% | **88.0%** | 42.7% | 45.3% |
| matching_skills F1 | 90 | **81** | 57 | 38 |
| missing_skills F1 | 89 | **81** | 30 | 28 |
| german.ok / english.ok same | 99.8% / 99.7% | **99.3% / 98.7%** | 61.3% / 60.7% | 56.0% / 59.3% |
| time per answer alone | 1.4 s | **1.5 s** | 2.1 s | 2.4 s |

**The trained model holds up on CVs and jobs it has never seen.** The score error goes from 3.0 to
3.5 points, 98% of the scores are still within 10 points of the teacher (step 11: 98.8%), there is
no bias (−0.3), and the correlation with the teacher's score is 0.97 (step 11: 0.98). Base Qwen
stays where it was (error 13.5, fit 45%), so the gap between trained and base is the same as in
step 11.

- **Fit:** 88% the same as the teacher (step 11: 92%). Of the 18 misses, 14 have a teacher score
  within 5 points of a border (40 or 70), and no pair is off by two classes (good ↔ bad). The
  three largest errors (12–17 points) are pairs the model scored as good (74–78) where the teacher
  said medium (61–63): two experienced DevOps CVs and a junior data analyst against a data-scientist
  job. All other errors are 10 points or less.
- **Skill lists** lose the most: F1 90 → 81. The new CVs show skills in running text ("built
  Airflow DAGs …") and not only in a skill list, so "does the CV show this skill" is a harder call:
  54 skills are in the other list than the teacher's, and about 50 differences are only the name
  ("Zend" against "Zend Framework"). The teacher also lists more matching skills here (5.5 per pair,
  step 11: 3.9).
- **Messy CVs** are not harder: error 3.1 (messy) against 3.8 (clean). German and English CVs,
  1–3 pages, juniors and seniors, career changers: all between 2.8 and 4.0.
- **Long prompts:** the 6 prompts longer than any training line (up to 3,918 tokens) have error
  2.0 and fit 100%. vLLM ran with `max_model_len` 5,120; no answer was cut (max 235 tokens).
- **German levels the training CVs never had** (A2, none): error 4.3 and 3.1, `german.ok` the same
  as the teacher for 99.3% of all pairs.
- **Fairness:** German minus international at the same skill match: teacher +1.4, trained +1.8,
  base +3.2. On the 50 jobs that do not require German: teacher −1.6, trained +0.5, base +6.5.
  The trained model follows the teacher; with 15 CVs per group this is within noise.

Limits: 150 pairs from 30 CVs is a small test (one CV moves a group by several points), the
teacher is the same model as in training (an exam against Opus, not against a recruiter), and the
CVs were written by one model (Sonnet), so "new style" means new to the trained model, not every
style real people use.

## Cost

| Part | Model | Cost |
|---|---|---|
| Jobs: extraction | claude-haiku-5-5 | $0.04 |
| CVs: 30 + 3 rewritten | claude-sonnet-5-5 | $0.95 |
| Teacher: 10 test + 140 | claude-opus-5-5 | $3.54 |
| Exam: trained + base, A100 40GB | Modal | $0.43 |
| **all** | | **$4.96** |

## Files

| File | What |
|---|---|
| `data/ood/raw/`, `clean/`, `extracted/jobs_final.jsonl` | the 61 new job ads (steps 1–4) |
| `data/ood/cvs/personas.jsonl` | the 30 personas (fairness fields: Mac only) |
| `data/ood/cvs/cvs.jsonl`, `cvs_report.md` | the 30 CVs and their checks |
| `data/ood/pairs/pairs.jsonl`, `pairs_report.md` | 150 pairs, rule guess, prompt lengths |
| `data/ood/labels/` | the teacher's labels and report |
| `data/ood/test/test.jsonl`, `test_ids.txt`, `prompt_tokens.json` | the exam in the format of step 9 |
| `data/ood/eval/` | answers of both models, `eval_report.md`, `metrics.json`, `run_info.json` |
| `data/ood/review_before_teacher.md` | the 2 CVs and 5 jobs shown before the teacher step |

