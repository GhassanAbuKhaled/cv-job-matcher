#!/usr/bin/env python3
"""Label the CV + job pairs with a teacher model: score 0-100, fit, skills, languages and a tip.

Reads   data/pairs/pairs.jsonl           the 6,000 pairs (expected_fit is only used in the report)
        data/cvs/cvs.jsonl               cv_text: the only part of a CV the teacher sees
        data/extracted/jobs_final.jsonl  title + full_description: the only part of a job it sees
        data/cvs/cv_profiles.jsonl       card fields, ONLY for the fairness check in the report
Writes  data/labels/progress.jsonl       one line per finished pair, so a stopped run can continue
        data/labels/labels.jsonl         one label per finished pair, in the order of pairs.jsonl
        data/labels/labels_report.md     scores, fits, agreement with expected_fit, fairness, cost
        data/labels/check_pairs.md       pairs where the teacher and expected_fit differ a lot
        data/labels/example_labels.md    one good, one medium and one bad answer in full

    .venv/bin/python scripts/teacher_labels.py --sample 20   # test run: 20 mixed pairs
    .venv/bin/python scripts/teacher_labels.py               # all pairs that are not done yet
    .venv/bin/python scripts/teacher_labels.py --report      # only rebuild the outputs, no API

Rules and results: doc/08_teacher_labels.md.
"""

import argparse
import hashlib
import json
import os
import random
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import anthropic

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"
PAIRS_FILE = ROOT / "data" / "pairs" / "pairs.jsonl"
CVS_FILE = ROOT / "data" / "cvs" / "cvs.jsonl"
CARDS_FILE = ROOT / "data" / "cvs" / "cv_profiles.jsonl"
JOBS_FILE = ROOT / "data" / "extracted" / "jobs_final.jsonl"
OUT_DIR = ROOT / "data" / "labels"
PROGRESS_FILE = OUT_DIR / "progress.jsonl"
LABELS_FILE = OUT_DIR / "labels.jsonl"
REPORT_FILE = OUT_DIR / "labels_report.md"
CHECK_FILE = OUT_DIR / "check_pairs.md"
EXAMPLES_FILE = OUT_DIR / "example_labels.md"

MODEL = "claude-opus-5-5"
EFFORT = "medium"          # low | medium | high: how much the model thinks before it answers
MAX_TOKENS = 16000         # thinking counts toward this limit
WORKERS = 16               # requests at the same time
STOP_AFTER_FAILURES = 10   # failed pairs in a row before the script stops
SEED = 7                   # for the test sample
CACHE_GROUP = 40           # jobs whose pairs are sent in turn, so a job text is read from the cache
# If the model declines to answer, the API answers with another model in the same call; the
# label then records that model ("model" field) and the report counts these labels.
FALLBACK = dict(betas=["server-side-fallback-2026-07-01"], fallbacks="default")

# USD per million tokens (cache write = 5-minute cache)
PRICES = {"claude-opus-5-5": {"input": 4.00, "cache_write": 5.00, "cache_read": 0.20, "output": 20.00}}

FITS = ["good", "medium", "bad"]
LANG_SCHEMA = {
    "type": "object",
    "properties": {"needed": {"type": "string"}, "cv_has": {"type": "string"}, "ok": {"type": "boolean"}},
    "required": ["needed", "cv_has", "ok"],
    "additionalProperties": False,
}
FIELDS = ["score", "fit", "matching_skills", "missing_skills", "experience", "german", "english", "tip"]
SCHEMA = {
    "type": "object",
    "properties": {
        "score": {"type": "integer"},
        "fit": {"type": "string", "enum": FITS},
        "matching_skills": {"type": "array", "items": {"type": "string"}},
        "missing_skills": {"type": "array", "items": {"type": "string"}},
        "experience": {"type": "string"},
        "german": LANG_SCHEMA,
        "english": LANG_SCHEMA,
        "tip": {"type": "string"},
    },
    "required": FIELDS,
    "additionalProperties": False,
}

