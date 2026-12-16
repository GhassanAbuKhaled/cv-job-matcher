# Step 9: Make the training data

Script: `scripts/make_train_data.py` (no API calls, runs in about 30 seconds)
Input: `data/pairs/pairs.jsonl` (split), `data/labels/labels.jsonl` (teacher answers),
`data/cvs/cvs.jsonl` (CV texts), `data/extracted/jobs_final.jsonl` (job ads),
`data/cvs/cv_profiles.jsonl` (only to check that no card name is in a CV). All read only.

The teacher's labels from step 8 become chat examples for fine-tuning a small model (Qwen3.5-4B
with Unsloth on Kaggle). Each example is one CV, one job ad and the teacher's answer.

| Output | Content |
|---|---|
| `data/train/train.jsonl` | 5,400 lines, one per train pair |
| `data/train/test.jsonl` | 600 lines, one per test pair |
| `config/system_prompt.txt` | the system message, exactly as in every line; the app needs the same text |
| `data/train/train_ids.txt`, `test_ids.txt` | the `pair_id` of each line, in the same order (to join model answers back to the pairs later; not in the zip) |
| `data/train/train_report.md` | counts, checks, token lengths (also printed at the end of a run) |
| `data/train/kaggle_training_data.zip` | `train.jsonl`, `test.jsonl`, `system_prompt.txt`, ready to upload as a Kaggle dataset |

## How to run

```bash
.venv/bin/pip install -r requirements.txt     # transformers + jinja2, for the token count
.venv/bin/python scripts/make_train_data.py
```

The first run downloads the Qwen3.5-4B tokenizer from Hugging Face (only the tokenizer files, not
the model). A second run gives the same files and the same zip, byte for byte (checked).

## A line

Each line is `{"messages": [system, user, assistant]}`, the format Unsloth / TRL read as a chat:

```json
{"messages": [
  {"role": "system", "content": "You compare a CV with a job ad. Answer only with JSON in this format: ..."},
  {"role": "user", "content": "Today: December 2026\n\nCV:\n# [NAME]\nJunior App Developer, Leipzig\n...\n\nJob:\nJava / Angular GUI Developer (m/w/d) für Mainframe Produkte\nWir entwickeln ..."},
  {"role": "assistant", "content": "{\"score\":44,\"fit\":\"medium\",\"matching_skills\":[\"Java\",\"REST\",...],...}"}
]}
```

### system

The same text in every line, and in `config/system_prompt.txt`:

```
You compare a CV with a job ad. Answer only with JSON in this format:
{"score": <0-100>,
 "fit": "good" (score 70-100) | "medium" (40-69) | "bad" (0-39),
 "matching_skills": [<the job's skills that the CV shows>],
 "missing_skills": [<the job's skills that the CV does not show>],
 "experience": "<one sentence: the CV's relevant experience against the job>",
 "german": {"needed": "<level> required" | "<level> plus" | "required" | "plus" | "not mentioned", "cv_has": "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "native" | "not stated", "ok": true | false},
 "english": {<the same keys as german>},
 "tip": "<one or two sentences to the candidate>"}
```

It is short on purpose. The long rules of the teacher (step 8: points for skills, experience and
languages, fairness) are not in it: the small model learns them from the 5,400 answers. The file
has no newline at the end. Use it exactly as it is, also in the app. An editor that adds a newline
on save changes the text.

### user

```
Today: December 2026

CV:
<cv_text>

Job:
<title>
<full_description>
```

- `cv_text` is the CV from step 6, with `[NAME]` instead of a name. `title` and
  `full_description` are the job ad. These are the same texts the teacher saw, only with "CV:" /
  "Job:" instead of the `<cv>` / `<job>` tags. Each text is stripped of spaces at the start and end,
  nothing else is changed.
- **Today** is December 2026 in every line, because that is the date the teacher was given: "heute"
  / "present" in a CV means 12/2026. The app should give the real month in the same form
  ("Today: March 2027").

### assistant

The teacher's answer from `labels.jsonl` as compact JSON (no spaces), with the keys always in
this order: `score`, `fit`, `matching_skills`, `missing_skills`, `experience`, `german`
(`needed`, `cv_has`, `ok`), `english` (the same), `tip`. Umlauts are written as letters, not
`ü`. The field meanings are in step 8.

### Left out

Only the texts above go into a line. Not in the files: the card fields (name, origin,
background, gender, ...), `expected_fit`, `teacher_model`, the pair and CV ids, and the job facts
from step 3 (employer, city, skills lists, ...). The ids are in the separate `*_ids.txt` files.

