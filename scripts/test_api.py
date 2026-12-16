#!/usr/bin/env python3
"""Test the app API (scripts/api_modal.py): 5 test pairs against the teacher, cold start, time and cost.

Reads   data/train/test.jsonl, test_ids.txt     the pairs and the teacher's answers (never used in training)
        data/eval/answers_trained.jsonl         step 11's answers (A100), to check the prompt and the answer
        .env or the environment                 CV_JOB_API_KEY (and CV_JOB_API_URL if --url is not given)
Writes  data/api/test_results.json, data/api/test_report.md     (--cold-only: data/api/cold_starts.jsonl)
        with --label eu: test_results_eu.json, test_report_eu.md

    .venv/bin/python scripts/test_api.py --url https://...modal.run    # full test
    .venv/bin/python scripts/test_api.py --url https://...modal.run --cold-only
    .venv/bin/python scripts/test_api.py --url https://...modal.run --label eu --price-factor 1.15   # EU region

The full test, in this order:
 1. /health, a missing key, a wrong key, too long input: answered by the front, the GPU stays asleep
 2. the first /match: the cold start if the model was asleep
 3. the 5 pairs one at a time (warm), then the 5 at the same time
 4. a long input (4,000-7,500 tokens): an answer with a warning
 5. the answers against the teacher and against step 11; time and cost per answer

Standard library only. No CV text is printed. Run it while the model is asleep (a fresh `modal serve`,
or 5 minutes after the last request) to measure the cold start. Rules: doc/13_api.md.
"""

import argparse
import json
import os
import random
import statistics
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEST_FILE = ROOT / "data" / "train" / "test.jsonl"
TEST_IDS = ROOT / "data" / "train" / "test_ids.txt"
EVAL_FILE = ROOT / "data" / "eval" / "answers_trained.jsonl"
OUT_DIR = ROOT / "data" / "api"
ENV_FILE = ROOT / ".env"

SEED = 3407
PICK = {"good": 2, "medium": 2, "bad": 1}   # 5 test pairs, by the teacher's fit
CLIENT_TIMEOUT_S = 300                      # a cold start takes 2-4 minutes
IDLE_S = 300                                # the API sleeps after 5 minutes without requests
# USD per second: modal billing rates, 2026-12-16 (L4 $0.74/h, CPU $0.0473/core/h, memory $0.008/GiB/h).
# Modal bills CPU and memory on the higher of the request and the use: requests from api_modal.py.
GPU_CONTAINER_S = (0.74 + 2 * 0.0473 + 8 * 0.008) / 3600   # L4 + 2 cores + 8 GiB
FRONT_CONTAINER_S = (0.25 * 0.0473 + 1 * 0.008) / 3600     # 0.25 core + 1 GiB
NORM = str.maketrans("", "", " -_.")


# ---------------------------------------------------------------- HTTP

def load_env():
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            name, sep, value = line.partition("=")
            if sep and name.strip() and name.strip() not in os.environ:
                os.environ[name.strip()] = value.strip()