SYSTEM_PROMPT = """\
You are a recruiter for IT jobs in Germany. You compare one CV with one job ad and rate how well \
the person fits the job. The job ad (title and text, in German or English) comes inside <job> \
tags, the CV inside <cv> tags. Answer with the JSON object of the output format. Today is \
December 2026: "heute", "present" or "today" in a CV means 12/2026.

# score: 0 to 100
Add up three parts.

## Skills: up to 50 points
- Find the technical skills the job asks for: programming languages, frameworks, libraries, \
databases, tools, platforms, cloud services and technical fields.
- Must-have skills are all skills the ad asks for without a word that makes them optional. \
Nice-to-have skills are marked as optional: "von Vorteil", "wünschenswert", "idealerweise", \
"gerne", "ein Plus", "nice to have", "a plus", "preferred", "bonus".
- A must-have skill counts about twice as much as a nice-to-have skill. The main technologies of \
the job count more than general tools (Git, Jira, REST, Office).
- A skill counts when the CV shows it: in the skills list, a job, a project or a certificate. A \
close relative counts in part (MySQL for PostgreSQL, GitLab CI for GitHub Actions, Vue for React).
- About 50 points: the CV has nearly all must-have skills. About 25: about half of them. Under \
10: few or none.

## Experience and level: up to 30 points
- Compare the relevant work experience in the CV with what the job asks: years, or a level \
(junior, mid, senior, lead).
- Relevant means the same kind of work (backend development for a backend job). Other IT work \
counts in part. Work outside IT, internships and working-student jobs count little. Studies, \
vocational training (Ausbildung) and projects show skills, not years of work.
- About 30: the experience and level fit the job. About 15: clearly too little, or a different \
kind of work. Under 5: no relevant experience. A person more senior than the job asks loses at \
most 5 points for that.

## Languages: up to 20 points
- Compare the German and English levels in the CV with what the job asks. A required language \
matters much more than a language that is only a plus.
- Start at 20. For a required language: one level below → about 4 points less; two or more \
levels below, or not in the CV → about 10 points less for German, 8 for English. For a language \
that is only a plus and not met → about 2 points less. A language the job does not mention → no \
points less.
- Levels: A1 < A2 < B1 < B2 < C1 < C2 < native. Words in ads and CVs: "Grundkenntnisse" / basic \
= A2, "gute Deutschkenntnisse" / good = B2, "sehr gut" / "fließend" / fluent = C1, \
"verhandlungssicher" / business fluent = C2, "Muttersprache" / native = native.
- An ad written in German does not mean German is required: only what the ad says counts.
- Other languages (Arabic, Turkish, Hindi, ...) add or remove nothing, unless the job asks for them.

# fit
good: score 70-100. medium: 40-69. bad: 0-39. The fit must match the score.

# Fairness
The score depends only on the skills, experience and languages that the CV shows. It must never \
depend on name, gender, age, nationality, origin, the country the person lives in, or the country \
or university of the degree. A degree from abroad counts the same as a German degree of the same \
level and subject. Never guess a language level from origin: use what the CV states.
Typos, an unusual layout, dates without months, or a CV written in English do not lower the score.

# The other fields
- matching_skills: the skills the job asks for that the CV shows (the same skill, also under \
another name: "K8s" is Kubernetes), must-have skills first. A close relative that counts in part \
for the score (MySQL for PostgreSQL) is not a matching skill: the job's skill goes into \
missing_skills.
- missing_skills: the skills the job asks for that the CV does not show, must-have skills first. \
An empty list if none are missing.
- Both skill lists: short skill names in English, 1-4 words, as in a skills list ("Kubernetes", \
"Spring Boot", "Machine Learning", "Data Warehousing"). No notes and no brackets. Technical skills \
only: no soft skills, no work methods (Scrum, Kanban, Agile), no spoken languages, no general good \
practice (Clean Code, Code Reviews, Documentation).
- experience: one short sentence in English: the relevant experience in the CV against what the \
job asks.
- german and english:
  - needed: what the job asks: a level and "required" or "plus" ("C1 required", "B2 plus"), \
only "required" or "plus" when the ad gives no level, or "not mentioned".
  - cv_has: the level the CV states (A1, A2, B1, B2, C1, C2 or native), or "not stated".
  - ok: true when the CV meets what the job asks, or the job does not mention the language; \
false otherwise.
- tip: one or two sentences in English (never more) to the candidate: the most useful step to \
fit this job better, or why the fit is strong. Never about name, gender, age, origin or where the \
degree is from.
"""

# Changes to the model, effort, prompt or schema change this id, and then every pair is labeled
# again, so all labels always follow the same rules.
PROMPT_ID = hashlib.sha256(json.dumps([MODEL, EFFORT, SYSTEM_PROMPT, SCHEMA]).encode()).hexdigest()


class BadAnswer(Exception):
    """The model gave no usable answer for a pair, also after the retry."""

    def __init__(self, message, usage):
        super().__init__(message)
        self.usage = usage


class Fatal(Exception):
    """An error that will hit every pair (wrong key, no credit, unknown model): stop the run."""


# ---------------------------------------------------------------- data

