#!/usr/bin/env python3
"""Extract facts from the clean job ads with Claude (seniority, skills, German level, ...).

Reads   data/clean/jobs_clean.jsonl
Writes  data/extracted/jobs_extracted.jsonl   IT ads: all clean fields + the extracted fields
        data/extracted/removed_non_it.jsonl   ads with is_it_job = false, same fields
        data/extracted/progress.jsonl         one line per finished ad, so a stopped run can continue

    .venv/bin/python scripts/extract_jobs.py --limit 10   # test run: the next 10 ads
    .venv/bin/python scripts/extract_jobs.py              # all ads that are not done yet

Needs the Anthropic SDK (.venv/bin/pip install -r requirements.txt)
and the API key in .env:  ANTHROPIC_API_KEY=sk-ant-...
"""

import argparse
import hashlib
import json
import os
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import anthropic

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"
CLEAN_FILE = ROOT / "data" / "clean" / "jobs_clean.jsonl"
OUT_DIR = ROOT / "data" / "extracted"
OUT_JOBS = OUT_DIR / "jobs_extracted.jsonl"
OUT_REMOVED = OUT_DIR / "removed_non_it.jsonl"
PROGRESS_FILE = OUT_DIR / "progress.jsonl"

MODEL = "claude-haiku-5-5"
EFFORT = "medium"          # low | medium | high: how much the model thinks before it answers
MAX_TOKENS = 16000         # thinking counts toward this limit
WORKERS = 4                # requests at the same time
STOP_AFTER_FAILURES = 10   # failed ads in a row before the script stops
# Models with a server-side refusal fallback: if the model declines, the API answers with another
# model in the same call (Haiku 5.5 has none). Only used by compare_models.py.
SERVER_FALLBACK = {"claude-sonnet-5-5"}

# USD per million tokens (prompts up to 100K tokens; cache write = 5-minute cache)
PRICES = {
    "claude-haiku-5-5": {"input": 0.10, "cache_write": 0.125, "cache_read": 0.01, "output": 0.50},
    "claude-sonnet-5-5": {"input": 2.00, "cache_write": 2.50, "cache_read": 0.10, "output": 10.00},
}

LEVELS = ["A1", "A2", "B1", "B2", "C1", "C2", "native", "not_mentioned"]
ALLOWED = {
    "seniority": ["junior", "mid", "senior", "unknown"],
    "german_level": LEVELS,
    "german_required": ["required", "plus", "not_mentioned"],
    "english_level": LEVELS,
    "english_required": ["required", "plus", "not_mentioned"],
    "degree_required": ["yes", "no", "or_equivalent", "not_mentioned"],
    "remote": ["yes", "hybrid", "no", "unknown"],
}
NEW_FIELDS = ["is_it_job", "seniority", "min_years_experience", "must_have_skills",
              "nice_to_have_skills", "methods", "german_level", "german_required", "german_text",
              "english_level", "english_required", "degree_required", "remote"]
LIST_FIELDS = ["must_have_skills", "nice_to_have_skills", "methods"]

SCHEMA = {
    "type": "object",
    "properties": {
        "is_it_job": {"type": "boolean"},
        "seniority": {"type": "string", "enum": ALLOWED["seniority"]},
        "min_years_experience": {"anyOf": [{"type": "number"}, {"type": "null"}]},
        "must_have_skills": {"type": "array", "items": {"type": "string"}},
        "nice_to_have_skills": {"type": "array", "items": {"type": "string"}},
        "methods": {"type": "array", "items": {"type": "string"}},
        # german_text comes before german_level: the model quotes first, then rates the quote
        "german_text": {"type": "string"},
        "german_level": {"type": "string", "enum": LEVELS},
        "german_required": {"type": "string", "enum": ALLOWED["german_required"]},
        "english_level": {"type": "string", "enum": LEVELS},
        "english_required": {"type": "string", "enum": ALLOWED["english_required"]},
        "degree_required": {"type": "string", "enum": ALLOWED["degree_required"]},
        "remote": {"type": "string", "enum": ALLOWED["remote"]},
    },
    "required": NEW_FIELDS,
    "additionalProperties": False,
}