def call(url, path, body=None, key=None, method=None):
    """→ (status, JSON body or None, headers, seconds); status 0 if no answer in CLIENT_TIMEOUT_S.
    Follows Modal's 303 redirect for long requests."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url.rstrip("/") + path, data=data, method=method or ("POST" if data else "GET"))
    req.add_header("Content-Type", "application/json")
    if key is not None:
        req.add_header("Authorization", f"Bearer {key}")
    start = time.time()
    try:
        with urllib.request.urlopen(req, timeout=CLIENT_TIMEOUT_S) as resp:
            status, raw, headers = resp.status, resp.read(), dict(resp.headers)
    except urllib.error.HTTPError as error:
        status, raw, headers = error.code, error.read(), dict(error.headers)
    except (TimeoutError, urllib.error.URLError) as error:
        if not isinstance(error, TimeoutError) and not isinstance(error.reason, TimeoutError):
            raise
        status, raw, headers = 0, b"", {}
    seconds = time.time() - start
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        parsed = None
    return status, parsed, {k.lower(): v for k, v in headers.items()}, seconds


# ---------------------------------------------------------------- data

def read_jsonl(path):
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def pairs():
    """pair_id → {cv_text, job_title, job_description, teacher, eval}."""
    ids = TEST_IDS.read_text().split()
    evals = {r["pair_id"]: r for r in read_jsonl(EVAL_FILE)} if EVAL_FILE.exists() else {}
    out = {}
    for pid, row in zip(ids, read_jsonl(TEST_FILE)):
        user = row["messages"][1]["content"]
        head, job = user.split("\n\nJob:\n", 1)
        title, description = job.split("\n", 1)
        out[pid] = {"cv_text": head.split("\n\nCV:\n", 1)[1], "job_title": title, "job_description": description,
                    "teacher": json.loads(row["messages"][2]["content"]), "eval": evals.get(pid)}
    return out


def pick(all_pairs):
    rng = random.Random(SEED)
    chosen = []
    for fit, n in PICK.items():
        ids = sorted(pid for pid, p in all_pairs.items() if p["teacher"]["fit"] == fit)
        chosen += rng.sample(ids, n)
    return chosen


def request_body(p):
    return {k: p[k] for k in ("cv_text", "job_title", "job_description")}


# ---------------------------------------------------------------- compare

def norm(skill):
    return str(skill).lower().translate(NORM)


def f1(pred, gold):
    p, g = {norm(s) for s in pred}, {norm(s) for s in gold}
    if not p and not g:
        return 1.0
    tp = len(p & g)
    return 2 * tp / (len(p) + len(g))


def compare(pid, p, status, body, headers):
    t = p["teacher"]
    row = {"pair_id": pid, "status": status, "teacher_score": t["score"], "teacher_fit": t["fit"]}
    if status != 200:
        return {**row, "error": (body or {}).get("error")}
    row.update(score=body["score"], fit=body["fit"], score_diff=body["score"] - t["score"],
               fit_same=body["fit"] == t["fit"],
               matching_f1=round(f1(body["matching_skills"], t["matching_skills"]), 2),
               missing_f1=round(f1(body["missing_skills"], t["missing_skills"]), 2),
               german_ok_same=body["german"]["ok"] == t["german"]["ok"],
               english_ok_same=body["english"]["ok"] == t["english"]["ok"],
               keys_in_order=list(body)[:8] == list(t),
               prompt_tokens=int(headers.get("x-prompt-tokens", 0)),
               output_tokens=int(headers.get("x-output-tokens", 0)),
               attempts=int(headers.get("x-attempts", 0)))
    if p["eval"]:
        e = p["eval"]
        row.update(prompt_same_as_step11=headers.get("x-prompt-sha256") == e["prompt_sha256"],
                   answer_same_as_step11=json.dumps(body, ensure_ascii=False, separators=(",", ":")) == e["answer"],
                   step11_score=json.loads(e["answer"])["score"])
    return row


# ---------------------------------------------------------------- the test

def check(results, name, ok, detail=""):
    results["checks"].append({"check": name, "ok": bool(ok), "detail": detail})
    print(f"  [{'OK ' if ok else 'FAIL'}] {name}{': ' + detail if detail else ''}", flush=True)


def run_full(url, key, price_factor=1.0):
    all_pairs = pairs()
    chosen = pick(all_pairs)
    results = {"url": url, "started": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "pairs": chosen, "checks": [], "price_factor": price_factor}

    print("1. Front only (the GPU must stay asleep)")
    status, body, _, s = call(url, "/health")
    check(results, "GET /health", status == 200 and body.get("status") == "ok", f"{status} in {s:.1f} s")
    results["health"] = body
    sample = request_body(all_pairs[chosen[0]])
    status, body, _, s = call(url, "/match", sample)
    check(results, "no key → 401", status == 401, f"{status} in {s:.1f} s")
    status, body, _, s = call(url, "/match", sample, key="wrong-" + key[:4])
    check(results, "wrong key → 401", status == 401, f"{status} in {s:.1f} s")
    status, body, _, s = call(url, "/match", {"cv_text": "x"}, key=key)
    check(results, "missing fields → 422", status == 422, f"{status} in {s:.1f} s")
    longest = max(all_pairs, key=lambda pid: (all_pairs[pid]["eval"] or {}).get("prompt_tokens", 0))
    lp = all_pairs[longest]
    too_long = {"cv_text": "\n\n".join([lp["cv_text"]] * 4), "job_title": lp["job_title"],
                "job_description": "\n\n".join([lp["job_description"]] * 4)}
    status, body, headers, s = call(url, "/match", too_long, key=key)
    results["too_long"] = {"status": status, "body": body, "seconds": round(s, 2)}
    check(results, "over 7,500 tokens → 413 'Please shorten...', fast (no GPU)",
          status == 413 and "shorten" in (body or {}).get("error", "") and s < 30,
          f"{status}, {(body or {}).get('prompt_tokens')} tokens, {s:.1f} s")
    status, body, _, s = call(url, "/warmup", {})
    check(results, "/warmup without key → 401", status == 401, f"{status} in {s:.1f} s")

    print("2. First /match (cold start if the model was asleep)")
    first = chosen[0]
    status, body, headers, s = call(url, "/match", request_body(all_pairs[first]), key=key)
    lost = status == 0   # the answer of a long request can get lost on the way (seen once): ask again
    if lost:
        print(f"  no answer after {s:.0f} s: asking again", flush=True)
        status, body, headers, s2 = call(url, "/match", request_body(all_pairs[first]), key=key)
        s += s2
    results["first"] = {"pair_id": first, "status": status, "seconds": round(s, 1), "lost_and_retried": lost,
                        "model_load_seconds": float(headers.get("x-model-load-seconds", 0)),
                        "model_seconds": float(headers.get("x-model-seconds", 0)), "answer": body}
    check(results, "first answer", status == 200, f"{s:.1f} s in all; model load "
          f"{headers.get('x-model-load-seconds')} s; answer {headers.get('x-model-seconds')} s")

    print("3. Warm: the 5 pairs one at a time, then all 5 at once")
    rows, bodies = [], {}
    for pid in chosen:
        status, body, headers, s = call(url, "/match", request_body(all_pairs[pid]), key=key)
        bodies[pid] = body
        row = compare(pid, all_pairs[pid], status, body, headers)
        row.update(seconds=round(s, 2), model_seconds=float(headers.get("x-model-seconds", 0)))
        rows.append(row)
        print(f"  {pid}: {status} in {s:.2f} s; score {row.get('score')} (teacher {row['teacher_score']}), "
              f"fit {row.get('fit')} (teacher {row['teacher_fit']})", flush=True)
    results["warm"] = rows
    check(results, "cold and warm answer of the same pair word for word the same (greedy)",
          results["first"]["answer"] == bodies[first])

    start = time.time()
    with ThreadPoolExecutor(len(chosen)) as pool:
        outs = list(pool.map(lambda pid: call(url, "/match", request_body(all_pairs[pid]), key=key), chosen))
    wall = time.time() - start
    results["parallel"] = {"wall_seconds": round(wall, 2), "requests": len(chosen),
                           "seconds": [round(o[3], 2) for o in outs], "status": [o[0] for o in outs],
                           "same_answer_as_one_at_a_time": sum(o[1] == bodies[pid] for pid, o in zip(chosen, outs))}
    check(results, f"{len(chosen)} at the same time", all(o[0] == 200 for o in outs),
          f"{wall:.1f} s for all, {wall / len(chosen):.2f} s per answer; one at a time: "
          f"{sum(r['seconds'] for r in rows):.1f} s; same answer as one at a time: "
          f"{results['parallel']['same_answer_as_one_at_a_time']} of {len(chosen)}")

    print("4. Long input (4,000-7,500 tokens)")
    long_body = {"cv_text": "\n\n".join([lp["cv_text"]] * 2), "job_title": lp["job_title"],
                 "job_description": "\n\n".join([lp["job_description"]] * 2)}
    status, body, headers, s = call(url, "/match", long_body, key=key)
    n = int(headers.get("x-prompt-tokens", 0))
    results["long"] = {"status": status, "prompt_tokens": n, "seconds": round(s, 2),
                       "warning": (body or {}).get("warning"), "score": (body or {}).get("score")}
    check(results, "long input → answer + warning", status == 200 and "warning" in (body or {})
          and 4000 < n <= 7500, f"{status}, {n} tokens, {s:.1f} s")

    print("5. Against the teacher and step 11")
    ok = [r for r in rows if r["status"] == 200]
    results["summary"] = {
        "answers": len(ok), "valid": sum(r["keys_in_order"] for r in ok),
        "mean_abs_score_diff": round(statistics.mean(abs(r["score_diff"]) for r in ok), 1) if ok else None,
        "fit_same": sum(r["fit_same"] for r in ok),
        "matching_f1": round(statistics.mean(r["matching_f1"] for r in ok), 2) if ok else None,
        "missing_f1": round(statistics.mean(r["missing_f1"] for r in ok), 2) if ok else None,
        "languages_same": sum(r["german_ok_same"] and r["english_ok_same"] for r in ok),
        "prompt_same_as_step11": sum(r.get("prompt_same_as_step11", False) for r in ok),
        "answer_same_as_step11": sum(r.get("answer_same_as_step11", False) for r in ok),
        "retries": sum(r["attempts"] > 1 for r in ok),
    }
    check(results, "prompt = step 11's prompt (SHA-256)", results["summary"]["prompt_same_as_step11"] == len(chosen),
          f"{results['summary']['prompt_same_as_step11']} of {len(chosen)}")
    results["cost"] = cost(results) if ok and results["parallel"]["status"].count(200) == len(chosen) else None
    return results


def cost(results):
    factor = results.get("price_factor", 1.0)   # Modal's region multiplier (doc 16: 1.15 for region="eu")
    gpu_s, front_s = GPU_CONTAINER_S * factor, FRONT_CONTAINER_S * factor
    warm = statistics.median(r["seconds"] for r in results["warm"] if r["status"] == 200)
    par = results["parallel"]["wall_seconds"] / results["parallel"]["requests"]
    cold = results["first"]["seconds"]
    lone = (cold + IDLE_S) * gpu_s + (cold + IDLE_S) * front_s
    return {"price_factor": factor, "gpu_container_per_hour": round(gpu_s * 3600, 3),
            "front_container_per_hour": round(front_s * 3600, 4),
            "warm_seconds_median": round(warm, 2), "parallel_seconds_per_answer": round(par, 2),
            "cold_seconds": cold,
            "per_answer_warm_one_at_a_time": round(warm * gpu_s, 5),
            "per_answer_warm_5_at_once": round(par * gpu_s, 5),
            "lone_request_after_sleep": round(lone, 4),
            "answers_per_hour_one_at_a_time": round(3600 / warm),
            "answers_per_hour_5_at_once": round(3600 / par)}


def report(results):
    s, c = results["summary"], results["cost"]
    if c is None:
        return "Not all answers came back: see the checks above and data/api/test_results.json."
    lines = [f"# API test ({results['started']})", "", f"URL: `{results['url']}`. Built by `scripts/test_api.py`.", "",
             "## Checks", ""]
    lines += [f"- {'OK' if x['ok'] else '**FAIL**'}: {x['check']}{' (' + x['detail'] + ')' if x['detail'] else ''}"
              for x in results["checks"]]
    lines += ["", "## 5 test pairs against the teacher (warm, one at a time)", "",
              "| pair | teacher | API | diff | fit same | matching F1 | missing F1 | languages same | = step 11 | tokens in / out | time |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in results["warm"]:
        if r["status"] != 200:
            lines.append(f"| {r['pair_id']} | {r['teacher_score']} {r['teacher_fit']} | error {r['status']} | | | | | | | | |")
            continue
        lines.append(f"| {r['pair_id']} | {r['teacher_score']} {r['teacher_fit']} | {r['score']} {r['fit']} | "
                     f"{r['score_diff']:+d} | {'yes' if r['fit_same'] else 'no'} | {r['matching_f1']:.2f} | "
                     f"{r['missing_f1']:.2f} | {'yes' if r['german_ok_same'] and r['english_ok_same'] else 'no'} | "
                     f"{'yes' if r.get('answer_same_as_step11') else 'no'} | {r['prompt_tokens']} / {r['output_tokens']} | "
                     f"{r['seconds']:.2f} s |")
    lines += ["", f"Mean score difference {s['mean_abs_score_diff']}; fit same {s['fit_same']} of {s['answers']}; "
              f"skills F1 {s['matching_f1']} (matching), {s['missing_f1']} (missing); languages same {s['languages_same']} "
              f"of {s['answers']}; prompt = step 11 {s['prompt_same_as_step11']} of {s['answers']}; word-for-word "
              f"the answer of step 11 (A100) {s['answer_same_as_step11']} of {s['answers']}; retries {s['retries']}.", "",
              "## Time", "",
              "| | seconds |", "|---|---|",
              f"| first request (cold start + answer) | {results['first']['seconds']:.1f} |",
              f"| of which the model container loading | {results['first']['model_load_seconds']:.1f} |",
              f"| warm answer, one at a time (median) | {c['warm_seconds_median']:.2f} |",
              f"| warm, 5 at the same time: all 5 | {results['parallel']['wall_seconds']:.2f} |",
              f"| long input ({results['long']['prompt_tokens']} tokens) | {results['long']['seconds']:.2f} |",
              f"| too long input, rejected (GPU asleep) | {results['too_long']['seconds']:.2f} |", "",
              "## Cost", "",
              f"GPU container ${c['gpu_container_per_hour']:.3f} per hour (L4 + 2 CPU cores + 8 GiB), front "
              f"${c['front_container_per_hour']:.4f} per hour. Asleep: $0.", "",
              "| | per answer |", "|---|---|",
              f"| warm, one at a time | ${c['per_answer_warm_one_at_a_time']:.5f} |",
              f"| warm, 5 at the same time | ${c['per_answer_warm_5_at_once']:.5f} |",
              f"| one lone request (cold start + answer + 5 min until sleep) | ${c['lone_request_after_sleep']:.4f} |", "",
              f"Busy: about {c['answers_per_hour_one_at_a_time']:,} answers per hour one at a time, "
              f"{c['answers_per_hour_5_at_once']:,} with 5 at the same time.", ""]
    return "\n".join(lines)


def run_cold(url, key):
    all_pairs = pairs()
    pid = pick(all_pairs)[0]
    status, body, headers, s = call(url, "/match", request_body(all_pairs[pid]), key=key)
    row = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "url": url, "status": status,
           "seconds": round(s, 1), "model_load_seconds": float(headers.get("x-model-load-seconds", 0)),
           "model_seconds": float(headers.get("x-model-seconds", 0))}
    print(json.dumps(row))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with (OUT_DIR / "cold_starts.jsonl").open("a") as f:
        f.write(json.dumps(row) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", help="the API URL (default: CV_JOB_API_URL)")
    parser.add_argument("--cold-only", action="store_true", help="one request, to time a cold start")
    parser.add_argument("--label", help="suffix of the output files: --label eu writes test_results_eu.json")
    parser.add_argument("--price-factor", type=float, default=1.0,
                        help="Modal's region multiplier for the cost (1.15 for region='eu')")
    args = parser.parse_args()
    load_env()
    url, key = args.url or os.environ.get("CV_JOB_API_URL"), os.environ.get("CV_JOB_API_KEY")
    if not url or not key:
        raise SystemExit("Give --url (or CV_JOB_API_URL) and put CV_JOB_API_KEY in .env")
    if args.cold_only:
        return run_cold(url, key)
    results = run_full(url, key, args.price_factor)
    suffix = f"_{args.label}" if args.label else ""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"test_results{suffix}.json").write_text(json.dumps(results, indent=2, ensure_ascii=False))
    text = report(results)
    (OUT_DIR / f"test_report{suffix}.md").write_text(text)
    print("\n" + text)


if __name__ == "__main__":
    main()
