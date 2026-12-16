#!/usr/bin/env python3
"""New-style test (doc/12_new_style_test.md), part 4: teacher labels for the 150 new pairs.

scripts/teacher_labels.py runs unchanged (claude-opus-5-5, effort medium, the same prompt, checks,
retry and refusal fallback); only its file paths point to data/ood/. The personas take the place of
the cards in its fairness check (they have the same fields: background, degree, experience_years).

    .venv/bin/python scripts/ood_teacher.py --estimate     # no cost: count the input tokens, estimate the price
    .venv/bin/python scripts/ood_teacher.py --sample 10    # paid: 10 mixed pairs first
    .venv/bin/python scripts/ood_teacher.py                # paid: all pairs not labeled yet
    .venv/bin/python scripts/ood_teacher.py --report       # no API calls: rebuild the outputs
    .venv/bin/python scripts/ood_teacher.py --make-test    # data/ood/test/test.jsonl: prompts + teacher answers (step 9 format)

Writes data/ood/labels/ (labels.jsonl, labels_report.md, check_pairs.md, example_labels.md, progress.jsonl)
"""

import json
import os
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import teacher_labels as T  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OOD = ROOT / "data" / "ood"
T.PAIRS_FILE = OOD / "pairs" / "pairs.jsonl"
T.CVS_FILE = OOD / "cvs" / "cvs.jsonl"
T.CARDS_FILE = OOD / "cvs" / "personas.jsonl"     # fairness check only, never in a prompt
T.JOBS_FILE = OOD / "extracted" / "jobs_final.jsonl"
T.OUT_DIR = OOD / "labels"
T.PROGRESS_FILE = T.OUT_DIR / "progress.jsonl"
T.LABELS_FILE = T.OUT_DIR / "labels.jsonl"
T.REPORT_FILE = T.OUT_DIR / "labels_report.md"
T.CHECK_FILE = T.OUT_DIR / "check_pairs.md"
T.EXAMPLES_FILE = T.OUT_DIR / "example_labels.md"
STEP8_PROGRESS = ROOT / "data" / "labels" / "progress.jsonl"
TEST_DIR = OOD / "test"


def estimate():
    """Input tokens of every request counted by the API (free), output tokens from step 8, cache as in a run."""
    import anthropic
    T.load_env(T.ENV_FILE)
    client = anthropic.Anthropic(max_retries=5)
    pairs, cv_texts, jobs = T.load()
    system = [{"type": "text", "text": T.SYSTEM_PROMPT}]
    system_tokens = client.messages.count_tokens(
        model=T.MODEL, system=system, messages=[{"role": "user", "content": "x"}]).input_tokens - 1
    job_tokens, cv_tokens = {}, {}
    for refnr in sorted({p["job_refnr"] for p in pairs}):
        job_tokens[refnr] = client.messages.count_tokens(
            model=T.MODEL, messages=[{"role": "user", "content": T.job_block(jobs[refnr])}]).input_tokens
    for cv_id in sorted({p["cv_id"] for p in pairs}):
        cv_tokens[cv_id] = client.messages.count_tokens(
            model=T.MODEL, messages=[{"role": "user", "content": T.cv_block(cv_texts[cv_id])}]).input_tokens
    step8 = [json.loads(line)["usage"] for line in STEP8_PROGRESS.open(encoding="utf-8")]
    out_mean = statistics.mean(u["output"] for u in step8)
    p = T.PRICES[T.MODEL]
    seen, cost_low, cost_high = set(), 0.0, 0.0
    for pair in T.cache_order(pairs):
        job, cv = job_tokens[pair["job_refnr"]], cv_tokens[pair["cv_id"]]
        first = pair["job_refnr"] not in seen
        seen.add(pair["job_refnr"])
        base = system_tokens * p["cache_read"] + cv * p["input"]
        cost_low += (base + job * (p["cache_write"] if first else p["cache_read"]) + out_mean * p["output"]) / 1e6
        # high: no cache hits at all and 50% more thinking (longer, messier CVs)
        cost_high += ((system_tokens + job) * p["cache_write"] + cv * p["input"] + 1.5 * out_mean * p["output"]) / 1e6
    n = len(pairs)
    print(f"{n} pairs, {len(job_tokens)} jobs, {len(cv_tokens)} CVs (tokens counted by the API, {T.MODEL})")
    print(f"  system prompt {system_tokens} tokens; job text median {statistics.median(job_tokens.values()):.0f}, "
          f"CV text median {statistics.median(cv_tokens.values()):.0f} (max {max(cv_tokens.values())})")
    print(f"  output per pair (thinking + answer), step 8 mean: {out_mean:.0f} tokens")
    print(f"  estimate: ${cost_low:.2f} (cache as planned) to ${cost_high:.2f} (no cache, 1.5x thinking); "
          f"${cost_low / n:.4f}-${cost_high / n:.4f} per pair")


def make_test():
    """data/ood/test/test.jsonl: the prompt lines of ood_make_pairs.py + the teacher's answer (step 9 format)."""
    import make_train_data as TD
    prompts = T.read_jsonl(TEST_DIR / "prompts.jsonl")
    ids = (TEST_DIR / "test_ids.txt").read_text(encoding="utf-8").split()
    labels = {lab["pair_id"]: lab for lab in T.read_jsonl(T.LABELS_FILE)}
    missing = [pid for pid in ids if pid not in labels]
    if missing:
        sys.exit(f"{len(missing)} pairs have no teacher label yet, e.g. {missing[:5]}")
    with (TEST_DIR / "test.jsonl").open("w", encoding="utf-8") as f:
        for pid, row in zip(ids, prompts):
            line = {"messages": row["messages"] + [{"role": "assistant", "content": TD.answer_text(labels[pid])}]}
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
    print(f"Written: {(TEST_DIR / 'test.jsonl').relative_to(ROOT)} ({len(ids)} lines)")


if __name__ == "__main__":
    if "--estimate" in sys.argv:
        estimate()
    elif "--make-test" in sys.argv:
        make_test()
    else:
        T.main()