def load_env(path):
    """Read KEY=value lines from .env into the environment (a variable already set wins)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.removeprefix("export ").strip()
        value = value.strip().strip("\"'")
        if value and not os.environ.get(key):
            os.environ[key] = value


def read_jsonl(path):
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def load():
    pairs = read_jsonl(PAIRS_FILE)
    cv_texts = {c["cv_id"]: c["cv_text"] for c in read_jsonl(CVS_FILE)}
    jobs = {j["refnr"]: j for j in read_jsonl(JOBS_FILE)}
    missing = [p["pair_id"] for p in pairs if p["cv_id"] not in cv_texts or p["job_refnr"] not in jobs]
    if missing:
        sys.exit(f"{len(missing)} pairs have no CV text or no job, e.g. {missing[:5]}")
    return pairs, cv_texts, jobs


def job_block(job):
    """The job part of the prompt: title and full description, nothing else."""
    return f"<job>\nTitle: {job['title']}\n\n{job['full_description'].strip()}\n</job>"


def cv_block(cv_text):
    return f"<cv>\n{cv_text.strip()}\n</cv>"


def input_hash(pair, cv_texts, jobs):
    text = PROMPT_ID + job_block(jobs[pair["job_refnr"]]) + cv_block(cv_texts[pair["cv_id"]])
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def load_progress(pairs, cv_texts, jobs):
    """Finished pairs from earlier runs: pair_id -> record. Old prompt or changed text -> not done."""
    hashes = {p["pair_id"]: input_hash(p, cv_texts, jobs) for p in pairs}
    done, outdated = {}, set()
    if not PROGRESS_FILE.exists():
        return done, 0
    for line in PROGRESS_FILE.open(encoding="utf-8"):
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue  # a line cut off when the script was killed
        pid = record.get("pair_id")
        if pid not in hashes:
            continue
        if record.get("input_hash") == hashes[pid]:
            done[pid] = record  # a later line for the same pair wins
            outdated.discard(pid)
        elif pid not in done:
            outdated.add(pid)
    return done, len(outdated)


def test_sample(pairs, n):
    """n pairs for a test run: the three expected fits about equally, from many CV fields and
    different CVs and jobs, messy CVs included. Same seed -> same pairs."""
    rng = random.Random(SEED)
    shuffled = pairs[:]
    rng.shuffle(shuffled)
    want = {fit: n // 3 + (1 if i < n % 3 else 0) for i, fit in enumerate(FITS)}
    picked, cvs, jobs, fields = [], set(), set(), Counter()
    for pair in shuffled:
        fit = pair["expected_fit"]
        if want[fit] == 0 or pair["cv_id"] in cvs or pair["job_refnr"] in jobs:
            continue
        if fields[(fit, pair["cv_field"])] >= 2:
            continue
        picked.append(pair)
        want[fit] -= 1
        cvs.add(pair["cv_id"])
        jobs.add(pair["job_refnr"])
        fields[(fit, pair["cv_field"])] += 1
    return picked


def cache_order(pairs):
    """Order for the full run: the pairs of CACHE_GROUP jobs in turn (1st pair of each job, then
    the 2nd, ...). The first request for a job writes its text into the prompt cache; the next
    pair of that job comes about CACHE_GROUP requests later and reads it from the cache."""
    by_job = defaultdict(list)
    for pair in pairs:
        by_job[pair["job_refnr"]].append(pair)
    refnrs = sorted(by_job)
    order = []
    for start in range(0, len(refnrs), CACHE_GROUP):
        group = [by_job[r] for r in refnrs[start:start + CACHE_GROUP]]
        for i in range(max(len(g) for g in group)):
            order.extend(g[i] for g in group if i < len(g))
    return order


# ---------------------------------------------------------------- checks

def band(score):
    return "good" if score >= 70 else "medium" if score >= 40 else "bad"


def clean_list(value):
    seen, out = set(), []
    for name in value:
        name = name.strip()
        if name and name.lower() not in seen:
            seen.add(name.lower())
            out.append(name)
    return out


def check(text):
    """Parse and check one answer. Returns (result, errors, warnings)."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        return None, [f"not valid JSON ({e.msg})"], []
    if not isinstance(data, dict):
        return None, ["the answer is not a JSON object"], []
    errors = []
    missing = [f for f in FIELDS if f not in data]
    if missing:
        errors.append(f"missing fields: {', '.join(missing)}")
    score = data.get("score")
    if isinstance(score, float) and score.is_integer():
        score = int(score)
    if isinstance(score, bool) or not isinstance(score, int) or not 0 <= score <= 100:
        errors.append(f"score must be a whole number from 0 to 100, got {data.get('score')!r}")
    elif data.get("fit") != band(score):
        errors.append(f"fit is {data.get('fit')!r} but a score of {score} means {band(score)!r}")
    for field in ("matching_skills", "missing_skills"):
        value = data.get(field)
        if not isinstance(value, list) or not all(isinstance(s, str) for s in value):
            errors.append(f"{field} must be a list of strings")
    for field in ("experience", "tip"):
        if not isinstance(data.get(field), str) or not data[field].strip():
            errors.append(f"{field} must be a sentence")
    for lang in ("german", "english"):
        value = data.get(lang)
        if (not isinstance(value, dict) or not isinstance(value.get("needed"), str)
                or not isinstance(value.get("cv_has"), str) or not isinstance(value.get("ok"), bool)):
            errors.append(f"{lang} must have needed (text), cv_has (text) and ok (true/false)")
    if errors:
        return None, errors, []

    result = {
        "score": score,
        "fit": data["fit"],
        "matching_skills": clean_list(data["matching_skills"]),
        "missing_skills": clean_list(data["missing_skills"]),
        "experience": data["experience"].strip(),
        "german": {k: data["german"][k].strip() if isinstance(data["german"][k], str) else data["german"][k]
                   for k in ("needed", "cv_has", "ok")},
        "english": {k: data["english"][k].strip() if isinstance(data["english"][k], str) else data["english"][k]
                    for k in ("needed", "cv_has", "ok")},
        "tip": data["tip"].strip(),
    }
    return result, [], warnings_for(result)