SYSTEM_PROMPT = """\
You extract facts from one job ad from the German job board of the Bundesagentur für Arbeit. \
The ad is in German or English and comes inside <job_ad> tags. Answer with the JSON object of the \
output format. Use only what the ad says.

If the ad does not say something clearly, do not guess: use "unknown" (seniority, remote), \
"not_mentioned" (german_level, english_level) or null (min_years_experience).

# is_it_job
true when the main work of the job is technical IT work: software development (web, backend, \
mobile, embedded, games), data science, data engineering, machine learning, DevOps, cloud, IT \
operations, system or network administration, IT security, QA and testing, IT support, IT \
architecture, IT consulting, and project or product management of software. Apprenticeships, \
internships and working-student jobs in these areas count too.
false when the main work is something else, even if the ad names IT tools or a word like "Java", \
"Python", "React" or "Cloud": sales (also of IT products), recruiting, HR, marketing, office work, \
mechanical or electrical engineering without software work, production, logistics, care, teaching.
If it is not clear, answer true, so the ad is kept. Fill in all other fields for non-IT ads too.

# seniority: junior, mid, senior or unknown
Go through these steps and stop at the first one that fits:
1. The job title: "Junior", "Trainee", "Werkstudent", "Praktikant", "Praktikum", "Ausbildung", \
"Azubi", "Einsteiger", "Graduate" → junior. "Senior", "Lead", "Principal", "Staff", "Head of", \
"Architekt", "Architect", "Expert", "Experte" → senior. A title with words for two levels \
("Junior/Senior Developer") → go to step 2.
2. The years of experience asked for: 0–2 → junior, 3–4 → mid, 5 or more → senior.
3. The text says the job is for beginners or graduates ("Berufseinsteiger", "Absolventen", \
"erste Berufserfahrung", "entry level") → junior.
4. Anything else → unknown. This includes experience asked for without a number ("mehrjährige \
Berufserfahrung", "fundierte Erfahrung", "several years").

# min_years_experience
The years of work experience the ad asks for, as a number. A range → the lower number \
("3–5 Jahre" → 3). "3+ years" → 3. Several numbers for different things → the highest of them. \
No number ("mehrjährige Erfahrung") → null.

# must_have_skills and nice_to_have_skills
Technical skills:
- technologies and tools with their own name: programming and query languages (Python, SQL), \
frameworks and libraries (React, Spring Boot, pandas), databases (PostgreSQL, MongoDB), cloud \
platforms and services (AWS, Azure, AWS Lambda), tools and platforms (Git, Docker, Kubernetes, \
Terraform, Jira, SAP), protocols (REST, GraphQL, MQTT)
- technical fields and concepts: Machine Learning, Deep Learning, CI/CD, DevOps, Microservices, \
Test-Driven Development, Domain-Driven Design, IT Security, Generative AI, LLMs
Not skills, leave them out:
- work methods (Scrum, Kanban, Agile ...): they go into methods
- general good practice: Clean Code, Code Reviews, Pair Programming, Refactoring, Documentation, \
Best Practices
- standards and regulations: ISO 27001, WCAG, BSI
- general areas without a name: "Datenbanken", "moderne Frameworks", "Programmiersprachen"
- soft skills, spoken languages, degrees, years of experience
Which list:
- nice_to_have_skills: skills the ad marks as optional: "wünschenswert", "von Vorteil", \
"idealerweise", "gerne", "ein Plus", "optional", "nice to have", "a plus", "bonus", "preferred".
- must_have_skills: all other skills the ad asks for or names in the tasks or the tech stack.
Write each skill once, in English, with its usual name, standard spelling and capitalization: \
"JavaScript" not "JS", "TypeScript", "Node.js", "Kubernetes" not "K8s", "PostgreSQL" not \
"Postgres", "Visual Studio Code" not "VS Code", "AWS", "Azure", "GCP" not "Google Cloud \
Platform", "REST" not "REST APIs", "Machine Learning" not "ML". Split combined items: \
"Java/Kotlin" → "Java", "Kotlin". A skill in must_have_skills is not repeated in \
nice_to_have_skills.

# methods
The work methods the ad names, required or optional: Scrum, Kanban, Agile ("agile Methoden", \
"agiles Arbeiten"), SAFe, Lean, Design Thinking, Waterfall, V-Model, ITIL, PRINCE2. In English, \
each once. A method is not repeated in the skill lists. Empty list if the ad names none.

# german_text
The exact words from the ad about German, copied character for character: no translation, no \
summary, no changes. Copy the whole sentence or list item that states it. If the ad talks about \
German in several places, join the quotes with " | ". Empty string "" if the ad does not mention \
German as a language.

# german_level: A1, A2, B1, B2, C1, C2, native or not_mentioned
Use this guide the same way every time:
- a CEFR level in the ad → that level; two levels ("B2/C1", "B2–C1") → the lower one; \
"mindestens B2" → B2
- "Grundkenntnisse", "Basiskenntnisse", "erste Kenntnisse", "basic" → A2
- "gute Deutschkenntnisse", "gutes Deutsch", "good German" → B2
- "sehr gute", "fließend", "fließende", "exzellente", "hervorragende", "very good", "fluent", \
"excellent" → C1
- "verhandlungssicher", "business fluent" → C2
- "Muttersprache", "muttersprachlich", "Muttersprachniveau", "native" → native
- German not mentioned → not_mentioned. Do not guess from the language the ad is written in.
- German named without a word for how good ("Deutschkenntnisse erforderlich", "Deutsch", \
"German skills") → not_mentioned, because the level is not stated; still copy the words into \
german_text.
- German explicitly not needed ("German is not required", "keine Deutschkenntnisse nötig") → \
not_mentioned; still copy the words into german_text.
"in Wort und Schrift" does not change the level. Words that make German optional ("von Vorteil", \
"wünschenswert") do not change the level either: rate the words for how good (german_required \
says that it is optional). One phrase for \
several languages counts for each: "sehr gute Deutsch- und Englischkenntnisse" → German C1 and \
English C1. Two levels for German in one ad ("gute, idealerweise sehr gute Deutschkenntnisse") → \
the lower one.

# german_required: required, plus or not_mentioned
Whether the ad needs German at all, whatever the level:
- required: the ad asks for German without a word that makes it optional ("Sehr gute \
Deutschkenntnisse erforderlich", "Deutsch C1", a list item under the requirements, "fluent German \
is a must").
- plus: German is optional: "von Vorteil", "wünschenswert", "idealerweise", "ein Plus", "gerne", \
"nice to have", "a plus", "preferred". Also when German or English is enough ("sehr gute Deutsch- \
oder Englischkenntnisse") → plus for both languages.
- not_mentioned: the ad does not mention German, or says German is not needed.
If one level is required and a higher one is a plus ("gute, idealerweise sehr gute \
Deutschkenntnisse") → required.

# english_level and english_required
Same values and the same guides as german_level and german_required, for English.

# degree_required: yes, no, or_equivalent or not_mentioned
About a university degree (Studium, Hochschulabschluss, Bachelor, Master, Diplom, PhD).
- yes: the ad asks for a degree and names no alternative.
- or_equivalent: a degree or a named alternative: "oder eine vergleichbare Qualifikation", \
"oder eine Ausbildung als Fachinformatiker", "or equivalent experience".
- no: the ad says a degree is not needed ("auch ohne Studium"), asks only for vocational \
training (Ausbildung), or names a degree only as optional ("von Vorteil", "wünschenswert").
- not_mentioned: the ad says nothing about a degree or about vocational training.

# remote: yes, hybrid, no or unknown
- yes: fully remote work is possible ("100% remote", "Full Remote", "ortsunabhängig", "remote \
from anywhere in Germany"), also "remote oder hybrid".
- hybrid: some work from home is possible ("Homeoffice", "mobiles Arbeiten", "2 Tage remote", \
"hybrid"), but not fully remote.
- no: the ad says the work is on site only ("ausschließlich vor Ort", "kein Homeoffice", \
"Präsenzpflicht"). An office address alone is not enough.
- unknown: the ad says nothing about remote work or home office.
"""