## Train / test

The split of `pairs.jsonl` (step 7): **5,400 train lines (1,080 CVs), 600 test lines (120
CVs)**. All 5 pairs of a CV are in the same file, so no test CV is seen in training. Job ads are
shared between the files, as in step 7.

| file | lines | CVs | good | medium | bad |
|---|---|---|---|---|---|
| train.jsonl | 5,400 | 1,080 | 1,503 | 2,433 | 1,464 |
| test.jsonl | 600 | 120 | 150 | 285 | 165 |

(good / medium / bad = the teacher's fit.) The lines are in the order of `pairs.jsonl`, so the 5
pairs of a CV are next to each other. The trainer shuffles the lines in every epoch
(the default of Unsloth / TRL), so the script does not.

## Checks

The script reads its own files back and stops with an error if a check fails:

- `labels.jsonl` is in the order of `pairs.jsonl` (same pair, split, CV and job in every line);
- 5,400 train and 600 test lines;
- every line has only `messages`: exactly system, user, assistant, each with only `role` and
  `content`;
- the system message is the same in every line and the same as `config/system_prompt.txt`;
- every user message has the format above, the CV has `[NAME]`, and the card's name is not in it;
- every assistant answer is valid JSON with exactly the keys above, in order; `score` 0–100,
  `fit` matching the score, skill lists of text, `experience` and `tip` not empty, `ok`
  true / false; and it is compact (writing it again gives the same text);
- **no CV is in both files**, checked on the CV texts in the files and on the `cv_id`s.

Also checked once by hand with a separate script: no key named `expected_fit`, `teacher_model`,
`pair_id`, `cv_id`, `origin`, `background` or `gender` anywhere in the files, and the zip holds
the same bytes as the files.

## Length (Qwen3.5-4B tokenizer)

Tokens per line with the tokenizer of `Qwen/Qwen3.5-4B` from Hugging Face and its chat template,
so the count is what the model sees in training. This includes `<|im_start|>` / `<|im_end|>`
markers and an empty thinking block (`<think>\n\n</think>\n\n`) that the template puts before the
answer.

| | lines | median | 95% | max | over 2,048 | over 4,096 |
|---|---|---|---|---|---|---|
| train | 5,400 | 1,602 | 2,256 | 3,114 | 685 | 0 |
| test | 600 | 1,589 | 2,260 | 2,820 | 76 | 0 |
| all | 6,000 | 1,600 | 2,258 | 3,114 | 761 (12.7%) | 0 |

| part | median | 95% | max |
|---|---|---|---|
| system | 225 | 225 | 225 |
| user (CV + job) | 1,176 | 1,823 | 2,644 |
| assistant | 179 | 223 | 328 |

- **Nothing is cut.** Every line fits into 4,096 tokens. 761 lines are longer than 2,048.
- **The job ads make the long lines.** A job ad (title + text) has a median of 782 tokens (max
  2,023), a CV 376 (max 981). The lines over 2,048 have job texts with a median of 5,800
  characters, against 3,500 over all lines.
- **For the next step:** with a limit of 2,048 the trainer would cut 761 lines at the end, which is
  the teacher's answer. A limit of 4,096 (or 3,200) keeps every line whole. The longest answer is
  328 tokens, so 512 new tokens are enough in the app.

## In the app

The app must build the prompt exactly as in training:

- the system message from `config/system_prompt.txt`, unchanged;
- the user message in the format above, with the real month after "Today:";
- **thinking off** (`enable_thinking=False` in the chat template). Qwen3.5-4B thinks by default:
  the prompt then ends with an open `<think>`. The training lines have the empty thinking block,
  which is what `enable_thinking=False` gives.

## Results (run of 2026-12-15)

All checks pass. 5,400 + 600 lines, 1,080 + 120 CVs, no CV in both files, one system message.
Files: `train.jsonl` 37.2 MB, `test.jsonl` 4.1 MB, `system_prompt.txt` 648 bytes; the zip is 10.1
MB.

## Known limits

- **One date only.** Every line says December 2026. The model has not seen another "Today", so it
  may not count the years of a current job as well when the app gives another month.
- **The model learns the teacher's answers, mistakes included.** The labels are one reading by
  one teacher (step 8: the score of the same pair moves by about 3.5 points between runs).
- **Jobs are shared between train and test.** The 600 test lines test new CVs, not new job ads
  (step 7).
- **The fit ranges are in the system message, the scoring rules are not.** The small model has
  to learn from the examples how many points skills, experience and languages are worth.
