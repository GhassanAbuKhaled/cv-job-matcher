#!/usr/bin/env python3
"""Build the training data for fine-tuning (Unsloth, chat messages) from the teacher labels.

Reads   data/pairs/pairs.jsonl           the 6,000 pairs and their train / test split
        data/labels/labels.jsonl         the teacher's answer for each pair
        data/cvs/cvs.jsonl               cv_text: the CV as the teacher saw it
        data/extracted/jobs_final.jsonl  title + full_description of each job ad
        data/cvs/cv_profiles.jsonl       ONLY to check that no card name is in a CV text
Writes  config/system_prompt.txt         the system message, the same in every line (also for the app)
        data/train/train.jsonl           5,400 lines {"messages": [system, user, assistant]}
        data/train/test.jsonl            600 lines, the same format
        data/train/train_ids.txt         the pair_id of each line of train.jsonl, in the same order
        data/train/test_ids.txt          the same for test.jsonl
        data/train/train_report.md       counts, checks and token lengths (also printed)
        data/train/kaggle_training_data.zip   train.jsonl, test.jsonl, system_prompt.txt

    .venv/bin/python scripts/make_train_data.py

No API calls. The token count downloads the Qwen3.5-4B tokenizer from Hugging Face once.
Rules and results: doc/09_training_data.md.
"""

import json
import math
import statistics
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAIRS_FILE = ROOT / "data" / "pairs" / "pairs.jsonl"
LABELS_FILE = ROOT / "data" / "labels" / "labels.jsonl"
CVS_FILE = ROOT / "data" / "cvs" / "cvs.jsonl"
CARDS_FILE = ROOT / "data" / "cvs" / "cv_profiles.jsonl"
JOBS_FILE = ROOT / "data" / "extracted" / "jobs_final.jsonl"
PROMPT_FILE = ROOT / "config" / "system_prompt.txt"
OUT_DIR = ROOT / "data" / "train"
SPLIT_FILES = {"train": OUT_DIR / "train.jsonl", "test": OUT_DIR / "test.jsonl"}
ID_FILES = {"train": OUT_DIR / "train_ids.txt", "test": OUT_DIR / "test_ids.txt"}
REPORT_FILE = OUT_DIR / "train_report.md"
ZIP_FILE = OUT_DIR / "kaggle_training_data.zip"

TOKENIZER = "Qwen/Qwen3.5-4B"
EXPECTED = {"train": 5400, "test": 600}
TODAY = "December 2026"   # the date the teacher was given (doc/08); the app gives the real month
ZIP_TIME = (2026, 12, 15, 0, 0, 0)   # fixed, so the same data gives the same zip
TOKEN_LIMITS = (2048, 4096)

# The teacher's answer: these keys, always in this order (as in scripts/teacher_labels.py)
FIELDS = ["score", "fit", "matching_skills", "missing_skills", "experience", "german", "english", "tip"]
LANG_FIELDS = ["needed", "cv_has", "ok"]
SEPARATOR = "\n\nJob:\n"   # between the CV and the job in the user message

SYSTEM_PROMPT = """\
You compare a CV with a job ad. Answer only with JSON in this format:
{"score": <0-100>,
 "fit": "good" (score 70-100) | "medium" (40-69) | "bad" (0-39),
 "matching_skills": [<the job's skills that the CV shows>],
 "missing_skills": [<the job's skills that the CV does not show>],
 "experience": "<one sentence: the CV's relevant experience against the job>",
 "german": {"needed": "<level> required" | "<level> plus" | "required" | "plus" | "not mentioned", \
"cv_has": "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "native" | "not stated", "ok": true | false},
 "english": {<the same keys as german>},
 "tip": "<one or two sentences to the candidate>"}"""


def read_jsonl(path):
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def fail(message):
    sys.exit(f"CHECK FAILED: {message}")


# ---------------------------------------------------------------- build

def user_text(cv_text, job):
    return (f"Today: {TODAY}\n\nCV:\n{cv_text.strip()}"
            f"{SEPARATOR}{job['title'].strip()}\n{job['full_description'].strip()}")


def answer_text(label):
    """The teacher's answer as compact JSON, keys in the fixed order. Nothing else from the label."""
    answer = {f: label[f] for f in FIELDS}
    for lang in ("german", "english"):
        answer[lang] = {k: label[lang][k] for k in LANG_FIELDS}
    return json.dumps(answer, ensure_ascii=False, separators=(",", ":"))


