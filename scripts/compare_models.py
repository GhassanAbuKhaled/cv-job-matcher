#!/usr/bin/env python3
"""Run the same random job ads through two models and show how often they agree, field by field.

Uses the prompt, schema and checks of extract_jobs.py, so the answers are the same kind as in
the real extraction.

Reads   data/clean/jobs_clean.jsonl
Writes  data/extracted/compare/<model>.jsonl       answers per model (reused when run again)
        data/extracted/compare/compare_models.md   agreement per field and every disagreement

    .venv/bin/python scripts/compare_models.py              # 50 ads: claude-haiku-5-5 vs claude-sonnet-5-5
    .venv/bin/python scripts/compare_models.py --ads 20 --seed 7
"""

import argparse
import json
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

import anthropic

from extract_jobs import (CLEAN_FILE, ENV_FILE, LIST_FIELDS, NEW_FIELDS, OUT_DIR, ROOT, BadAnswer, Fatal, cost,
                          extract_one, input_hash, load_env, words)

MODELS = ["claude-haiku-5-5", "claude-sonnet-5-5"]
COMPARE_DIR = OUT_DIR / "compare"
REPORT = COMPARE_DIR / "compare_models.md"


def short(model):
    return model.removeprefix("claude-")


def load_cache(model, sample):
    """Answers from earlier runs for this model: refnr -> record (same prompt and ad text only)."""
    path = COMPARE_DIR / f"{model}.jsonl"
    hashes = {ad["refnr"]: input_hash(ad) for ad in sample}
    cache = {}
    if path.exists():
        for line in path.open(encoding="utf-8"):
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if hashes.get(record.get("refnr")) == record.get("input_hash"):
                cache[record["refnr"]] = record
    return cache


def run_model(client, model, sample, workers):
    """Answers of one model for all sample ads. Returns (refnr -> record, failures)."""
    cache = load_cache(model, sample)
    todo = [ad for ad in sample if ad["refnr"] not in cache]
    print(f"{model}: {len(cache)} answers from an earlier run, {len(todo)} to do", flush=True)
    failures = {}
    with (COMPARE_DIR / f"{model}.jsonl").open("a", encoding="utf-8") as out, \
            ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(extract_one, client, ad, model): ad for ad in todo}
        for n, future in enumerate(as_completed(futures), 1):
            ad = futures[future]
            try:
                record = {"refnr": ad["refnr"], "input_hash": input_hash(ad), **future.result()}
            except Fatal as e:
                pool.shutdown(wait=True, cancel_futures=True)
                sys.exit(f"STOPPED: {e}")
            except (BadAnswer, anthropic.APIError) as e:
                failures[ad["refnr"]] = str(e)
                print(f"  [{n}/{len(todo)}] {ad['refnr']} FAILED: {e}", flush=True)
                continue
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
            out.flush()
            cache[ad["refnr"]] = record
            print(f"  [{n}/{len(todo)}] {ad['refnr']} done", flush=True)
    return cache, failures


def same(field, a, b):
    if field in LIST_FIELDS:
        return {s.lower() for s in a} == {s.lower() for s in b}
    if field == "german_text":
        return words(a) == words(b)
    return a == b


def overlap(a, b):
    """Jaccard similarity of two skill lists: shared skills / all skills (1.0 if both empty)."""
    a, b = {s.lower() for s in a}, {s.lower() for s in b}
    return len(a & b) / len(a | b) if a | b else 1.0