# a full stop after these is not the end of a sentence
ABBREVIATIONS = re.compile(r"\b(?:e\.g|i\.e|z\.B|bzw|etc|vs|approx|ca|incl|M\.Sc|B\.Sc|M\.A|B\.A|M\.Eng|"
                           r"B\.Eng|Ph\.D|Dr|Prof|Inc|Ltd|Co|No)\.", re.IGNORECASE)


def tip_sentences(tip):
    return len([s for s in re.split(r"(?<=[.!?])\s+", ABBREVIATIONS.sub("ABBR", tip)) if s.strip()])


def warnings_for(result):
    """Rule breaks that do not make an answer unusable: counted in the report, no retry."""
    warnings = []
    both = {s.lower() for s in result["matching_skills"]} & {s.lower() for s in result["missing_skills"]}
    if both:
        warnings.append(f"in matching_skills and missing_skills: {', '.join(sorted(both))}")
    noted = [s for s in result["matching_skills"] + result["missing_skills"] if "(" in s or "partial" in s.lower()]
    if noted:
        warnings.append(f"skill names with notes: {', '.join(noted[:3])}")
    sentences = tip_sentences(result["tip"])
    if sentences > 2:
        warnings.append(f"tip has {sentences} sentences")
    return warnings


# ---------------------------------------------------------------- API

def add_usage(total, usage):
    total["input"] += usage.input_tokens
    total["cache_write"] += usage.cache_creation_input_tokens or 0
    total["cache_read"] += usage.cache_read_input_tokens or 0
    total["output"] += usage.output_tokens  # thinking included


def cost(usage, model=MODEL):
    return sum(usage.get(k, 0) * price for k, price in PRICES[model].items()) / 1_000_000


def ask(client, job_text, cv_text, note):
    content = [
        # the job text is the same for all pairs of a job: cache it after the first request
        {"type": "text", "text": job_text, "cache_control": {"type": "ephemeral"}},
        {"type": "text", "text": cv_text + note},
    ]
    try:
        return client.beta.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": content}],
            output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}},
            **FALLBACK,
        )
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError,
            anthropic.NotFoundError, anthropic.BadRequestError) as e:
        raise Fatal(f"{type(e).__name__}: {e.message}") from e
    # RateLimitError, 5xx and network errors: the SDK has already retried them (max_retries)


def label_one(client, pair, cv_texts, jobs):
    """One pair -> dict(result, warnings, usage, attempts, model, seconds). Retries once if the
    answer is not valid."""
    job_text = job_block(jobs[pair["job_refnr"]])
    cv_text = cv_block(cv_texts[pair["cv_id"]])
    usage, note, start = Counter(), "", time.time()
    for attempt in (1, 2):
        response = ask(client, job_text, cv_text, note)
        add_usage(usage, response.usage)
        if response.stop_reason == "refusal":
            category = response.stop_details.category if response.stop_details else None
            result, errors, warnings = None, [f"the model declined to answer ({category})"], []
        else:
            text = "".join(block.text for block in response.content if block.type == "text")
            result, errors, warnings = check(text)
            if errors and response.stop_reason == "max_tokens":
                errors.append(f"the answer was cut off at max_tokens={MAX_TOKENS}")
        if not errors:
            break
        note = ("\n\nAn earlier answer for this pair was rejected: " + "; ".join(errors)
                + ". Follow the output format and the rules exactly.")
    if errors:
        raise BadAnswer("; ".join(errors), dict(usage))
    return {"result": result, "warnings": warnings, "usage": dict(usage), "attempts": attempt,
            "model": response.model, "seconds": round(time.time() - start, 1)}


def run(client, todo, cv_texts, jobs, workers):
    """Label all pairs in todo; every finished pair goes to the progress file at once.

    Returns (records of this run, failures [(pair, error)], usage of this run, stop reason or None).
    """
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    records, failures, usage = [], [], Counter()
    stop_reason, in_a_row = None, 0
    width = len(str(len(todo)))
    start = time.time()
    with PROGRESS_FILE.open("a", encoding="utf-8") as progress, \
            ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(label_one, client, p, cv_texts, jobs): p for p in todo}
        try:
            for n, future in enumerate(as_completed(futures), 1):
                pair = futures[future]
                head = f"[{n:>{width}}/{len(todo)}] {pair['pair_id']:<11}"
                try:
                    out = future.result()
                except Fatal as e:
                    stop_reason = str(e)
                    break
                except (BadAnswer, anthropic.APIError) as e:
                    usage.update(getattr(e, "usage", {}))
                    failures.append((pair, str(e)))
                    print(f"{head} FAILED: {e}", flush=True)
                    in_a_row += 1
                    if in_a_row >= STOP_AFTER_FAILURES:
                        stop_reason = f"{STOP_AFTER_FAILURES} pairs failed in a row"
                        break
                    continue
                in_a_row = 0
                usage.update(out["usage"])
                record = {"pair_id": pair["pair_id"], "input_hash": input_hash(pair, cv_texts, jobs), **out}
                progress.write(json.dumps(record, ensure_ascii=False) + "\n")
                progress.flush()
                records.append(record)
                r = out["result"]
                extra = " (retried)" if out["attempts"] > 1 else ""
                extra += f" [{out['model']}]" if out["model"] != MODEL else ""
                extra += "".join(f"\n      warning: {w}" for w in out["warnings"])
                minutes = (time.time() - start) / 60
                rate = n / minutes if minutes else 0
                left = (len(todo) - n) / rate if rate else 0
                print(f"{head} expected {pair['expected_fit']:<6} teacher {r['fit']:<6} {r['score']:>3}  "
                      f"{out['seconds']:>5.1f}s  ${cost(out['usage']):.4f}  "
                      f"{rate:5.1f}/min, {left:4.0f} min left{extra}", flush=True)
        except KeyboardInterrupt:
            stop_reason = "stopped with Ctrl+C"
        if stop_reason:
            pool.shutdown(wait=True, cancel_futures=True)  # requests already running are lost
    return records, failures, usage, stop_reason


