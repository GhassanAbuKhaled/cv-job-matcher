#!/usr/bin/env python3
"""New-style test (doc/12_new_style_test.md), part 3: 30 new CVs x 5 new jobs = 150 pairs, and the exam file.

The rules of step 7 (scripts/make_pairs.py) make the guess `expected_fit`: the job's field from its
title / skills, the field relation, the skill match, and the same good / medium / bad rules and job
balancing. The new CVs have no card, so the CV's skills are found in the CV text: every skill name of
the new job ads (and its aliases in config/skill_aliases.txt) that the text names. The field, level,
years and German level come from the persona. expected_fit is only for checking; no model sees it.

Reads   data/ood/cvs/personas.jsonl, data/ood/cvs/cvs.jsonl, data/ood/extracted/jobs_final.jsonl
Writes  data/ood/pairs/pairs.jsonl        150 pairs, the fields of step 7
        data/ood/pairs/cv_skills.jsonl    the skills found in each CV text
        data/ood/pairs/pairs_report.md    counts and token lengths (also printed)
        data/ood/test/prompts.jsonl       one line per pair: {"messages": [system, user]} as in step 9
        data/ood/test/test_ids.txt        the pair_id of each line

    .venv/bin/python scripts/ood_make_pairs.py      # no API calls
"""

import json
import random
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_pairs as MP        # noqa: E402  the rules of step 7
import make_train_data as TD   # noqa: E402  the prompt of step 9
import merge_skills as MS      # noqa: E402  the alias file of step 4

ROOT = Path(__file__).resolve().parent.parent
OOD = ROOT / "data" / "ood"
PERSONA_FILE = OOD / "cvs" / "personas.jsonl"
CVS_FILE = OOD / "cvs" / "cvs.jsonl"
JOBS_FILE = OOD / "extracted" / "jobs_final.jsonl"
OUT_DIR = OOD / "pairs"
PAIRS_FILE = OUT_DIR / "pairs.jsonl"
SKILLS_FILE = OUT_DIR / "cv_skills.jsonl"
REPORT_FILE = OUT_DIR / "pairs_report.md"
TEST_DIR = OOD / "test"
PROMPTS_FILE = TEST_DIR / "prompts.jsonl"
IDS_FILE = TEST_DIR / "test_ids.txt"
OLD_TEST = ROOT / "data" / "train" / "test.jsonl"

MAX_USES = 4             # 150 pairs on 61 jobs: about 2.5 uses per job, at most 4
CASE_SENSITIVE = {"go", "r", "c", "flow", "express", "spring", "swift", "rust", "dart", "ruby", "scala", "julia",
                  "elm", "nest", "next", "nuxt", "ember", "flask", "mcp", "sas", "vue", "qt", "ant", "make", "helm", "matrix"}
NOT_BEFORE = {"apache": r"(?!\s+[A-Z])"}   # "Apache" (the web server), not "Apache Spark" or "Apache Kafka"


def skill_regex(name):
    """A skill name in a CV text: words joined by spaces or hyphens, not part of a longer word or name
    ("Go" is not "Go-Live" or "Google", "C" is not "C#" or "C1", "R" is not "R$")."""
    parts = [re.escape(p) for p in re.split(r"[\s-]+", name.strip()) if p]
    flags = 0 if name.lower() in CASE_SENSITIVE or len(name) <= 2 else re.I
    return re.compile(r"(?<![\w.#+/-])" + r"[\s-]+".join(parts) + r"(?![\w#+&$]|-(?!\s))"
                      + NOT_BEFORE.get(name.lower(), ""), flags)


def found_skills(cv_text, vocab):
    """vocab: canonical name -> list of names to look for. Returns the canonical names found."""
    text = re.sub(r"[*_`\\]", "", cv_text)
    return sorted(name for name, forms in vocab.items() if any(rx.search(text) for rx in forms))


