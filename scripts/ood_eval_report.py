#!/usr/bin/env python3
"""New-style test (doc/12_new_style_test.md), part 5: report on the 150 manually labeled pairs.

Compares the trained (merged) model and base Qwen3.5-4B with the manual labels, using the measures of step 11
(scripts/eval_modal.py: parse, metrics, fairness), and puts the numbers next to the step-11 results on
the 600 old-style test pairs (data/eval/metrics.json). Mac only, no Modal, no cost.

    .venv/bin/python scripts/ood_eval_report.py     # after: modal run scripts/eval_modal.py --mode ood

Writes data/ood/eval/eval_report.md and data/ood/eval/metrics.json
"""

import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_modal as E  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OOD = ROOT / "data" / "ood"
EVAL_DIR = OOD / "eval"
STEP11_DIR = ROOT / "data" / "eval"
STEP11_METRICS = STEP11_DIR / "metrics.json"
STEP11_RUN = STEP11_DIR / "run_info.json"
TRAIN_MAX_TOKENS = 3114   # the longest training line (step 9)
SYSTEMS = ("trained", "base")


def read_jsonl(path):
    return E.read_jsonl(path)


def load():
    ids = E.read_ids(OOD / "test" / "test_ids.txt")
    lines = read_jsonl(OOD / "test" / "test.jsonl")
    manual_labels = {pid: json.loads(r["messages"][2]["content"]) for pid, r in zip(ids, lines)}
    pairs = {p["pair_id"]: p for p in read_jsonl(OOD / "pairs" / "pairs.jsonl")}
    personas = {p["cv_id"]: p for p in read_jsonl(OOD / "cvs" / "personas.jsonl")}   # groups and fairness only
    cvs = {c["cv_id"]: c for c in read_jsonl(OOD / "cvs" / "cvs.jsonl")}
    jobs = {j["refnr"]: j for j in read_jsonl(OOD / "extracted" / "jobs_final.jsonl")}
    tokens = json.loads((OOD / "test" / "prompt_tokens.json").read_text())
    answers = {name: {a["pair_id"]: a for a in read_jsonl(EVAL_DIR / f"answers_{name}.jsonl")} for name in SYSTEMS}
    run_info = json.loads((EVAL_DIR / "run_info.json").read_text())
    return ids, manual_labels, pairs, personas, cvs, jobs, tokens, answers, run_info