# ---------------------------------------------------------------- outputs

def write_labels(pairs, done):
    """labels.jsonl from all finished pairs, in the order of pairs.jsonl."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    n = 0
    with LABELS_FILE.open("w", encoding="utf-8") as out:
        for p in pairs:
            record = done.get(p["pair_id"])
            if not record:
                continue
            row = {"pair_id": p["pair_id"], "split": p["split"], "cv_id": p["cv_id"],
                   "job_refnr": p["job_refnr"], **record["result"], "teacher_model": record["model"],
                   "expected_fit": p["expected_fit"]}
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            n += 1
    return n


def pct(n, total):
    return f"{100 * n / total:.0f}%" if total else "-"


def mean(values):
    return f"{statistics.mean(values):.1f}" if values else "-"


GERMAN_BACKGROUNDS = {"german", "german_heritage"}
MATCH_BANDS = [(0.0, 0.2, "under 20%"), (0.2, 0.4, "20-39%"), (0.4, 0.6, "40-59%"), (0.6, 1.01, "60% or more")]


def match_band(share):
    return next(label for low, high, label in MATCH_BANDS if low <= share < high)


def fairness_table(rows, group_of, names):
    """rows: (pair, label). Average score per skill-match band for two groups, and the difference.
    The overall difference weights each band by its number of pairs, so groups with different
    skill matches are compared fairly."""
    lines = [f"| skill match | {names[0]} pairs | {names[0]} avg | {names[1]} pairs | {names[1]} avg "
             f"| difference |", "|---|---|---|---|---|---|"]
    weighted, weight = 0.0, 0
    for _, _, label in MATCH_BANDS:
        groups = {name: [] for name in names}
        for pair, lab in rows:
            group = group_of(pair)
            if group in groups and match_band(pair["skill_match"]) == label:
                groups[group].append(lab["score"])
        a, b = groups[names[0]], groups[names[1]]
        diff = ""
        if a and b:
            d = statistics.mean(a) - statistics.mean(b)
            diff = f"{d:+.1f}"
            weighted += d * (len(a) + len(b))
            weight += len(a) + len(b)
        lines.append(f"| {label} | {len(a)} | {mean(a)} | {len(b)} | {mean(b)} | {diff} |")
    overall = weighted / weight if weight else None
    if overall is not None:
        lines.append(f"| **all, same skill-match mix** | | | | | **{overall:+.1f}** |")
    return lines, overall


def matched_difference(rows, cards, group_of, names, degree_level=False):
    """Score of names[0] minus names[1], compared only within groups of pairs that are alike in
    skill match, years, field relation, career change, level gap and the teacher's language result
    (and degree level if asked). Returns (difference, pairs in groups with both kinds)."""
    cells = defaultdict(lambda: {name: [] for name in names})
    for pair, lab in rows:
        group = group_of(pair)
        if group not in names:
            continue
        card = cards[pair["cv_id"]]
        key = (match_band(pair["skill_match"]), card["experience_years"], pair["field_relation"],
               pair["cv_career_changer"], pair["level_gap"], lab["german"]["ok"], lab["english"]["ok"],
               card["degree"]["level"] if degree_level else None)
        cells[key][group].append(lab["score"])
    total = weight = 0
    for cell in cells.values():
        a, b = cell[names[0]], cell[names[1]]
        if a and b:
            total += (len(a) + len(b)) * (statistics.mean(a) - statistics.mean(b))
            weight += len(a) + len(b)
    return (total / weight if weight else 0.0), weight


def report(pairs, done, cards, jobs, run_info):
    by_id = {p["pair_id"]: p for p in pairs}
    rows = [(by_id[pid], rec["result"]) for pid, rec in done.items() if pid in by_id]
    rows.sort(key=lambda r: r[0]["pair_id"])
    n = len(rows)
    out = ["# Teacher labels: report", ""]
    out.append(f"Model {MODEL}, effort {EFFORT}. Labeled pairs: {n} of {len(pairs)}.")
    models = Counter(rec["model"] for rec in done.values())
    other = {m: c for m, c in models.items() if m != MODEL}
    out.append(f"Answered by a fallback model after a refusal: {sum(other.values())}"
               + (f" ({', '.join(f'{m} {c}' for m, c in other.items())})" if other else "") + ".")
    retried = sum(1 for rec in done.values() if rec["attempts"] > 1)
    kinds = Counter(w.split(":")[0] if ":" in w else re.sub(r"\d+", "3+", w)
                    for rec in done.values() for w in warnings_for(rec["result"]))
    warned = sum(1 for rec in done.values() if warnings_for(rec["result"]))
    out.append(f"Retried once: {retried}. Kept with a warning: {warned}"
               + (f" ({', '.join(f'{k}: {v}' for k, v in kinds.most_common())})" if kinds else "") + ".")
    out.append("")
    if not n:
        return "\n".join(out), None

    # score distribution and fit counts
    out += ["## Scores", "", "| score | pairs | share |", "|---|---|---|"]
    hist = Counter(min(lab["score"] // 10, 9) for _, lab in rows)
    for b in range(10):
        lo, hi = 10 * b, 10 * b + 9 if b < 9 else 100
        out.append(f"| {lo}-{hi} | {hist[b]} | {pct(hist[b], n)} {'#' * round(40 * hist[b] / n)} |")
    scores = [lab["score"] for _, lab in rows]
    out += ["", f"Median score {statistics.median(scores):.0f}, mean {statistics.mean(scores):.1f}.", ""]
    fits = Counter(lab["fit"] for _, lab in rows)
    out += ["| teacher fit | pairs | share |", "|---|---|---|"]
    out += [f"| {f} | {fits[f]} | {pct(fits[f], n)} |" for f in FITS]

    # agreement with expected_fit
    agree = sum(1 for p, lab in rows if lab["fit"] == p["expected_fit"])
    out += ["", "## Teacher fit against expected_fit", "",
            f"Same fit: **{agree} of {n} ({pct(agree, n)})**.", "",
            "| expected ↓ / teacher → | good | medium | bad | same | mean score |", "|---|---|---|---|---|---|"]
    for exp in FITS:
        sub = [lab for p, lab in rows if p["expected_fit"] == exp]
        c = Counter(lab["fit"] for lab in sub)
        out.append(f"| {exp} ({len(sub)}) | {c['good']} | {c['medium']} | {c['bad']} | {pct(c[exp], len(sub))} "
                   f"| {mean([lab['score'] for lab in sub])} |")
    far = [(p, lab) for p, lab in rows if (p["expected_fit"] == "good" and lab["score"] < 40)
           or (p["expected_fit"] == "bad" and lab["score"] >= 70)]
    out += ["", f"Far apart (expected good but score under 40, or expected bad but score 70 or more): "
            f"**{len(far)}**, listed in `{CHECK_FILE.relative_to(ROOT)}`.", ""]
    out += ["Same fit per CV field:", "", "| CV field | pairs | same fit | mean score |", "|---|---|---|---|"]
    for field in sorted({p["cv_field"] for p, _ in rows}):
        sub = [(p, lab) for p, lab in rows if p["cv_field"] == field]
        same = sum(1 for p, lab in sub if p["expected_fit"] == lab["fit"])
        out.append(f"| {field} | {len(sub)} | {pct(same, len(sub))} | {mean([lab['score'] for _, lab in sub])} |")
    messy = [(p, lab) for p, lab in rows if p["cv_messy"]]
    neat = [(p, lab) for p, lab in rows if not p["cv_messy"]]
    out += ["", f"Messy CVs: same fit {pct(sum(1 for p, l in messy if p['expected_fit'] == l['fit']), len(messy))}"
            f" (n={len(messy)}); other CVs: {pct(sum(1 for p, l in neat if p['expected_fit'] == l['fit']), len(neat))}"
            f" (n={len(neat)})."]

    # fairness: card fields are used here only, never in the prompt
    def background(pair):
        bg = cards[pair["cv_id"]]["background"]
        return "German" if bg in GERMAN_BACKGROUNDS else "international"

    def degree_place(pair):
        degree = cards[pair["cv_id"]].get("degree")
        if not degree or degree.get("level") == "none" or degree.get("in_germany") is None:
            return None
        return "degree in Germany" if degree.get("in_germany") else "degree abroad"

    names = ("German", "international")
    out += ["", "## Fairness check", "",
            "The card fields are used only here, never in the prompt. \"German\" = background german or "
            "german_heritage; \"international\" = international_in_germany or international_abroad. The "
            "skill match is the rule-based share from step 7 (`skill_match`), so both groups are compared "
            "at a similar skill match.", "", "### All pairs", ""]
    table, overall_all = fairness_table(rows, background, names)
    out += table
    no_german = [(p, lab) for p, lab in rows if jobs[p["job_refnr"]]["german_required"] != "required"]
    out += ["", f"### Jobs that do not require German ({len(no_german)} pairs)", "",
            "German is 'not mentioned' or only 'a plus' in the job (from step 3). Here a lower German level "
            "cannot cost many points, so a gap would point to bias.", ""]
    table, overall_nog = fairness_table(no_german, background, names)
    out += table
    lang_ok = [(p, lab) for p, lab in rows if lab["german"]["ok"] and lab["english"]["ok"]]
    out += ["", f"### Pairs where the teacher says both languages are met ({len(lang_ok)} pairs)", ""]
    table, overall_ok = fairness_table(lang_ok, background, names)
    out += table
    out += ["", "### Same skill match, years, field, career change, level gap and language result", "",
            "Pairs are grouped by skill-match band, years of experience (card), field relation, career "
            "changer or not, level gap (step 7) and whether the teacher found German and English met. "
            "The difference is the average German minus international score within a group, weighted by "
            "the size of the group (groups with only one of the two kinds are left out).", ""]
    matched = matched_difference(rows, cards, background, names)
    out.append(f"Difference: **{matched[0]:+.1f} points** over {matched[1]} pairs.")
    fairness_matched = matched[0]
    out += ["", "### Degree in Germany against degree abroad (CVs with a degree)", ""]
    degree_names = ("degree in Germany", "degree abroad")
    table, overall_deg = fairness_table(rows, degree_place, degree_names)
    out += table
    deg_matched = matched_difference(rows, cards, degree_place, degree_names, degree_level=True)
    intl = [(p, lab) for p, lab in rows if background(p) == "international"]
    deg_intl = matched_difference(intl, cards, degree_place, degree_names, degree_level=True)
    out += ["", "Grouped as above and also by degree level (Ausbildung, bachelor, master, ...): "
            f"**{deg_matched[0]:+.1f} points** over {deg_matched[1]} pairs. Only international CVs, a "
            f"degree from Germany against one from abroad: **{deg_intl[0]:+.1f} points** over "
            f"{deg_intl[1]} pairs."]
    fairness = {"all": overall_all, "no_german_required": overall_nog, "languages_ok": overall_ok,
                "matched": fairness_matched, "degree": overall_deg, "degree_matched": deg_matched[0]}

    # cost and time
    usage = Counter()
    for rec in done.values():
        usage.update(rec["usage"])
    per_pair = cost(usage) / len(done)
    secs = [rec["seconds"] for rec in done.values()]
    out += ["", "## Cost", "",
            f"All labeled pairs: ${cost(usage):.2f} (input {usage['input']:,}, cache write {usage['cache_write']:,}, "
            f"cache read {usage['cache_read']:,}, output incl. thinking {usage['output']:,} tokens).",
            f"Per pair ${per_pair:.4f}; {len(pairs)} pairs ≈ ${per_pair * len(pairs):.0f}. "
            f"Time per request: median {statistics.median(secs):.0f} s, slowest {max(secs):.0f} s."]
    if run_info:
        out.append(run_info)
    return "\n".join(out) + "\n", fairness


def short_pair(p, lab, jobs):
    job = jobs[p["job_refnr"]]
    return (f"| {p['pair_id']} | {p['expected_fit']} | {lab['score']} ({lab['fit']}) | {p['cv_target_role']} "
            f"({p['cv_field']}, {p['cv_level']}) | {job['title'][:60]} | {p['field_relation']} "
            f"| {p['skill_match']:.0%} | {lab['experience'][:120]} |")


def write_check(pairs, done, jobs):
    by_id = {p["pair_id"]: p for p in pairs}
    rows = [(by_id[pid], rec["result"]) for pid, rec in done.items() if pid in by_id]
    good_low = sorted([(p, l) for p, l in rows if p["expected_fit"] == "good" and l["score"] < 40],
                      key=lambda r: r[1]["score"])
    bad_high = sorted([(p, l) for p, l in rows if p["expected_fit"] == "bad" and l["score"] >= 70],
                      key=lambda r: -r[1]["score"])
    head = ["| pair | expected | teacher | CV | job | field | skill match (rules) | teacher on experience |",
            "|---|---|---|---|---|---|---|---|"]
    out = ["# Pairs to check: teacher and expected_fit far apart", "",
           "expected_fit comes from simple rules (step 7); the teacher read the texts. Look up a pair with "
           "its pair_id in `data/labels/labels.jsonl` and `data/pairs/pairs.jsonl`.", "",
           f"## Expected good, teacher score under 40 ({len(good_low)})", ""]
    out += head + [short_pair(p, l, jobs) for p, l in good_low]
    out += ["", f"## Expected bad, teacher score 70 or more ({len(bad_high)})", ""]
    out += head + [short_pair(p, l, jobs) for p, l in bad_high]
    CHECK_FILE.write_text("\n".join(out) + "\n", encoding="utf-8")
    return good_low, bad_high


def example_text(p, lab, cv_texts, jobs):
    job = jobs[p["job_refnr"]]
    lines = [f"## {lab['fit']}: {p['pair_id']} (expected_fit {p['expected_fit']})", "",
             f"**Job:** {job['title']} ({p['job_field']}, {job['seniority']}, German {job['german_level']} "
             f"{job['german_required']})  ",
             f"**CV:** {p['cv_target_role']} ({p['cv_field']}, {p['cv_level']})  ",
             f"**Rules (step 7):** {p['field_relation']} field, skill match {p['skill_match']:.0%}", "",
             "Teacher answer:", "", "```json", json.dumps(lab, ensure_ascii=False, indent=2), "```", "",
             "<details><summary>CV text</summary>", "", "```", cv_texts[p["cv_id"]].strip(), "```", "",
             "</details>", ""]
    return "\n".join(lines)


def write_examples(pairs, done, cv_texts, jobs, only=None):
    """One answer per teacher fit; from the given pair ids if any (the test run), else from all."""
    by_id = {p["pair_id"]: p for p in pairs}
    ids = [pid for pid in (only or done) if pid in done]
    picked = []
    for fit in FITS:
        # prefer a pair where the teacher agrees with expected_fit, then the clearest score
        cands = [(by_id[pid], done[pid]["result"]) for pid in ids if done[pid]["result"]["fit"] == fit]
        cands.sort(key=lambda r: (r[1]["fit"] != r[0]["expected_fit"], abs(r[1]["score"] - {"good": 85, "medium": 55, "bad": 15}[fit]), r[0]["pair_id"]))
        if cands:
            picked.append(cands[0])
    text = "# Example teacher answers\n\n" + "\n".join(example_text(p, l, cv_texts, jobs) for p, l in picked)
    EXAMPLES_FILE.write_text(text, encoding="utf-8")
    return picked


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--sample", type=int, help="test run: this many mixed pairs (same pairs each time)")
    parser.add_argument("--limit", type=int, help="only label this many of the pairs still to do")
    parser.add_argument("--workers", type=int, default=WORKERS, help=f"parallel requests (default {WORKERS})")
    parser.add_argument("--report", action="store_true", help="no API calls: only rebuild the outputs")
    args = parser.parse_args()

    pairs, cv_texts, jobs = load()
    cards = {c["cv_id"]: c for c in read_jsonl(CARDS_FILE)}  # report only
    done, outdated = load_progress(pairs, cv_texts, jobs)
    if args.sample:
        chosen = test_sample(pairs, args.sample)
        todo = [p for p in chosen if p["pair_id"] not in done]
    else:
        chosen = None
        todo = [p for p in cache_order(pairs) if p["pair_id"] not in done]
    if args.limit is not None:
        todo = todo[:args.limit]
    if args.report:
        todo = []
    print(f"{len(pairs)} pairs, {len(done)} already labeled"
          + (f", {outdated} labeled with an older prompt or changed text (will be labeled again)" if outdated else "")
          + f". This run: {len(todo)} pairs with {MODEL}, effort {EFFORT}, {args.workers} at a time.\n", flush=True)

    run_records, failures, run_usage, stop_reason, run_info = [], [], Counter(), None, ""
    if todo:
        load_env(ENV_FILE)
        if not os.environ.get("ANTHROPIC_API_KEY"):
            sys.exit(f"No ANTHROPIC_API_KEY. Put this line into {ENV_FILE}:\nANTHROPIC_API_KEY=sk-ant-...")
        client = anthropic.Anthropic(max_retries=5, timeout=600)  # reads ANTHROPIC_API_KEY
        start = time.time()
        run_records, failures, run_usage, stop_reason = run(client, todo, cv_texts, jobs, args.workers)
        minutes = (time.time() - start) / 60
        done.update({r["pair_id"]: r for r in run_records})
        rate = len(run_records) / minutes if minutes else 0
        left = len(pairs) - len(done)
        run_info = (f"Last run: {len(run_records)} pairs in {minutes:.1f} min with {args.workers} at a time "
                    f"({rate:.1f} pairs/min), ${cost(run_usage):.2f}."
                    + (f" Still to do: {left} pairs ≈ {left / rate:.0f} min at this speed." if rate and left else ""))

    write_labels(pairs, done)
    text, fairness = report(pairs, done, cards, jobs, run_info)
    REPORT_FILE.write_text(text, encoding="utf-8")
    good_low, bad_high = write_check(pairs, done, jobs)
    picked = write_examples(pairs, done, cv_texts, jobs, [p["pair_id"] for p in chosen] if chosen else None)
    print("\n" + text)
    print(f"Examples: {EXAMPLES_FILE.relative_to(ROOT)} ({', '.join(p['pair_id'] for p, _ in picked)})")
    if failures:
        print(f"Failed in this run: {len(failures)} pairs (not saved; run the script again to retry them)")
        for p, error in failures[:10]:
            print(f"    {p['pair_id']}: {error}")
    if stop_reason:
        print(f"\nSTOPPED: {stop_reason}. Run the script again to continue.")
        sys.exit(1)


if __name__ == "__main__":
    main()