# Changes to the model, prompt or schema change this id, and then every ad is extracted again,
# so all ads in the output always follow the same rules.
PROMPT_ID = hashlib.sha256(json.dumps([MODEL, EFFORT, SYSTEM_PROMPT, SCHEMA]).encode()).hexdigest()


class BadAnswer(Exception):
    """The model gave no usable answer for an ad, also after the retry."""

    def __init__(self, message, usage):
        super().__init__(message)
        self.usage = usage


class Fatal(Exception):
    """An error that will hit every ad (wrong key, no credit, unknown model): stop the run."""


# ---------------------------------------------------------------- setup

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


def ad_prompt(ad):
    return (f"<job_ad>\nTitle: {ad['title']}\nEmployer: {ad['employer']}\nCity: {ad['city']}\n\n"
            f"{ad['full_description']}\n</job_ad>")


def input_hash(ad):
    return hashlib.sha256((PROMPT_ID + ad_prompt(ad)).encode()).hexdigest()[:16]


def load_progress(ads):
    """Finished ads from earlier runs: refnr -> record. Old prompt or changed ad text -> not done."""
    hashes = {ad["refnr"]: input_hash(ad) for ad in ads}
    done, outdated = {}, set()
    if not PROGRESS_FILE.exists():
        return done, 0
    for line in PROGRESS_FILE.open(encoding="utf-8"):
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue  # a line cut off when the script was killed
        refnr = record.get("refnr")
        if refnr not in hashes:
            continue
        if record.get("input_hash") == hashes[refnr]:
            done[refnr] = record  # a later line for the same ad wins
            outdated.discard(refnr)
        elif refnr not in done:
            outdated.add(refnr)
    return done, len(outdated)


