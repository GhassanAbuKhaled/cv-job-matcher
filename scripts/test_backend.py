#!/usr/bin/env python3
"""Test the Supabase Edge Function cv-match (the backend in front of the Modal API), locally or deployed.

Reads   data/train/test.jsonl, test_ids.txt     the test pairs and the teacher's answers (as test_api.py)
        .env or the environment                 SUPABASE_PUBLISHABLE_KEY if --apikey is not given
Writes  data/api/backend_test_<label>.json       statuses, codes, scores and times; no CV or job text

    .venv/bin/python scripts/test_backend.py --url http://127.0.0.1:54321/functions/v1/cv-match --apikey sb_publishable_... --local
    .venv/bin/python scripts/test_backend.py --url https://<ref>.supabase.co/functions/v1/cv-match --label deployed

In this order:
 1. warmup twice: the first wakes the GPU (or is skipped if one ran in the last 5 minutes), the second is skipped
 2. while the GPU loads: CORS (Pages origin, localhost, another site), no apikey, a bad action, missing fields,
    a too long CV and a too large body. None of these is counted or reaches Modal
 3. 2 test pairs (teacher: good and bad) against the teacher. "waking up" (503) is asked again, as the page will
 4. the rate limit: more checks until 429; with --used-before 0 exactly 5 answers, then 429 limit_ip

Locally (--local): the API gateway of `supabase start` (Kong) answers CORS preflights itself and sets
Access-Control-Allow-Origin: * on every answer, so the function's own CORS headers cannot be seen there. With
--local those header checks are shown as INFO and do not count; the refusal of another website (403) still counts.

Costs: up to 5 answers from the model (one cold start, about $0.10 with the 5 minutes awake). The checks count
against today's limits of this computer's IP (5) and of the whole demo (50): reset them after a test
(doc/14_backend.md). Rules: doc/14_backend.md.
"""

import argparse
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

from test_api import OUT_DIR, f1, load_env, pairs, pick, request_body

PAGES = "https://ghassanabukhaled.github.io"
LOCAL = "http://localhost:5173"
CLIENT_TIMEOUT_S = 170      # the function gives up after 140 s, Supabase at 150 s
WAKING_RETRIES = 4          # "waking up" (503): ask again after RETRY_WAIT_S, as the page should
RETRY_WAIT_S = 30
KEYS = ["score", "fit", "matching_skills", "missing_skills", "experience", "german", "english", "tip"]


def call(url, body=None, apikey=None, origin=PAGES, method="POST", raw=None):
    """→ (status, JSON body or None, headers (lower case), seconds). Status 0: no answer in time."""
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if apikey:
        req.add_header("apikey", apikey)
    if origin:
        req.add_header("Origin", origin)
    if method == "OPTIONS":
        req.add_header("Access-Control-Request-Method", "POST")
        req.add_header("Access-Control-Request-Headers", "apikey, content-type")
    start = time.time()
    try:
        with urllib.request.urlopen(req, timeout=CLIENT_TIMEOUT_S) as resp:
            status, text, headers = resp.status, resp.read(), dict(resp.headers)
    except urllib.error.HTTPError as error:
        status, text, headers = error.code, error.read(), dict(error.headers)
    except (TimeoutError, urllib.error.URLError) as error:
        if not isinstance(error, TimeoutError) and not isinstance(getattr(error, "reason", None), TimeoutError):
            raise
        status, text, headers = 0, b"", {}
    seconds = time.time() - start
    try:
        parsed = json.loads(text) if text else None
    except json.JSONDecodeError:
        parsed = None
    return status, parsed, {k.lower(): v for k, v in headers.items()}, seconds


def code(body):
    return (body or {}).get("error") if isinstance(body, dict) else None


def check(results, name, ok, detail=""):
    results["checks"].append({"check": name, "ok": bool(ok), "detail": detail})
    print(f"  [{'OK ' if ok else 'FAIL'}] {name}{': ' + detail if detail else ''}", flush=True)