def build():
    pairs = read_jsonl(PAIRS_FILE)
    labels = read_jsonl(LABELS_FILE)
    cv_texts = {c["cv_id"]: c["cv_text"] for c in read_jsonl(CVS_FILE)}
    jobs = {j["refnr"]: j for j in read_jsonl(JOBS_FILE)}

    if len(labels) != len(pairs):
        fail(f"{len(pairs)} pairs but {len(labels)} labels")
    for p, lab in zip(pairs, labels):
        for key in ("pair_id", "split", "cv_id", "job_refnr"):
            if p[key] != lab[key]:
                fail(f"labels.jsonl is not in the order of pairs.jsonl at {p['pair_id']} ({key})")
        if p["cv_id"] not in cv_texts or p["job_refnr"] not in jobs:
            fail(f"{p['pair_id']}: CV text or job ad missing")
    bad_cvs = [cv_id for cv_id, text in cv_texts.items() if SEPARATOR in text]
    if bad_cvs:
        fail(f"the separator {SEPARATOR!r} is inside a CV text: {bad_cvs[:5]}")

    rows = {"train": [], "test": []}
    for p, lab in zip(pairs, labels):
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_text(cv_texts[p["cv_id"]], jobs[p["job_refnr"]])},
            {"role": "assistant", "content": answer_text(lab)},
        ]
        rows[p["split"]].append((p, {"messages": messages}))
    return rows


def write(rows):
    PROMPT_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROMPT_FILE.write_text(SYSTEM_PROMPT, encoding="utf-8")   # no newline at the end: used as it is
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for split, items in rows.items():
        with SPLIT_FILES[split].open("w", encoding="utf-8") as out:
            for _, line in items:
                out.write(json.dumps(line, ensure_ascii=False) + "\n")
        ID_FILES[split].write_text("".join(p["pair_id"] + "\n" for p, _ in items), encoding="utf-8")


# ---------------------------------------------------------------- checks (on the written files)

def check_answer(text, where):
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        fail(f"{where}: the assistant answer is not valid JSON ({e.msg})")
    if list(data) != FIELDS:
        fail(f"{where}: answer keys {list(data)} are not {FIELDS}")
    for lang in ("german", "english"):
        if not isinstance(data[lang], dict) or list(data[lang]) != LANG_FIELDS:
            fail(f"{where}: {lang} keys are not {LANG_FIELDS}")
        if not all(isinstance(data[lang][k], str) for k in ("needed", "cv_has")) \
                or not isinstance(data[lang]["ok"], bool):
            fail(f"{where}: {lang} has wrong types")
    score = data["score"]
    if isinstance(score, bool) or not isinstance(score, int) or not 0 <= score <= 100:
        fail(f"{where}: score {score!r}")
    if data["fit"] != ("good" if score >= 70 else "medium" if score >= 40 else "bad"):
        fail(f"{where}: fit {data['fit']!r} does not match score {score}")
    for key in ("matching_skills", "missing_skills"):
        if not isinstance(data[key], list) or not all(isinstance(s, str) for s in data[key]):
            fail(f"{where}: {key} is not a list of text")
    for key in ("experience", "tip"):
        if not isinstance(data[key], str) or not data[key].strip():
            fail(f"{where}: {key} is empty")
    if json.dumps(data, ensure_ascii=False, separators=(",", ":")) != text:
        fail(f"{where}: the answer is not compact JSON")


def check(rows):
    """Read the written files back and check them. Returns the lines per split."""
    if PROMPT_FILE.read_text(encoding="utf-8") != SYSTEM_PROMPT:
        fail("config/system_prompt.txt differs from the system message")
    cards = {c["cv_id"]: c for c in read_jsonl(CARDS_FILE)}
    lines, cvs_in = {}, {}
    for split, path in SPLIT_FILES.items():
        lines[split] = read_jsonl(path)
        ids = ID_FILES[split].read_text(encoding="utf-8").split()
        if len(lines[split]) != EXPECTED[split] or len(ids) != EXPECTED[split]:
            fail(f"{split}: {len(lines[split])} lines and {len(ids)} ids, expected {EXPECTED[split]}")
        if ids != [p["pair_id"] for p, _ in rows[split]]:
            fail(f"{split}: the id file is not in the order of the lines")
        cvs_in[split] = set()
        for n, (line, (pair, _)) in enumerate(zip(lines[split], rows[split]), 1):
            where = f"{path.name} line {n}"
            if list(line) != ["messages"]:
                fail(f"{where}: keys {list(line)}, expected only 'messages'")
            messages = line["messages"]
            if [m.get("role") for m in messages] != ["system", "user", "assistant"] \
                    or any(list(m) != ["role", "content"] for m in messages) \
                    or not all(isinstance(m["content"], str) for m in messages):
                fail(f"{where}: not exactly system, user, assistant with role + content")
            system, user, assistant = (m["content"] for m in messages)
            if system != SYSTEM_PROMPT:
                fail(f"{where}: the system message differs")
            if not user.startswith(f"Today: {TODAY}\n\nCV:\n") or SEPARATOR not in user:
                fail(f"{where}: the user message does not have the format")
            cv_part = user[len(f"Today: {TODAY}\n\nCV:\n"):user.index(SEPARATOR)]
            if "[NAME]" not in cv_part or cards[pair["cv_id"]]["name"] in user:
                fail(f"{where}: the CV is not anonymous")
            cvs_in[split].add(cv_part)
            check_answer(assistant, where)
    both = cvs_in["train"] & cvs_in["test"]
    if both:
        fail(f"{len(both)} CV texts are in both train and test")
    ids_in = {s: {p["cv_id"] for p, _ in rows[s]} for s in rows}
    if ids_in["train"] & ids_in["test"]:
        fail(f"{len(ids_in['train'] & ids_in['test'])} cv_ids are in both train and test")
    return lines, {s: len(cvs_in[s]) for s in cvs_in}