# ---------------------------------------------------------------- checks

def words(text):
    """Lower case, every run of punctuation / spaces / Markdown -> one space. For quote checks."""
    return re.sub(r"[\W_]+", " ", text.lower()).strip()


def check(text, source):
    """Parse and check one answer.

    Returns (result, errors, warnings). errors: the answer cannot be used.
    warnings: the answer is usable but breaks a rule (German quote not exact).
    """
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        return None, [f"not valid JSON ({e.msg})"], []
    if not isinstance(data, dict):
        return None, ["the answer is not a JSON object"], []

    errors = []
    missing = [f for f in NEW_FIELDS if f not in data]
    if missing:
        errors.append(f"missing fields: {', '.join(missing)}")
    if not isinstance(data.get("is_it_job"), bool):
        errors.append("is_it_job must be true or false")
    for field, allowed in ALLOWED.items():
        if data.get(field) not in allowed:
            errors.append(f"{field} must be one of {allowed}, got {data.get(field)!r}")
    years = data.get("min_years_experience")
    if years is not None and (isinstance(years, bool) or not isinstance(years, (int, float))
                              or not 0 <= years <= 40):
        errors.append(f"min_years_experience must be a number or null, got {years!r}")
    for field in LIST_FIELDS:
        value = data.get(field)
        if not isinstance(value, list) or not all(isinstance(s, str) for s in value):
            errors.append(f"{field} must be a list of strings")
    if not isinstance(data.get("german_text"), str):
        errors.append("german_text must be a string")
    if errors:
        return None, errors, []

    # lists: trimmed, each name once (case-insensitive); methods first, so a method that the
    # model also put into a skill list is removed there, and a must-have skill from the nice list
    seen, lists = set(), {}
    for field in ("methods", "must_have_skills", "nice_to_have_skills"):
        lists[field] = []
        for name in data[field]:
            name = name.strip()
            if name and name.lower() not in seen:
                seen.add(name.lower())
                lists[field].append(name)
    if isinstance(years, float) and years.is_integer():
        years = int(years)
    german_text = data["german_text"].strip()

    result = {f: data[f] for f in NEW_FIELDS}
    result.update(lists, min_years_experience=years, german_text=german_text)

    warnings = []
    if not german_text and (result["german_level"], result["german_required"]) != ("not_mentioned",) * 2:
        warnings.append(f"german_level is {result['german_level']} and german_required is "
                        f"{result['german_required']}, but german_text is empty")
    if years is not None and result["seniority"] == "unknown":
        warnings.append(f"min_years_experience is {years}, so seniority must come from step 2, not unknown")
    for lang in ("german", "english"):
        if result[f"{lang}_level"] != "not_mentioned" and result[f"{lang}_required"] == "not_mentioned":
            warnings.append(f"{lang}_level is {result[f'{lang}_level']} but {lang}_required is not_mentioned")
    source_words = words(source)
    for quote in german_text.split(" | "):
        if quote.strip() and words(quote) not in source_words:
            warnings.append(f"german_text is not copied word for word from the ad: {quote[:80]!r}")
    return result, [], warnings