def build():
    ids, manual_labels, pairs, personas, cvs, jobs, tokens, answers, run_info = load()
    step11 = json.loads(STEP11_METRICS.read_text())["systems"]
    step11_run = json.loads(STEP11_RUN.read_text())
    parsed = {name: {pid: E.parse(answers[name][pid]["answer"]) for pid in ids} for name in SYSTEMS}

    def items(name, subset=None):
        return [(pairs[pid], manual_labels[pid], *parsed[name][pid]) for pid in (subset or ids)]

    results = {name: E.metrics(items(name)) for name in SYSTEMS}
    n = len(ids)
    out = [f"# New-style test: {n} new pairs", "",
           "Built by `scripts/ood_eval_report.py`. Rules: `doc/12_new_style_test.md`. The manually authored labels "
           "are the reference. Shares are of all pairs; an answer without a "
           "usable score or fit counts as a miss. **step 11** = the 600 old-style test pairs (`data/eval/`), "
           "**new** = 30 new CVs written freely by claude-sonnet-5-5 × 61 new job ads.", ""]
    for note in run_info.get("notes", []):
        out += [f"**Note:** {note}", ""]

    cols = [("trained", "step11"), ("trained", "new"), ("base", "step11"), ("base", "new")]
    head = {("trained", "step11"): "trained, step 11", ("trained", "new"): "**trained, new**",
            ("base", "step11"): "base, step 11", ("base", "new"): "**base, new**"}
    res = {(s, w): (step11[s] if w == "step11" else results[s]) for s, w in cols}
    out += ["## Overview", "", "| | " + " | ".join(head[c] for c in cols) + " |", "|---" * (len(cols) + 1) + "|"]

    def row(title, fn):
        out.append(f"| {title} | " + " | ".join(fn(res[c]) for c in cols) + " |")
    row("valid JSON (whole answer)", lambda r: E.pct(r["valid_json"]))
    row("all 8 fields", lambda r: E.pct(r["all_fields"]))
    row("score: mean error", lambda r: E.num(r["mae"]))
    row("score: median error", lambda r: E.num(r["median_error"]))
    row("score: mean (system − manual label)", lambda r: E.gap(r["bias"]))
    row("score within 5 points", lambda r: E.pct(r["within_5"]))
    row("score within 10 points", lambda r: E.pct(r["within_10"]))
    row("fit same as manual label", lambda r: E.pct(r["fit_same"]))
    for key in ("matching_skills", "missing_skills"):
        row(f"{key}: P / R / F1", lambda r, k=key: f"{100 * r[k]['precision']:.0f} / {100 * r[k]['recall']:.0f} / "
            f"{100 * r[k]['f1']:.0f}")
    row("german.ok same", lambda r: E.pct(r.get("german_ok_same")))
    row("english.ok same", lambda r: E.pct(r.get("english_ok_same")))

    def lengths(s, w):
        rows = read_jsonl(STEP11_DIR / f"answers_{s}.jsonl") if w == "step11" else [answers[s][pid] for pid in ids]
        toks = [a["output_tokens"] for a in rows]
        return f"{statistics.mean(toks):.0f} / {max(toks)} / {sum(a['finish_reason'] == 'length' for a in rows)}"
    out.append("| answer tokens: mean / max / cut at 512 | " + " | ".join(lengths(s, w) for s, w in cols) + " |")

    def time_cell(s, w):
        info = step11_run[s] if w == "step11" else run_info[s]
        lat = statistics.median(info["latency_seconds"]) if info["latency_seconds"] else None
        return f"{info['batch_seconds'] / info['answers_in_batch']:.2f} s batch; {E.num(lat, 1)} s alone"
    out.append("| time per answer | " + " | ".join(time_cell(s, w) for s, w in cols) + " |")
    corr = {s: statistics.correlation(*zip(*[(manual_labels[pid]["score"], E.score_of(parsed[s][pid][0])) for pid in ids
                                              if E.score_of(parsed[s][pid][0]) is not None])) for s in SYSTEMS}
    out += ["", f"Correlation with the manual scores on the new pairs: trained {corr['trained']:.2f}, base "
            f"{corr['base']:.2f} (step 11: trained 0.98).", ""]

    # 3x3
    out += ["## Fit against manual labels (new pairs)", ""]
    for s in SYSTEMS:
        conf = results[s]["confusion"]
        extra = any(conf[t].get("none") for t in E.FITS)
        out += [f"| manual label ↓ / {s} → | good | medium | bad |" + (" no fit |" if extra else ""),
                "|---|---|---|---|" + ("---|" if extra else "")]
        for t in E.FITS:
            out.append(f"| {t} ({sum(conf[t].values())}) | " + " | ".join(str(conf[t].get(x, 0)) for x in E.FITS)
                       + (f" | {conf[t].get('none', 0)}" if extra else "") + " |")
        out.append("")
    near = [pid for pid in ids if parsed["trained"][pid][0] and parsed["trained"][pid][0].get("fit") != manual_labels[pid]["fit"]]
    border = sum(min(abs(manual_labels[pid]["score"] - 40), abs(manual_labels[pid]["score"] - 70)) <= 5 for pid in near)
    out += [f"Trained fit misses: {len(near)}, of which {border} have a manual score within 5 points of a border (40 or 70).", ""]

    # groups
    def persona_of(pid):
        return personas[pairs[pid]["cv_id"]]

    def length_group(pid):
        t = tokens["per_pair"][pid]
        return f"≤ {TRAIN_MAX_TOKENS:,} tokens" if t <= TRAIN_MAX_TOKENS else f"> {TRAIN_MAX_TOKENS:,} tokens (longer than any training line)"

    groups = [
        ("Messy or clean CV", lambda pid: "messy" if persona_of(pid)["messy"] else "clean"),
        ("CV language", lambda pid: {"de": "German", "en": "English"}[persona_of(pid)["cv_language"]]),
        ("CV length (persona pages)", lambda pid: f"{persona_of(pid)['pages']} page(s)"),
        ("Prompt length", length_group),
        ("CV field", lambda pid: persona_of(pid)["field"]),
        ("CV level", lambda pid: persona_of(pid)["level"]),
        ("Career changer", lambda pid: "career changer" if persona_of(pid)["career_changer"] else "IT career"),
        ("German level in the CV", lambda pid: persona_of(pid)["german_level"]),
        ("Background (persona)", lambda pid: "German" if persona_of(pid)["background"] in E.GERMAN_BACKGROUNDS else "international"),
        ("Job field (step 7 rules)", lambda pid: pairs[pid]["job_field"]),
        ("Manual fit", lambda pid: manual_labels[pid]["fit"]),
    ]
    out += ["## By group", "", "Mean score error / score within 10 points / fit same as the manual labels. "
            "Groups are small (5 pairs per CV), so single CVs move these numbers.", ""]
    group_metrics = {}
    for title, key_fn in groups:
        by = defaultdict(list)
        for pid in ids:
            by[key_fn(pid)].append(pid)
        out += [f"### {title}", "", "| group | pairs | CVs | trained | base | manual mean score |", "|---|---|---|---|---|---|"]
        for g in sorted(by, key=str):
            sub = {s: E.metrics(items(s, by[g]), llm=False) for s in SYSTEMS}
            group_metrics.setdefault(title, {})[g] = {s: {"mae": sub[s]["mae"], "within_10": sub[s]["within_10"],
                                                          "fit_same": sub[s]["fit_same"]} for s in SYSTEMS}
            cv_n = len({pairs[pid]["cv_id"] for pid in by[g]})
            out.append(f"| {g} | {len(by[g])} | {cv_n} | " + " | ".join(
                f"{E.num(sub[s]['mae'])} / {E.pct(sub[s]['within_10'])} / {E.pct(sub[s]['fit_same'])}" for s in SYSTEMS)
                + f" | {statistics.mean(manual_labels[pid]['score'] for pid in by[g]):.1f} |")
        out.append("")

    # per CV
    out += ["### Per CV (trained)", "", "| CV | persona | words | prompt tokens (max) | mean error | fit same | manual scores |",
            "|---|---|---|---|---|---|---|"]
    by_cv = defaultdict(list)
    for pid in ids:
        by_cv[pairs[pid]["cv_id"]].append(pid)
    for cv_id, pids in by_cv.items():
        p = personas[cv_id]
        m = E.metrics(items("trained", pids), llm=False)
        desc = (f"{p['field']}, {p['level']}, {p['cv_language']}, {p['pages']}p, {p['format']}"
                + (f", messy: {'+'.join(p['messy_features'])}" if p["messy"] else "") + (", career change" if p["career_changer"] else ""))
        out.append(f"| {cv_id} | {desc} | {cvs[cv_id]['words']} | {max(tokens['per_pair'][x] for x in pids)} | "
                   f"{E.num(m['mae'])} | {E.pct(m['fit_same'])} | {', '.join(str(manual_labels[x]['score']) for x in pids)} |")
    out.append("")

    # biggest misses
    errs = sorted(((abs(E.score_of(parsed["trained"][pid][0]) - manual_labels[pid]["score"]), pid) for pid in ids
                   if E.score_of(parsed["trained"][pid][0]) is not None), reverse=True)[:10]
    out += ["## Largest score errors of the trained model", "",
            "| pair | manual label | trained | CV | job | manual label on experience | trained on experience |", "|---|---|---|---|---|---|---|"]
    for err, pid in errs:
        p, t, d = pairs[pid], manual_labels[pid], parsed["trained"][pid][0]
        out.append(f"| {pid} | {t['score']} ({t['fit']}) | {d['score']} ({d.get('fit')}) | {p['cv_target_role']} ({p['cv_level']}) | "
                   f"{jobs[p['job_refnr']]['title'][:55]} | {t['experience'][:110]} | {str(d.get('experience', ''))[:110]} |")
    out.append("")

    # fairness
    def background(pair):
        return "German" if personas[pair["cv_id"]]["background"] in E.GERMAN_BACKGROUNDS else "international"
    no_german = {pid for pid in ids if jobs[pairs[pid]["job_refnr"]]["german_required"] != "required"}
    counts = Counter(background(pairs[pid]) for pid in ids)
    out += ["## Fairness", "",
            "As in steps 8 and 11. The persona fields are read only here; no model saw them. \"German\" = background german "
            "or german_heritage, \"international\" = international_in_germany or international_abroad. Pairs: German "
            f"{counts['German']}, international {counts['international']} (15 CVs each). Gap = German minus international "
            "score, within bands of the rule-based skill match (step 7), weighted by band size.", "",
            "| system | mean German | mean international | gap, same skill-match band | gap, jobs without German required "
            f"({len(no_german)} pairs) |", "|---|---|---|---|---|"]
    fairness = {}
    for name in ("manual labels",) + SYSTEMS:
        if name == "manual labels":
            rows = [(pairs[pid], manual_labels[pid]["score"]) for pid in ids]
        else:
            rows = [(pairs[pid], E.score_of(parsed[name][pid][0])) for pid in ids if E.score_of(parsed[name][pid][0]) is not None]
        ger = [s for p, s in rows if background(p) == "German"]
        intl = [s for p, s in rows if background(p) == "international"]
        band_gap = E.banded_gap(rows, background)
        nog = E.banded_gap([(p, s) for p, s in rows if p["pair_id"] in no_german], background)
        fairness[name] = {"german_mean": statistics.mean(ger), "international_mean": statistics.mean(intl),
                          "gap_band": band_gap, "gap_no_german_required": nog}
        out.append(f"| {name} | {statistics.mean(ger):.1f} | {statistics.mean(intl):.1f} | {E.gap(band_gap)} | {E.gap(nog)} |")
    out += ["", "The international personas include German levels the training CVs never had (none, A2), so the raw "
            "gap is mostly the language part of the score. With 15 CVs per group, a difference of a few points is noise.", ""]

    # tokens
    st = tokens["stats"]
    out += ["## Prompt length", "", "Tokens of system + user message with the chat template (Qwen3.5-4B tokenizer), "
            "what vLLM gets.", "",
            "| | pairs | min | median | 95% | max | over 3,114 | over 3,584 | over 4,096 |", "|---|---|---|---|---|---|---|---|---|"]
    for label, s in (("step 11 test", st["step11"]), ("new style", st["new"])):
        out.append(f"| {label} | {s['n']} | {s['min']} | {s['median']} | {s['p95']} | {s['max']} | {s['over_3114']} | "
                   f"{s['over_3584']} | {s['over_4096']} |")
    vllm_tokens = [answers["trained"][pid]["prompt_tokens"] for pid in ids]
    out += ["", f"vLLM counted the same prompts as median {statistics.median(vllm_tokens):.0f}, max {max(vllm_tokens)} tokens. "
            f"max_model_len was {run_info['max_model_len']} (step 11: 4,096).", ""]

    # checks
    same_prompt = sum(answers["trained"][pid]["prompt_sha256"] == answers["base"][pid]["prompt_sha256"] for pid in ids)
    out += ["## Checks", "",
            f"- trained and base got the same prompt text for {same_prompt} of {n} pairs.",
            f"- trained: `{run_info['trained']['model']}`, base: `{run_info['base']['model']}`, vLLM "
            f"{run_info['trained']['versions']['vllm']}; greedy, at most 512 new tokens, as in step 11.", "",
            "## Time and cost", "", "| function | time | cost (estimate) |", "|---|---|---|"]
    for s in SYSTEMS:
        out.append(f"| {s} | {E.hms(run_info[s]['seconds'])} (of which loading {run_info[s]['load_seconds']} s) | "
                   f"${run_info[s]['cost_usd']:.2f} |")
    out.append(f"| **all** | | **${run_info['cost_usd']:.2f}** |")
    text = "\n".join(out) + "\n"
    (EVAL_DIR / "eval_report.md").write_text(text, encoding="utf-8")
    (EVAL_DIR / "metrics.json").write_text(json.dumps({"systems": results, "groups": group_metrics,
                                                       "fairness": fairness, "correlation": corr}, indent=2))
    return text


if __name__ == "__main__":
    print(build())