# ---------------------------------------------------------------- tokens

def count_tokens(lines):
    """Tokens per line with the model's chat template, as in training. Per split: totals and parts."""
    import os
    os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(TOKENIZER)
    counts = {}
    for split, items in lines.items():
        chats = [tok.apply_chat_template(line["messages"], tokenize=False) for line in items]
        total = [len(ids) for ids in tok(chats, add_special_tokens=False)["input_ids"]]
        parts = {}
        for i, role in enumerate(("system", "user", "assistant")):
            texts = [line["messages"][i]["content"] for line in items]
            parts[role] = [len(ids) for ids in tok(texts, add_special_tokens=False)["input_ids"]]
        counts[split] = {"total": total, **parts}
    counts["all"] = {k: counts["train"][k] + counts["test"][k] for k in counts["train"]}
    return counts


def p95(values):
    """95th percentile, nearest rank: 95% of the values are at or below it."""
    ordered = sorted(values)
    return ordered[math.ceil(0.95 * len(ordered)) - 1]


def token_table(counts):
    head = (["| | lines | median | 95% | max | "
             + " | ".join(f"over {n:,}" for n in TOKEN_LIMITS) + " |",
             "|---|---|---|---|---|" + "---|" * len(TOKEN_LIMITS)])
    rows = []
    for split in ("train", "test", "all"):
        v = counts[split]["total"]
        over = " | ".join(f"{sum(x > n for x in v):,}" for n in TOKEN_LIMITS)
        rows.append(f"| {split} | {len(v):,} | {statistics.median(v):,.0f} | {p95(v):,} | {max(v):,} | {over} |")
    return head + rows


def parts_table(counts):
    rows = ["| part (all lines) | median | 95% | max |", "|---|---|---|---|"]
    for role in ("system", "user", "assistant"):
        v = counts["all"][role]
        rows.append(f"| {role} | {statistics.median(v):,.0f} | {p95(v):,} | {max(v):,} |")
    return rows


# ---------------------------------------------------------------- zip + report

def make_zip():
    with zipfile.ZipFile(ZIP_FILE, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for path in (SPLIT_FILES["train"], SPLIT_FILES["test"], PROMPT_FILE):
            info = zipfile.ZipInfo(path.name, date_time=ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, path.read_bytes())
    with zipfile.ZipFile(ZIP_FILE) as z:
        if z.testzip() is not None:
            fail("the zip is broken")
        return [(i.filename, i.file_size) for i in z.infolist()]


def report(rows, cv_counts, counts, zip_list):
    fits = {s: {f: sum(json.loads(l["messages"][2]["content"])["fit"] == f for l in ls)
                for f in ("good", "medium", "bad")} for s, ls in
            {s: [line for _, line in rows[s]] for s in rows}.items()}
    mb = lambda n: f"{n / 1_000_000:.1f} MB" if n >= 100_000 else f"{n:,} bytes"
    out = [
        "# Training data report", "",
        "Built by `scripts/make_train_data.py`. Rules: `doc/09_training_data.md`.", "",
        "| file | lines | CVs | good | medium | bad |", "|---|---|---|---|---|---|",
        *[f"| {s}.jsonl | {len(rows[s]):,} | {cv_counts[s]:,} | {fits[s]['good']:,} | "
          f"{fits[s]['medium']:,} | {fits[s]['bad']:,} |" for s in ("train", "test")],
        "",
        "All checks passed: 3 messages per line, the same system message in every line (= "
        "`config/system_prompt.txt`), every assistant answer valid compact JSON with the keys in "
        "order, fit matching score, no card field, no CV in both files.",
        "",
        f"## Tokens per line ({TOKENIZER} tokenizer, with its chat template)", "",
        *token_table(counts), "",
        *parts_table(counts), "",
        f"## Zip: `{ZIP_FILE.relative_to(ROOT)}` ({mb(ZIP_FILE.stat().st_size)})", "",
        *[f"- `{name}` ({mb(size)})" for name, size in zip_list], "",
    ]
    REPORT_FILE.write_text("\n".join(out), encoding="utf-8")
    return out


def main():
    rows = build()
    write(rows)
    lines, cv_counts = check(rows)
    zip_list = make_zip()
    counts = count_tokens(lines)
    print("\n".join(report(rows, cv_counts, counts, zip_list)))


if __name__ == "__main__":
    main()