# ---------------------------------------------------------------- API

def add_usage(total, usage):
    total["input"] += usage.input_tokens
    total["cache_write"] += usage.cache_creation_input_tokens or 0
    total["cache_read"] += usage.cache_read_input_tokens or 0
    total["output"] += usage.output_tokens  # thinking included


def cost(usage, model=MODEL):
    return sum(usage.get(k, 0) * price for k, price in PRICES[model].items()) / 1_000_000


def ask(client, model, ad, note):
    params = dict(
        model=model,
        max_tokens=MAX_TOKENS,
        system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": ad_prompt(ad) + note}],
        output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}},
    )
    try:
        if model in SERVER_FALLBACK:
            return client.beta.messages.create(**params, betas=["server-side-fallback-2026-07-01"],
                                               fallbacks="default")
        return client.messages.create(**params)
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError,
            anthropic.NotFoundError, anthropic.BadRequestError) as e:
        raise Fatal(f"{type(e).__name__}: {e.message}") from e
    # RateLimitError, 5xx and network errors: the SDK has already retried them (max_retries)


def extract_one(client, ad, model=MODEL):
    """One ad -> dict(result, warnings, usage, attempts, model). Retries once if the answer is not usable.

    "model" is the model that wrote the answer: another one only after a refusal fallback.
    """
    usage = Counter()
    note = ""
    for attempt in (1, 2):
        response = ask(client, model, ad, note)
        add_usage(usage, response.usage)
        if response.stop_reason == "refusal":
            category = response.stop_details.category if response.stop_details else None
            result, errors, warnings = None, [f"the model declined to answer ({category})"], []
        else:
            text = "".join(block.text for block in response.content if block.type == "text")
            result, errors, warnings = check(text, ad_prompt(ad))
            if errors and response.stop_reason == "max_tokens":
                errors.append(f"the answer was cut off at max_tokens={MAX_TOKENS}")
        if not errors and not warnings:
            break
        note = ("\n\nAn earlier answer for this ad was rejected: " + "; ".join(errors + warnings)
                + ". Follow the rules exactly.")
    if errors:
        raise BadAnswer("; ".join(errors), dict(usage))
    return {"result": result, "warnings": warnings, "usage": dict(usage), "attempts": attempt,
            "model": response.model}


# ---------------------------------------------------------------- run

def run(client, todo, workers):
    """Extract all ads in todo; every finished ad goes to the progress file at once.

    Returns (records of this run, failures [(ad, error)], usage of this run, stop reason or None).
    """
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    records, failures, usage = [], [], Counter()
    stop_reason, in_a_row = None, 0
    width = len(str(len(todo)))
    with PROGRESS_FILE.open("a", encoding="utf-8") as progress, \
            ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(extract_one, client, ad): ad for ad in todo}
        try:
            for n, future in enumerate(as_completed(futures), 1):
                ad = futures[future]
                head = f"[{n:>{width}}/{len(todo)}] {ad['refnr']:<28}"
                try:
                    out = future.result()
                except Fatal as e:
                    stop_reason = str(e)
                    break
                except (BadAnswer, anthropic.APIError) as e:
                    usage.update(getattr(e, "usage", {}))
                    failures.append((ad, str(e)))
                    print(f"{head} FAILED: {e}", flush=True)
                    in_a_row += 1
                    if in_a_row >= STOP_AFTER_FAILURES:
                        stop_reason = f"{STOP_AFTER_FAILURES} ads failed in a row"
                        break
                    continue
                in_a_row = 0
                usage.update(out["usage"])
                record = {"refnr": ad["refnr"], "input_hash": input_hash(ad), **out}
                progress.write(json.dumps(record, ensure_ascii=False) + "\n")
                progress.flush()
                records.append(record)
                result = out["result"]
                kind = "IT    " if result["is_it_job"] else "NOT IT"
                extra = " (retried)" if out["attempts"] > 1 else ""
                extra += "".join(f"\n      warning: {w}" for w in out["warnings"])
                print(f"{head} {kind} {result['seniority']:<7} DE {result['german_level']:<13} "
                      f"{ad['title'][:55]}{extra}", flush=True)
        except KeyboardInterrupt:
            stop_reason = "stopped with Ctrl+C"
        if stop_reason:
            pool.shutdown(wait=True, cancel_futures=True)  # requests already running are lost
    return records, failures, usage, stop_reason