def describe(field, a, b, m1, m2):
    if field in LIST_FIELDS:
        la, lb = {s.lower() for s in a}, {s.lower() for s in b}
        only_a = [s for s in a if s.lower() not in lb]
        only_b = [s for s in b if s.lower() not in la]
        return (f"only {short(m1)}: {', '.join(only_a) or '-'}  |  "
                f"only {short(m2)}: {', '.join(only_b) or '-'}")
    return f"{short(m1)}: {json.dumps(a, ensure_ascii=False)}  |  {short(m2)}: {json.dumps(b, ensure_ascii=False)}"


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--ads", type=int, default=50, help="number of random ads (default 50)")
    parser.add_argument("--seed", type=int, default=42, help="random seed: same seed, same ads (default 42)")
    parser.add_argument("--workers", type=int, default=4, help="parallel requests per model (default 4)")
    args = parser.parse_args()

    load_env(ENV_FILE)
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit(f"No ANTHROPIC_API_KEY. Put this line into {ENV_FILE}:\nANTHROPIC_API_KEY=sk-ant-...")

    ads = [json.loads(line) for line in CLEAN_FILE.open(encoding="utf-8") if line.strip()]
    order = {ad["refnr"]: i for i, ad in enumerate(ads)}
    sample = sorted(random.Random(args.seed).sample(ads, args.ads), key=lambda ad: order[ad["refnr"]])
    COMPARE_DIR.mkdir(parents=True, exist_ok=True)

    client = anthropic.Anthropic(max_retries=5, timeout=300)
    answers, failures = {}, {}
    for model in MODELS:
        answers[model], failures[model] = run_model(client, model, sample, args.workers)

    m1, m2 = MODELS
    lines = [f"# {m1} vs {m2}", "",
             f"{args.ads} random ads from `{CLEAN_FILE.relative_to(ROOT)}` (seed {args.seed}), "
             f"same prompt and checks as `scripts/extract_jobs.py`.", ""]

    # ads to compare: both answered, and both answers come from the model that was asked
    both, skipped = [], []
    for ad in sample:
        a, b = answers[m1].get(ad["refnr"]), answers[m2].get(ad["refnr"])
        if not a or not b:
            why = "; ".join(f"{short(m)} failed: {failures[m][ad['refnr']]}"
                            for m in MODELS if ad["refnr"] in failures[m])
            skipped.append((ad, why or "no answer"))
        elif a["model"] != m1 or b["model"] != m2:
            skipped.append((ad, f"refusal fallback: answered by {a['model']} / {b['model']}"))
        else:
            both.append((ad, a["result"], b["result"]))
    n = len(both)

    lines += [f"## Agreement per field ({n} ads with an answer from both models)", "",
              "| Field | Same answer | % | Average skill overlap |", "|---|---|---|---|"]
    for field in NEW_FIELDS:
        agree = sum(same(field, a[field], b[field]) for _, a, b in both)
        extra = ""
        if field in LIST_FIELDS and n:
            extra = f"{100 * sum(overlap(a[field], b[field]) for _, a, b in both) / n:.0f}%"
        lines.append(f"| {field} | {agree}/{n} | {100 * agree / n:.0f}% | {extra} |" if n else f"| {field} | - | - | |")
    lines += ["", "Lists count as the same when they hold the same skills (order and capitalization "
              "ignored). Skill overlap = shared skills / all skills named by either model. "
              "`german_text` counts as the same when the words are the same (punctuation ignored).", ""]

    blocks = []
    for ad, a, b in both:
        diffs = [f for f in NEW_FIELDS if not same(f, a[f], b[f])]
        if diffs:
            blocks += [f"### {ad['title']}",
                       f"{ad['employer']}, {ad['city']} · `{ad['refnr']}` · {ad['url']}", ""]
            blocks += [f"- **{f}**: {describe(f, a[f], b[f], m1, m2)}" for f in diffs]
            blocks.append("")
    disagree = sum(1 for line in blocks if line.startswith("### "))
    lines += ["## Ads where the models disagree", "",
              f"{disagree} of {n} ads differ in at least one field.", ""] + blocks

    if skipped:
        lines += ["## Ads not compared", ""]
        lines += [f"- `{ad['refnr']}` {ad['title']}: {why}" for ad, why in skipped]
        lines.append("")

    lines += ["## Cost", "", "| Model | Ads | Cost | Per ad | Estimate for all "
              f"{len(ads)} ads |", "|---|---|---|---|---|"]
    for model in MODELS:
        recs = [r for r in answers[model].values()]
        total = sum(cost(r["usage"], model) for r in recs)
        per_ad = total / len(recs) if recs else 0
        lines.append(f"| {model} | {len(recs)} | ${total:.4f} | ${per_ad:.5f} | ${per_ad * len(ads):.2f} |")
    lines.append("")

    report = "\n".join(lines)
    REPORT.write_text(report, encoding="utf-8")
    print("\n" + report)
    print(f"Saved to {REPORT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