def build_vocab(jobs):
    aliases = MS.load_aliases(MS.ALIAS_FILE)  # alias key -> name
    by_name = {}
    for alias, name in aliases.items():
        by_name.setdefault(name.lower(), set()).add(alias)
    vocab = {}
    for job in jobs:
        for name in job["must_have_skills"] + job["nice_to_have_skills"] + job["methods"]:
            # aliases are stored in small letters: a short or case-sensitive alias ("go", "r") would match plain words
            aliases = {a for a in by_name.get(name.lower(), set()) if len(a) > 2 and a not in CASE_SENSITIVE}
            forms = {name} | aliases
            vocab.setdefault(name, set()).update(forms)
    for name in ("Agile", "Scrum", "Kanban"):  # methods count as everyday skills in step 7
        vocab.setdefault(name, {name})
    vocab["Agile"].update({"agil", "agile"})
    return {name: [skill_regex(f) for f in sorted(forms) if len(f) > 0] for name, forms in vocab.items()}


def count_prompt_tokens(rows):
    """Tokens of system + user with the chat template and the empty thinking block: what vLLM gets."""
    import os
    os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(TD.TOKENIZER)
    prompts = [tok.apply_chat_template(r["messages"][:2], tokenize=False, add_generation_prompt=True,
                                       enable_thinking=False) for r in rows]
    return [len(ids) for ids in tok(prompts, add_special_tokens=False)["input_ids"]]


def stats(values):
    v = sorted(values)
    return {"n": len(v), "min": v[0], "median": int(statistics.median(v)),
            "p95": v[min(len(v) - 1, int(0.95 * len(v)))], "max": v[-1],
            "over_3114": sum(x > 3114 for x in v), "over_3584": sum(x > 3584 for x in v),
            "over_4096": sum(x > 4096 for x in v)}