def write_outputs(ads, done):
    """Write both output files from all finished ads, in the order of the clean file."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    kept = removed = 0
    with OUT_JOBS.open("w", encoding="utf-8") as jobs, OUT_REMOVED.open("w", encoding="utf-8") as rem:
        for ad in ads:
            record = done.get(ad["refnr"])
            if not record:
                continue
            row = {**ad, **record["result"]}
            line = json.dumps(row, ensure_ascii=False) + "\n"
            if record["result"]["is_it_job"]:
                jobs.write(line)
                kept += 1
            else:
                rem.write(line)
                removed += 1
    return kept, removed


# ---------------------------------------------------------------- report

def pct(n, total):
    return f"{n:>4}  {100 * n / total:5.1f}%" if total else f"{n:>4}"


def print_details(ads_by_refnr, records):
    print("\n=== Results of this run ===")
    for record in records:
        ad, r = ads_by_refnr[record["refnr"]], record["result"]
        print(f"\n{ad['title']}  |  {ad['employer']}, {ad['city']}  |  {ad['refnr']}")
        print(f"  is_it_job:            {r['is_it_job']}")
        print(f"  seniority:            {r['seniority']}   (min_years_experience: {r['min_years_experience']})")
        print(f"  must_have_skills:     {', '.join(r['must_have_skills']) or '-'}")
        print(f"  nice_to_have_skills:  {', '.join(r['nice_to_have_skills']) or '-'}")
        print(f"  methods:              {', '.join(r['methods']) or '-'}")
        print(f"  german:               {r['german_level']}, {r['german_required']}   "
              f"german_text: {r['german_text']!r}")
        print(f"  english:              {r['english_level']}, {r['english_required']}")
        print(f"  degree_required:      {r['degree_required']}   remote: {r['remote']}")
        for w in record["warnings"]:
            print(f"  warning: {w}")


def print_summary(ads, done, run_usage, run_count, failures, stop_reason):
    ads_by_refnr = {ad["refnr"]: ad for ad in ads}
    results = [done[ad["refnr"]]["result"] for ad in ads if ad["refnr"] in done]
    it = [r for r in results if r["is_it_job"]]
    non_it = [ads_by_refnr[ad["refnr"]] for ad in ads
              if ad["refnr"] in done and not done[ad["refnr"]]["result"]["is_it_job"]]

    print("\n=== Summary (all extracted ads so far) ===")
    print(f"Ads in the clean file:  {len(ads)}")
    print(f"Extracted:              {len(results)}   (still to do: {len(ads) - len(results)})")
    print(f"Non-IT ads removed:     {len(non_it)}   -> {OUT_REMOVED.relative_to(ROOT)}")
    for ad in non_it[:15]:
        print(f"    {ad['title'][:70]}  ({ad['employer'][:30]})")
    if len(non_it) > 15:
        print(f"    ... and {len(non_it) - 15} more")
    print(f"IT ads kept:            {len(it)}   -> {OUT_JOBS.relative_to(ROOT)}")

    if it:
        print(f"\nSeniority (IT ads, n={len(it)})")
        counts = Counter(r["seniority"] for r in it)
        for value in ALLOWED["seniority"]:
            print(f"  {value:<14}{pct(counts[value], len(it))}")

        print(f"\nGerman level (IT ads, n={len(it)})")
        counts = Counter(r["german_level"] for r in it)
        for value in LEVELS:
            print(f"  {value:<14}{pct(counts[value], len(it))}")
        counts = Counter(r["german_required"] for r in it)
        print("  German is: " + ", ".join(f"{v} {counts[v]}" for v in ALLOWED["german_required"]))

        # count each skill once per ad; skills that differ only in capitalization are merged
        in_ads, must, nice, spelling = Counter(), Counter(), Counter(), {}
        for r in it:
            for field, counter in (("must_have_skills", must), ("nice_to_have_skills", nice)):
                for skill in r[field]:
                    key = skill.lower()
                    spelling.setdefault(key, Counter())[skill] += 1
                    counter[key] += 1
                    in_ads[key] += 1
        print(f"\nTop 20 skills, names as the model wrote them (merged names: scripts/merge_skills.py)\n(IT ads, n={len(it)}: ads that name the skill, must-have / nice-to-have)")
        for rank, (key, n) in enumerate(in_ads.most_common(20), 1):
            name = spelling[key].most_common(1)[0][0]
            print(f"  {rank:>2}. {name:<24}{pct(n, len(it))}   must {must[key]:>4}   nice {nice[key]:>4}")

    warned = sum(1 for r in done.values() if r["warnings"])
    retried = sum(1 for r in done.values() if r["attempts"] > 1)
    print(f"\nRetried once: {retried} ads.  Kept with a warning (see progress.jsonl): {warned} ads.")
    if failures:
        print(f"Failed in this run: {len(failures)} ads (not saved; run the script again to retry them)")
        for ad, error in failures[:10]:
            print(f"    {ad['refnr']}: {error}")

    print("\n=== Cost ===")
    print(f"This run: {run_count} ads, ${cost(run_usage):.4f}  "
          f"(tokens: input {run_usage['input']:,}, cache write {run_usage['cache_write']:,}, "
          f"cache read {run_usage['cache_read']:,}, output incl. thinking {run_usage['output']:,})")
    if done:
        per_ad = sum(cost(r["usage"]) for r in done.values()) / len(done)
        print(f"Average per ad: ${per_ad:.5f}  ->  estimate for all {len(ads)} ads: "
              f"${per_ad * len(ads):.2f}  (still to do: ${per_ad * (len(ads) - len(done)):.2f})")
    if stop_reason:
        print(f"\nSTOPPED: {stop_reason}. Run the script again to continue.")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--limit", type=int, help="only extract this many ads (test run)")
    parser.add_argument("--workers", type=int, default=WORKERS, help=f"parallel requests (default {WORKERS})")
    args = parser.parse_args()

    load_env(ENV_FILE)
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit(f"No ANTHROPIC_API_KEY. Put this line into {ENV_FILE}:\nANTHROPIC_API_KEY=sk-ant-...")

    ads = [json.loads(line) for line in CLEAN_FILE.open(encoding="utf-8") if line.strip()]
    done, outdated = load_progress(ads)
    todo = [ad for ad in ads if ad["refnr"] not in done]
    if args.limit is not None:
        todo = todo[:args.limit]
    print(f"{len(ads)} ads, {len(done)} already done"
          + (f", {outdated} done with an older prompt or changed text (will be done again)" if outdated else "")
          + f". This run: {len(todo)} ads with {MODEL}, effort {EFFORT}, {args.workers} at a time.\n")

    run_records, failures, run_usage, stop_reason = [], [], Counter(), None
    if todo:
        client = anthropic.Anthropic(max_retries=5, timeout=120)  # reads ANTHROPIC_API_KEY
        run_records, failures, run_usage, stop_reason = run(client, todo, args.workers)
        done.update({r["refnr"]: r for r in run_records})
    write_outputs(ads, done)

    if run_records and len(run_records) <= 20:
        print_details({ad["refnr"]: ad for ad in ads}, run_records)
    print_summary(ads, done, run_usage, len(run_records), failures, stop_reason)
    if stop_reason:
        sys.exit(1)


if __name__ == "__main__":
    main()