def info(results, name, ok, detail=""):
    """A check that cannot be made here (--local): shown, not counted."""
    results.setdefault("info", []).append({"check": name, "ok": bool(ok), "detail": detail})
    print(f"  [INFO] {name}: {'as expected' if ok else 'not seen here'}{' (' + detail + ')' if detail else ''}", flush=True)


def ask(url, apikey, body, results):
    """One check, asked again while the model wakes up (503 waking_up), as the page should."""
    total, tries = 0.0, []
    for attempt in range(WAKING_RETRIES + 1):
        status, answer, headers, s = call(url, {"action": "match", **body}, apikey)
        total += s
        tries.append({"status": status, "code": code(answer), "seconds": round(s, 1)})
        if not (status == 503 and code(answer) == "waking_up") or attempt == WAKING_RETRIES:
            break
        print(f"    waking up ({s:.0f} s): asking again in {RETRY_WAIT_S} s", flush=True)
        time.sleep(RETRY_WAIT_S)
        total += RETRY_WAIT_S
    return status, answer, headers, total, tries


def run(url, apikey, used_before, local=False):
    all_pairs = pairs()
    chosen = pick(all_pairs)
    two = [chosen[0], chosen[-1]]   # teacher: good, bad
    results = {"url": url, "started": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "pairs": two, "checks": []}

    print("1. Warmup")
    status, body, _, s = call(url, {"action": "warmup"}, apikey)
    results["warmup_1"] = {"status": status, "body": body, "seconds": round(s, 2)}
    first_ok = status == 200 and (body or {}).get("status") in ("warming", "skipped")
    check(results, "warmup → warming (or skipped: one in the last 5 min)", first_ok, f"{status} {body} in {s:.1f} s")
    status, body, _, s = call(url, {"action": "warmup"}, apikey)
    results["warmup_2"] = {"status": status, "body": body, "seconds": round(s, 2)}
    check(results, "second warmup right after → skipped (recent), Modal not called",
          status == 200 and body == {"status": "skipped", "reason": "recent"} and s < 5, f"{status} {body} in {s:.1f} s")

    print("2. Refused before counting (the GPU loads meanwhile)")
    cors = info if local else check   # the local gateway sets its own CORS headers
    status, _, headers, s = call(url, method="OPTIONS", origin=PAGES)
    cors(results, "preflight from GitHub Pages → 204 + Allow-Origin",
          status in (200, 204) and headers.get("access-control-allow-origin") == PAGES, f"{status}")
    status, _, headers, s = call(url, method="OPTIONS", origin=LOCAL)
    cors(results, "preflight from localhost:5173 → Allow-Origin",
          status in (200, 204) and headers.get("access-control-allow-origin") == LOCAL, f"{status}")
    sample = request_body(all_pairs[two[0]])
    status, body, headers, s = call(url, {"action": "match", **sample}, apikey, origin="https://evil.example")
    check(results, "POST from another website → 403 origin_not_allowed",
          status == 403 and code(body) == "origin_not_allowed", f"{status} {code(body)}")
    cors(results, "… and without Access-Control-Allow-Origin", "access-control-allow-origin" not in headers,
         f"Allow-Origin: {headers.get('access-control-allow-origin')}")
    status, body, _, s = call(url, {"action": "match", **sample}, apikey=None)
    check(results, "no apikey → 401", status == 401, f"{status}")
    status, body, _, s = call(url, {"action": "nothing"}, apikey)
    check(results, "unknown action → 400 invalid_request", status == 400 and code(body) == "invalid_request", f"{status}")
    status, body, _, s = call(url, {"action": "match", "cv_text": "x"}, apikey)
    check(results, "missing fields → 422 missing_fields", status == 422 and code(body) == "missing_fields",
          f"{status} {(body or {}).get('fields')}")
    too_long = {**sample, "cv_text": "x" * 15_001}
    status, body, _, s = call(url, {"action": "match", **too_long}, apikey)
    results["too_long"] = {"status": status, "body": body, "seconds": round(s, 2)}
    check(results, "CV of 15,001 characters → 413 too_long, fast",
          status == 413 and code(body) == "too_long" and s < 5, f"{status} {(body or {}).get('message')!r} in {s:.1f} s")
    status, body, _, s = call(url, raw=json.dumps({"action": "match", **sample, "pad": "x" * 210_000}).encode(),
                              apikey=apikey)
    check(results, "body over 200 KB → 413 too_long", status == 413 and code(body) == "too_long", f"{status}")

    print("3. Two test pairs")
    rows = []
    for pid in two:
        p = all_pairs[pid]
        status, body, headers, s, tries = ask(url, apikey, request_body(p), results)
        t = p["teacher"]
        row = {"pair_id": pid, "status": status, "seconds": round(s, 1), "tries": tries,
               "teacher_score": t["score"], "teacher_fit": t["fit"], "request_id": headers.get("x-request-id"),
               "allow_origin": headers.get("access-control-allow-origin")}
        if status == 200:
            row.update(score=body["score"], fit=body["fit"], keys_in_order=list(body)[:8] == KEYS,
                       matching_f1=round(f1(body["matching_skills"], t["matching_skills"]), 2),
                       missing_f1=round(f1(body["missing_skills"], t["missing_skills"]), 2))
        rows.append(row)
        check(results, f"{pid}: answer", status == 200 and row.get("keys_in_order"),
              f"{status} in {s:.1f} s ({len(tries)} tr{'y' if len(tries) == 1 else 'ies'}); score {row.get('score')} "
              f"(teacher {t['score']}), fit {row.get('fit')} (teacher {t['fit']})")
    results["pairs_answers"] = rows
    cors(results, "answers carry Allow-Origin for the Pages origin", all(r["allow_origin"] == PAGES for r in rows),
         f"{[r['allow_origin'] for r in rows]}")

    print("4. Rate limit (5 per IP per day)")
    answered = sum(r["status"] == 200 for r in rows)
    extra, limit = [], None
    for _ in range(8):
        status, body, headers, s = call(url, {"action": "match", **request_body(all_pairs[two[0]])}, apikey)
        extra.append({"status": status, "code": code(body), "seconds": round(s, 1)})
        if status == 429:
            limit = {"code": code(body), "message": (body or {}).get("message"),
                     "retry_after": headers.get("retry-after"), "seconds": round(s, 2)}
            break
    answered += sum(e["status"] == 200 for e in extra)
    results["rate_limit"] = {"extra_calls": extra, "answers_in_all": answered, "limit": limit}
    check(results, f"exactly {5 - used_before} answers, then 429 limit_ip with Retry-After",
          limit is not None and limit["code"] == "limit_ip" and limit["retry_after"]
          and answered == 5 - used_before,
          f"{answered} answers, then {limit}")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", required=True, help="the function URL, …/functions/v1/cv-match")
    parser.add_argument("--apikey", help="the project's publishable key (default: SUPABASE_PUBLISHABLE_KEY)")
    parser.add_argument("--label", default="local", help="name of the result file: data/api/backend_test_<label>.json")
    parser.add_argument("--used-before", type=int, default=0, help="checks this IP already made today")
    parser.add_argument("--local", action="store_true",
                        help="local `supabase start`: its gateway sets the CORS headers, so those are not counted")
    args = parser.parse_args()
    load_env()
    apikey = args.apikey or os.environ.get("SUPABASE_PUBLISHABLE_KEY")
    if not apikey:
        raise SystemExit("Give --apikey (or SUPABASE_PUBLISHABLE_KEY)")
    results = run(args.url, apikey, args.used_before, args.local)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"backend_test_{args.label}.json"
    out.write_text(json.dumps(results, indent=2, ensure_ascii=False))
    failed = [c["check"] for c in results["checks"] if not c["ok"]]
    print(f"\n{len(results['checks']) - len(failed)} of {len(results['checks'])} checks OK. Results: {out}")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