def main():
    personas = MP.read_jsonl(PERSONA_FILE)
    cvs = {c["cv_id"]: c for c in MP.read_jsonl(CVS_FILE)}
    missing = [p["cv_id"] for p in personas if p["cv_id"] not in cvs]
    failing = [c["cv_id"] for c in cvs.values() if c["problems"]]
    if missing or failing:
        sys.exit(f"CVs missing: {missing}; CVs with problems: {failing}. Run scripts/ood_make_cvs.py first.")
    jobs = MP.read_jsonl(JOBS_FILE)
    for i, job in enumerate(jobs):  # as MP.load()
        job["_i"] = i
        must = list(dict.fromkeys(job["must_have_skills"]))
        nice = [s for s in dict.fromkeys(job["nice_to_have_skills"]) if MP.norm(s) not in {MP.norm(m) for m in must}]
        job["_must"], job["_nice"] = must, nice
        job["_field"], job["_field_by"] = MP.job_field(job)
        job["_key"] = (job["title"].strip().lower(), job["employer"].strip().lower())

    vocab = build_vocab(jobs)
    cards = []
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with SKILLS_FILE.open("w", encoding="utf-8") as f:
        for p in personas:
            skills = found_skills(cvs[p["cv_id"]]["cv_text"], vocab)
            f.write(json.dumps({"cv_id": p["cv_id"], "skills_found": skills}, ensure_ascii=False) + "\n")
            cards.append({**p, "group": "career_changer" if p["career_changer"] else "regular",
                          "_have": {MP.norm(s) for s in skills}})

    MP.MAX_USES = MAX_USES
    MP.GERMAN_RANK["none"] = 0  # personas without German: every job that requires German is a German gap
    cands = MP.candidates(cards, jobs)
    picked = MP.Assigner(cards, jobs, cands, random.Random(MP.SEED)).run()
    split = {c["cv_id"]: "test" for c in cards}
    pairs = MP.make_pairs(cards, jobs, cands, picked, split)
    problems = MP.check(pairs, cards, jobs, split)
    with PAIRS_FILE.open("w", encoding="utf-8") as f:
        for pair in pairs:
            f.write(json.dumps(pair, ensure_ascii=False) + "\n")

    # the exam file: exactly the prompt of step 9 (system prompt + "Today / CV / Job")
    job_of = {j["refnr"]: j for j in jobs}
    rows = [{"messages": [{"role": "system", "content": TD.SYSTEM_PROMPT},
                          {"role": "user", "content": TD.user_text(cvs[p["cv_id"]]["cv_text"], job_of[p["job_refnr"]])}]}
            for p in pairs]
    if TD.SYSTEM_PROMPT != (ROOT / "config" / "system_prompt.txt").read_text(encoding="utf-8"):
        sys.exit("The system prompt differs from config/system_prompt.txt")
    TEST_DIR.mkdir(parents=True, exist_ok=True)
    PROMPTS_FILE.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    IDS_FILE.write_text("".join(p["pair_id"] + "\n" for p in pairs), encoding="utf-8")

    new_tokens = count_prompt_tokens(rows)
    old_rows = MP.read_jsonl(OLD_TEST)
    old_tokens = count_prompt_tokens(old_rows)
    for p, n in zip(pairs, new_tokens):
        p["_prompt_tokens"] = n
    lengths = {"new": stats(new_tokens), "step11": stats(old_tokens)}
    (TEST_DIR / "prompt_tokens.json").write_text(json.dumps(
        {"per_pair": {p["pair_id"]: n for p, n in zip(pairs, new_tokens)}, "stats": lengths}, indent=1))

    # report
    fits = Counter(p["expected_fit"] for p in pairs)
    uses = Counter(p["job_refnr"] for p in pairs)
    out = ["# New-style pairs: report", "",
           f"Made by `scripts/ood_make_pairs.py` with the rules of step 7. CVs: {len(cards)}, new job ads: {len(jobs)}.", "",
           f"- pairs: **{len(pairs)}**; checks: **{'all pass' if not problems else f'{len(problems)} problems'}**",
           f"- expected_fit: good {fits['good']}, medium {fits['medium']}, bad {fits['bad']} (plan 60 / 60 / 30)",
           f"- job ads used: {len(uses)} of {len(jobs)}; uses per job: max {max(uses.values())} (limit {MAX_USES})", ""]
    out += [f"  - {x}" for x in problems[:20]]
    by_cv = {}
    for p in pairs:
        by_cv.setdefault(p["cv_id"], Counter())[p["expected_fit"]] += 1
    shapes = Counter(f"{v['good']} good, {v['medium']} medium, {v['bad']} bad" for v in by_cv.values())
    out += ["CVs by their mix: " + "; ".join(f"{k}: {v}" for k, v in shapes.most_common()), "",
            "| CV | field | level | skills found in the CV | good | medium | bad |", "|---|---|---|---|---|---|---|"]
    for c in cards:
        v = by_cv[c["cv_id"]]
        out.append(f"| {c['cv_id']} | {c['field']} | {c['level']} | {len(c['_have'])} | {v['good']} | {v['medium']} | {v['bad']} |")
    jf = Counter(j["_field"] for j in jobs)
    out += ["", "Job fields (step 7 rules): " + ", ".join(f"{f} {jf[f]}" for f in MP.FIELDS + [MP.OTHER]), ""]
    out += ["## Prompt length (tokens, Qwen3.5-4B tokenizer, system + user with the chat template)", "",
            "| | pairs | min | median | 95% | max | over 3,114 (longest training line) | over 3,584 (4,096 − 512) | over 4,096 |",
            "|---|---|---|---|---|---|---|---|---|"]
    for name, s in (("step 11 test (600)", lengths["step11"]), ("new style (150)", lengths["new"])):
        out.append(f"| {name} | {s['n']} | {s['min']} | {s['median']} | {s['p95']} | {s['max']} | {s['over_3114']} | "
                   f"{s['over_3584']} | {s['over_4096']} |")
    out += ["", "The longest training line (step 9) has 3,114 tokens with the answer; step 11 ran vLLM with "
            "`max_model_len` 4,096, so a prompt can have at most 3,584 tokens next to 512 answer tokens."]
    words = [cvs[c["cv_id"]]["words"] for c in cards]
    out += ["", f"CV words: median {statistics.median(words):.0f}, max {max(words)} (step 6: median about 170, max 397)."]
    text = "\n".join(out) + "\n"
    REPORT_FILE.write_text(text, encoding="utf-8")
    print(text)
    print(f"Written: {PAIRS_FILE.relative_to(ROOT)}, {PROMPTS_FILE.relative_to(ROOT)}, {IDS_FILE.relative_to(ROOT)}")
    if problems:
        sys.exit(1)


if __name__ == "__main__":
    main()
