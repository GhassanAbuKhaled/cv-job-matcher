#!/usr/bin/env python3
"""Step 7: make CV + job pairs. A script only, no API calls.

Every CV gets 5 job ads: 2 good, 2 medium and 1 bad. "good", "medium" and "bad" are our guess
(saved as expected_fit, only for checking later), made from the field of the CV and the job and
from the share of the job's skills that the CV has. Each job is used at most 15 times, and the
script spreads the uses as evenly as it can. The CVs are then split 90 / 10 into train and test,
by CV, with the same share of messy CVs in both.

When too few good jobs exist for a CV (there are few mobile jobs in the ads), it gets a medium
job in place of the missing good one, or a bad one when no medium job is left either: the labels
always follow the rules, and the plan gives way. Rules and results: doc/07_make_pairs.md.

Input:  data/cvs/cv_profiles.jsonl, data/cvs/cvs.jsonl, data/extracted/jobs_final.jsonl
Output: data/pairs/pairs.jsonl, data/pairs/pairs_report.md, data/pairs/example_pairs.md

Run:    .venv/bin/python scripts/make_pairs.py
"""
import json
import random
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

import cv_profile_lists as L

ROOT = Path(__file__).resolve().parent.parent
CARDS_FILE = ROOT / "data" / "cvs" / "cv_profiles.jsonl"
CVS_FILE = ROOT / "data" / "cvs" / "cvs.jsonl"
JOBS_FILE = ROOT / "data" / "extracted" / "jobs_final.jsonl"
OUT_DIR = ROOT / "data" / "pairs"
PAIRS_FILE = OUT_DIR / "pairs.jsonl"
REPORT_FILE = OUT_DIR / "pairs_report.md"
EXAMPLES_FILE = OUT_DIR / "example_pairs.md"

SEED = 7
PLAN = {"good": 2, "medium": 2, "bad": 1}  # job ads per CV
FITS = tuple(PLAN)
MAX_USES = 15  # pairs per job ad at most
TEST_SHARE = 0.10

# expected_fit rules (skill_match = share of the job's skills that are on the CV, see skill_match())
GOOD_MIN = 0.40  # good: same field, at least 40% of the job's skills ...
GOOD_PREFER = 0.50  # ... and jobs with at least half of them are picked first
MEDIUM_MIN = 0.20  # medium: some skills (20% up to below GOOD_MIN); same or close field picked first
BAD_MAX = 0.15  # bad: far field, (almost) no skills
MIN_CORE = 2  # good and medium: at least 2 matching skills that are not everyday tools (Git, Jira, Docker, ...)
MAX_CORE_BAD = 1  # bad: at most 1 such skill
OTHER_BAD_SHARE = 1 / 3  # at most this share of the bad pairs with a job outside the six fields
LANGUAGE_FIELDS = {"Frontend", "Backend", "Mobile", "Fullstack"}  # developer jobs: their language must be on the CV
LANGUAGES = {  # programming languages (SQL and shells do not count)
    "java", "kotlin", "python", "c#", "php", "go", "typescript", "javascript", "swift", "objective-c", "dart", "scala",
    "ruby", "rust", "c++", "c", "r", "elixir", "abap", "cobol", "vba", "perl", "groovy", "matlab", "julia", "f#",
    "vb.net", "visual basic", "lua", "haskell", "clojure", "erlang", "solidity", "fortran", "delphi"}
ALIASES = {"kotlin coroutines": "coroutines", "apple ios": "ios", "azure kubernetes service": "aks",
           "asp.net web api": "asp.net", "sql server": "microsoft sql server"}

FIELDS = ["Frontend", "Backend", "Mobile", "Fullstack", "Data / AI", "DevOps"]
OTHER = "Other IT"  # support, SAP, testing, product roles, ...: far from every CV field
CLOSE = {
    "Frontend": {"Fullstack", "Mobile"},
    "Backend": {"Fullstack", "DevOps", "Data / AI"},
    "Mobile": {"Frontend", "Fullstack"},
    "Fullstack": {"Frontend", "Backend", "Mobile"},
    "Data / AI": {"Backend"},
    "DevOps": {"Backend"},
}
GERMAN_RANK = {"A1": 1, "A2": 2, "B1": 3, "B2": 4, "C1": 5, "C2": 6, "native": 7}

# The job's field. "category" in the ads is the search word that found the ad, so a Java full-stack
# job can be "Frontend" and an IT support job "Mobile". The field comes from the title first, then
# from the skills.
NOT_DEV_TITLE = re.compile(
    r"support|techniker|help[\s-]?desk|service[\s-]?desk|rollout|\bsap\b|abap|product owner|product manager|"
    r"produktmanag|head of product|projektmanag|project manag|projektleit|scrum master|agile coach|\bvba\b|"
    r"low[\s-]?code|tester\b|testingenieur|test engineer|test automation|\bqa\b|quality|enterprise mobility|"
    r"expert mobility|\bemm\b|\bmdm\b|device management|endpoint|anwendungsberater|data governance|data steward|"
    r"master data|versuchsingenieur|project lead|\bowner\b", re.I)
TITLE_FIELDS = [  # the first that matches wins
    ("Fullstack", r"full[\s-]?stack"),
    ("DevOps", r"devops|devsecops|site reliability|\bsre\b"),
    ("Mobile", r"\bmobile\b|\bios\b|android|\bapps?[\s-]?(entwickl|develop)|flutter|react[\s-]?native|\bswift\b"),
    ("Frontend", r"front[\s-]?end|\bui\b|\bux\b|web[\s-]?(entwickl|develop)"),
    ("Data / AI", r"\bdata\b|datenanaly|dateningen|machine[\s-]?learning|deep[\s-]?learning|\bml\b|mlops|\bai\b|\bki\b|"
                  r"künstliche intelligenz|\bllms?\b|\bnlp\b|computer vision|business intelligence|\bbi\b|analyst|analytics"),
    ("DevOps", r"devops|devsecops|cloud|\bsre\b|site reliability|platform engineer|plattform|infrastru|kubernetes|"
               r"system[\s-]?(admin|engineer|betreu|integrat)|systemadministr|linux|netzwerk|network|administrator"),
    ("Backend", r"back[\s-]?end"),
    ("Fullstack", r"(java|c#|\.net|php|python|kotlin)(?!\w).*\b(angular|react|vue)|\b(angular|react|vue)\b.*(java|c#|\.net|php|python)"),
    ("Backend", r"(^|[\s(/,-])(java|python|c#|\.net|php|golang|go|ruby|scala|rust|c\+\+|kotlin|node\.?js)($|[\s)/,-])"),
]
TITLE_FIELDS = [(f, re.compile(p, re.I)) for f, p in TITLE_FIELDS]


def norm(skill):
    s = skill.strip().lower()
    return ALIASES.get(s, s)


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def item_names(items):
    out = []
    for it in items:
        out.extend([it] if isinstance(it, str) else it[:1] if isinstance(it, tuple) else it)
    return out


def field_skills():
    """The skills of each field in the step-5 lists, without the everyday tools all fields share."""
    general = {s.lower() for s in L.GENERAL_POOL}
    out = {}
    for field, stacks in L.STACKS.items():
        names = set(L.FIELD_POOL[field])
        for st in stacks.values():
            names.update(item_names(st["core"]) + item_names(st["pool"]))
        out[field] = {norm(s) for s in names} - general
    return out


EVERYDAY = {s.lower() for s in L.GENERAL_POOL} | {"agile", "scrum", "kanban"}
FIELD_SKILLS = field_skills()


def job_field(job):
    """(field, how): the field of a job ad, from its title, else its skills, else its category."""
    title = job["title"]
    if NOT_DEV_TITLE.search(title):
        return OTHER, "title"
    for field, pattern in TITLE_FIELDS:
        if pattern.search(title):
            return field, "title"
    skills = {norm(s) for s in job["must_have_skills"] + job["nice_to_have_skills"]}
    count = {f: len(skills & FIELD_SKILLS[f]) for f in FIELDS}
    best = max(count.values())
    if best < 2:  # too few skills to tell: the search word that found the ad
        return job["category"], "category"
    top = [f for f in FIELDS if count[f] == best]
    return (job["category"] if job["category"] in top else top[0]), "skills"


def relation(cv_field, jfield):
    if jfield == cv_field:
        return "same"
    return "close" if jfield in CLOSE[cv_field] else "far"


def load():
    cards = read_jsonl(CARDS_FILE)
    cvs = {r["cv_id"]: r for r in read_jsonl(CVS_FILE)}
    missing = [c["cv_id"] for c in cards if c["cv_id"] not in cvs]
    failing = [r["cv_id"] for r in cvs.values() if r["problems"]]
    if missing or failing:
        sys.exit(f"CVs missing in cvs.jsonl: {missing[:5]}; CVs with problems: {failing[:5]}. Run step 6 first.")
    jobs = read_jsonl(JOBS_FILE)
    for i, job in enumerate(jobs):
        job["_i"] = i
        must = list(dict.fromkeys(job["must_have_skills"]))
        nice = [s for s in dict.fromkeys(job["nice_to_have_skills"]) if norm(s) not in {norm(m) for m in must}]
        job["_must"], job["_nice"] = must, nice
        job["_field"], job["_field_by"] = job_field(job)
        job["_key"] = (job["title"].strip().lower(), job["employer"].strip().lower())
    for c in cards:
        c["_have"] = {norm(s) for s in c["skills"] + c["methods"]}
    return cards, cvs, jobs


def skill_match(card, job):
    """Share of the job's skills that are on the card (a nice-to-have skill counts half)."""
    have = card["_have"]
    hit_must = [s for s in job["_must"] if norm(s) in have]
    hit_nice = [s for s in job["_nice"] if norm(s) in have]
    size = len(job["_must"]) + 0.5 * len(job["_nice"])
    share = (len(hit_must) + 0.5 * len(hit_nice)) / size if size else 0.0
    core = sum(norm(s) not in EVERYDAY for s in hit_must + hit_nice)
    missing = [s for s in job["_must"] if norm(s) not in have]
    langs = {norm(s) for s in job["_must"] + job["_nice"]} & LANGUAGES
    # a developer job names no language, or the CV has one of them (DevOps and data jobs: languages are tools)
    lang_ok = job["_field"] not in LANGUAGE_FIELDS or not langs or bool(langs & have)
    return share, core, hit_must + hit_nice, missing, lang_ok


def level_gap(card, job):
    """'cv_below' if the job asks for clearly more experience, 'cv_above' if a senior meets a junior job."""
    years, need = card["experience_years"], job["min_years_experience"]
    if (job["seniority"] == "senior" and card["level"] == "junior") or (need is not None and need - years >= 2):
        return "cv_below"
    if job["seniority"] == "junior" and card["level"] == "senior":
        return "cv_above"
    return "none"


def german_gap(card, job):
    need = job["german_level"]
    return job["german_required"] == "required" and need in GERMAN_RANK and \
        GERMAN_RANK[card["german_level"]] < GERMAN_RANK[need]


def fit_of(rel, jfield, share, core, lang_ok):
    """expected_fit by the rules, or None for a pair that is in between (not used)."""
    if rel == "same" and share >= GOOD_MIN and core >= MIN_CORE and lang_ok:
        return "good"
    if MEDIUM_MIN <= share < GOOD_MIN and core >= MIN_CORE and jfield != OTHER:  # close field or some skills
        return "medium"
    if rel == "far" and share <= BAD_MAX and core <= MAX_CORE_BAD:
        return "bad"
    return None


def candidates(cards, jobs):
    """For each CV and fit: the jobs that qualify, with the facts of the pair."""
    usable = [j for j in jobs if j["_must"] or j["_nice"]]
    cands = {}
    for c in cards:
        per = {f: {} for f in FITS}
        for j in usable:
            rel = relation(c["field"], j["_field"])
            share, core, hit, missing, lang_ok = skill_match(c, j)
            fit = fit_of(rel, j["_field"], share, core, lang_ok)
            if fit:
                per[fit][j["_i"]] = {"field_relation": rel, "skill_match": round(share, 2), "core": core,
                                     "matched_skills": hit, "missing_skills": missing,
                                     "level_gap": level_gap(c, j), "german_gap": german_gap(c, j)}
        cands[c["cv_id"]] = per
    return cands


class Assigner:
    """Picks the jobs of every CV: good first (scarce), then medium, then bad (plenty), each time the
    least-used job that qualifies, so the bad and medium picks fill the jobs that are used least."""

    def __init__(self, cards, jobs, cands, rng):
        self.cards, self.jobs, self.cands = cards, jobs, cands
        self.uses = Counter()
        self.picked = {c["cv_id"]: {} for c in cards}  # cv_id -> {job index: fit}
        self.noise = defaultdict(rng.random)  # a fixed random tie-break per (cv, job)
        self.other_bad, self.other_bad_max = 0, 0

    def free(self, cid, j):
        keys = {self.jobs[k]["_key"] for k in self.picked[cid]}
        return self.uses[j] < MAX_USES and j not in self.picked[cid] and self.jobs[j]["_key"] not in keys

    def take(self, cid, j, fit):
        self.picked[cid][j] = fit
        self.uses[j] += 1
        self.other_bad += fit == "bad" and self.jobs[j]["_field"] == OTHER

    def best(self, cid, fit):
        options = [j for j in self.cands[cid][fit] if self.free(cid, j)]
        if fit == "bad" and self.other_bad >= self.other_bad_max:
            options = [j for j in options if self.jobs[j]["_field"] != OTHER]
        if not options:
            return None
        info = self.cands[cid][fit]

        def key(j):
            if fit == "good":  # at least half of the job's skills first, then no level or German gap
                first = (info[j]["skill_match"] < GOOD_PREFER, (info[j]["level_gap"] != "none") + info[j]["german_gap"])
            elif fit == "medium":  # same or close field first
                first = (info[j]["field_relation"] == "far",)
            else:
                first = ()
            return first + (self.uses[j], self.noise[cid, j])
        return min(options, key=key)

    def count(self, cid, fit):
        return sum(f == fit for f in self.picked[cid].values())

    def fill(self, fit, need, order):
        for _ in range(max(need.values(), default=0)):
            for cid in order:
                if self.count(cid, fit) < need[cid]:
                    j = self.best(cid, fit)
                    if j is not None:
                        self.take(cid, j, fit)

    def move_for(self, cid, fit):
        """No free job left for this CV: move another CV off a full job to a free one, then take it."""
        for j in self.cands[cid][fit]:
            if j in self.picked[cid] or not (self.uses[j] >= MAX_USES):
                continue
            if self.jobs[j]["_key"] in {self.jobs[k]["_key"] for k in self.picked[cid]}:
                continue
            for other, mine in self.picked.items():
                if mine.get(j) != fit or other == cid:
                    continue
                alt = self.best(other, fit)
                if alt is not None:
                    del mine[j]
                    self.uses[j] -= 1
                    self.take(other, alt, fit)
                    self.take(cid, j, fit)
                    return True
        return False

    def run(self):
        ids = [c["cv_id"] for c in self.cards]
        rng = random.Random(SEED)

        def scarce_first(fit):
            return sorted(ids, key=lambda cid: (len(self.cands[cid][fit]), rng.random()))

        need = {cid: PLAN["good"] for cid in ids}
        self.fill("good", need, scarce_first("good"))
        for cid in scarce_first("good"):
            while self.count(cid, "good") < PLAN["good"] and self.move_for(cid, "good"):
                pass
        # a CV without enough good jobs gets more medium ones, so it still has 5
        need = {cid: PLAN["medium"] + PLAN["good"] - self.count(cid, "good") for cid in ids}
        self.fill("medium", need, scarce_first("medium"))
        for cid in ids:
            while self.count(cid, "medium") < need[cid] and self.move_for(cid, "medium"):
                pass
        # 1 bad job each; a CV that ran out of good and medium jobs too gets more bad ones, so it still has 5
        need = {cid: sum(PLAN.values()) - len(self.picked[cid]) for cid in ids}
        self.other_bad_max = round(OTHER_BAD_SHARE * sum(need.values()))
        self.fill("bad", need, scarce_first("bad"))
        return self.picked


def split_cvs(cards):
    """90 / 10 by CV. Messy and normal CVs are split on their own; inside each, the CVs are sorted by
    field, level and group and every 10th is taken, so the test set has the same mix."""
    rng = random.Random(SEED + 1)
    test = set()
    for messy in (True, False):
        group = sorted((c for c in cards if c["messy"] == messy),
                       key=lambda c: (c["field"], c["level"], c["group"], rng.random()))
        n_test = round(len(group) * TEST_SHARE)
        step = len(group) / n_test
        start = rng.random() * step
        test.update(group[int(start + k * step)]["cv_id"] for k in range(n_test))
    return {c["cv_id"]: "test" if c["cv_id"] in test else "train" for c in cards}


def make_pairs(cards, jobs, cands, picked, split):
    rng = random.Random(SEED + 2)
    pairs = []
    for c in cards:
        cid = c["cv_id"]
        chosen = list(picked[cid].items())
        rng.shuffle(chosen)  # the position of a job says nothing about its fit
        for n, (j, fit) in enumerate(chosen, 1):
            job, info = jobs[j], cands[cid][fit][j]
            pairs.append({
                "pair_id": f"{cid}_{n}", "split": split[cid], "cv_id": cid, "job_refnr": job["refnr"],
                "expected_fit": fit,
                "cv_field": c["field"], "cv_level": c["level"], "cv_career_changer": c["career_changer"],
                "cv_messy": c["messy"], "cv_target_role": c["target_role"],
                "job_title": job["title"], "job_field": job["_field"], "job_category": job["category"],
                "field_relation": info["field_relation"], "skill_match": info["skill_match"],
                "matched_skills": info["matched_skills"], "missing_skills": info["missing_skills"],
                "level_gap": info["level_gap"], "german_gap": info["german_gap"],
            })
    return pairs


def check(pairs, cards, jobs, split):
    """Every rule, checked on the output. Returns a list of problems (empty = all fine)."""
    problems = []
    by_cv = defaultdict(list)
    for p in pairs:
        by_cv[p["cv_id"]].append(p)
    job_of = {j["refnr"]: j for j in jobs}
    card_of = {c["cv_id"]: c for c in cards}
    for cid, ps in by_cv.items():
        fits = Counter(p["expected_fit"] for p in ps)
        if len(ps) != 5 or fits["good"] > PLAN["good"] or fits["good"] + fits["medium"] > 4 or fits["bad"] < 1:
            problems.append(f"{cid}: fits {dict(fits)}")
        if len({p["job_refnr"] for p in ps}) != len(ps):
            problems.append(f"{cid}: a job twice")
        for p in ps:  # the label follows from the rules, computed again from the raw data
            c, j = card_of[cid], job_of[p["job_refnr"]]
            share, core, _, _, lang_ok = skill_match(c, j)
            if fit_of(relation(c["field"], j["_field"]), j["_field"], share, core, lang_ok) != p["expected_fit"]:
                problems.append(f"{p['pair_id']}: label does not follow the rules")
    if len(by_cv) != len(cards):
        problems.append(f"{len(cards) - len(by_cv)} CVs without pairs")
    uses = Counter(p["job_refnr"] for p in pairs)
    if uses and max(uses.values()) > MAX_USES:
        problems.append(f"a job is used {max(uses.values())} times")
    train = {p["cv_id"] for p in pairs if p["split"] == "train"}
    test = {p["cv_id"] for p in pairs if p["split"] == "test"}
    if train & test:
        problems.append(f"{len(train & test)} CVs in train and test")
    if any(p["split"] != split[p["cv_id"]] for p in pairs):
        problems.append("a pair is not in the split of its CV")
    return problems


def pct(n, total):
    return f"{100 * n / total:.0f}%" if total else "-"


def stats(values):
    if not values:
        return "-"
    return f"{min(values):.2f} / {statistics.median(values):.2f} / {max(values):.2f}"


def report(pairs, cards, jobs, cands, split, problems):
    out = ["# CV + job pairs: report", "",
           "Made by `scripts/make_pairs.py` (no API calls). Method and rules: `doc/07_make_pairs.md`.", ""]
    n = len(pairs)
    usable = [j for j in jobs if j["_must"] or j["_nice"]]
    uses = Counter(p["job_refnr"] for p in pairs)
    out += ["## Summary", "",
            f"- CVs: {len(cards)}; job ads read: {len(jobs)}, with skills: {len(usable)}",
            f"- pairs: **{n}** ({n // len(cards) if cards else 0} per CV)",
            f"- job ads used: {len(uses)} of {len(jobs)}; most uses of one job: {max(uses.values())} (limit {MAX_USES})",
            f"- checks: **{'all pass' if not problems else f'{len(problems)} problems'}**", ""]
    for p in problems[:20]:
        out.append(f"  - {p}")

    out += ["## Pairs per expected_fit", "", "| expected_fit | pairs | share | plan |", "|---|---|---|---|"]
    fits = Counter(p["expected_fit"] for p in pairs)
    for f in FITS:
        out.append(f"| {f} | {fits[f]} | {pct(fits[f], n)} | {PLAN[f] * len(cards)} |")
    by_cv = defaultdict(Counter)
    for p in pairs:
        by_cv[p["cv_id"]][p["expected_fit"]] += 1
    shapes = Counter(f"{v['good']} good, {v['medium']} medium, {v['bad']} bad" for v in by_cv.values())
    out += ["", "CVs by their mix:", ""] + [f"- {k}: {v} CVs" for k, v in shapes.most_common()]

    card_of = {c["cv_id"]: c for c in cards}
    short = [card_of[cid] for cid, v in by_cv.items() if v["good"] < PLAN["good"]]
    if short:
        out += ["", f"**{len(short)} CVs have fewer than 2 good jobs.** Not enough job ads fit them under the "
                f"limit of {MAX_USES} uses per job; they get a medium job in place of each missing good one, or a "
                "bad one when no medium job is left either.", "",
                "| CV field | stack | CVs short | CVs in the stack | good jobs in the ads for the stack |",
                "|---|---|---|---|---|"]
        stack_cvs = Counter((c["field"], c["stack"]) for c in cards)
        for (f, st), k in sorted(Counter((c["field"], c["stack"]) for c in short).items(), key=lambda x: -x[1]):
            good_jobs = {j for c in cards if (c["field"], c["stack"]) == (f, st) for j in cands[c["cv_id"]]["good"]}
            out.append(f"| {f} | {st} | {k} | {stack_cvs[f, st]} | {len(good_jobs)} |")

    out += ["", "## Pairs per CV field", "", "| CV field | CVs | good | medium | bad |", "|---|---|---|---|---|"]
    per_field = defaultdict(Counter)
    for p in pairs:
        per_field[p["cv_field"]][p["expected_fit"]] += 1
    for f in FIELDS:
        v = per_field[f]
        out.append(f"| {f} | {sum(v.values()) // 5} | {v['good']} | {v['medium']} | {v['bad']} |")
    cc = Counter(p["expected_fit"] for p in pairs if p["cv_career_changer"])
    out.append(f"| (of these: career changers) | {sum(cc.values()) // 5} | {cc['good']} | {cc['medium']} | {cc['bad']} |")
    out += ["", "| CV level | good | medium | bad |", "|---|---|---|---|"]
    for lv in ("junior", "mid", "senior"):
        v = Counter(p["expected_fit"] for p in pairs if p["cv_level"] == lv)
        out.append(f"| {lv} | {v['good']} | {v['medium']} | {v['bad']} |")

    out += ["", "## What the pairs look like", "",
            "| expected_fit | same field | close field | far field | skill match min / median / max | "
            "level gap | German gap |", "|---|---|---|---|---|---|---|"]
    for f in FITS:
        ps = [p for p in pairs if p["expected_fit"] == f]
        rel = Counter(p["field_relation"] for p in ps)
        gap = sum(p["level_gap"] != "none" for p in ps)
        ger = sum(p["german_gap"] for p in ps)
        out.append(f"| {f} | {rel['same']} | {rel['close']} | {rel['far']} | {stats([p['skill_match'] for p in ps])} | "
                   f"{gap} ({pct(gap, len(ps))}) | {ger} ({pct(ger, len(ps))}) |")
    out += ["", "Level gap: the job asks for clearly more experience (a senior job for a junior, or at least 2 "
            "years more than the CV has) or is a junior job for a senior. German gap: the job requires a higher "
            "German level than the CV has. For good pairs the script picks jobs without gaps first.", ""]

    out += ["## How often each job is used", ""]
    counts = [uses.get(j["refnr"], 0) for j in jobs]
    hist = Counter()
    for k in counts:
        hist["0" if k == 0 else "1-3" if k <= 3 else "4-6" if k <= 6 else "7-9" if k <= 9 else "10-12" if k <= 12 else "13-15"] += 1
    out += [f"- uses per job ad (all {len(jobs)}): min {min(counts)}, median {statistics.median(counts):.0f}, "
            f"mean {statistics.mean(counts):.1f}, max {max(counts)}", "",
            "| uses | job ads |", "|---|---|"] + [f"| {k} | {hist[k]} |" for k in ("0", "1-3", "4-6", "7-9", "10-12", "13-15")]
    unused = [j for j in jobs if j["refnr"] not in uses]
    if unused:
        out += ["", f"Not used ({len(unused)}):", ""]
        for j in unused:
            why = "no skills in the ad" if not (j["_must"] or j["_nice"]) else "no CV fits any rule"
            out.append(f"- {j['title'][:70]} ({j['_field']}; {why}; skills: {', '.join((j['_must'] + j['_nice'])[:6])})")
    out += ["", "| job field | job ads | pairs | uses per job (mean) | good | medium | bad |", "|---|---|---|---|---|---|---|"]
    jf = Counter(j["_field"] for j in jobs)
    for f in FIELDS + [OTHER]:
        ps = [p for p in pairs if p["job_field"] == f]
        v = Counter(p["expected_fit"] for p in ps)
        out.append(f"| {f} | {jf[f]} | {len(ps)} | {len(ps) / jf[f]:.1f} | {v['good']} | {v['medium']} | {v['bad']} |")
    by = Counter(j["_field_by"] for j in jobs)
    out += ["", f"Job field from the title: {by['title']} ads, from the skills: {by['skills']}, from the ad category "
            f"(too few skills to tell): {by['category']}.", ""]
    out += ["| ad category (search word) | " + " | ".join(FIELDS + [OTHER]) + " |", "|---" * (len(FIELDS) + 2) + "|"]
    conf = Counter((j["category"], j["_field"]) for j in jobs)
    for cat in FIELDS:
        out.append(f"| {cat} | " + " | ".join(str(conf[cat, f]) for f in FIELDS + [OTHER]) + " |")

    out += ["", "## Train / test", "", "| | CVs | messy CVs | pairs | good | medium | bad |", "|---|---|---|---|---|---|---|"]
    for s in ("train", "test"):
        cs = [c for c in cards if split[c["cv_id"]] == s]
        ps = [p for p in pairs if p["split"] == s]
        v = Counter(p["expected_fit"] for p in ps)
        m = sum(c["messy"] for c in cs)
        out.append(f"| {s} | {len(cs)} | {m} ({pct(m, len(cs))}) | {len(ps)} | {v['good']} | {v['medium']} | {v['bad']} |")
    out += ["", "| CV field / level | train | test |", "|---|---|---|"]
    for f in FIELDS:
        a = sum(split[c["cv_id"]] == "train" and c["field"] == f for c in cards)
        b = sum(split[c["cv_id"]] == "test" and c["field"] == f for c in cards)
        out.append(f"| {f} | {a} | {b} |")
    for lv in ("junior", "mid", "senior"):
        a = sum(split[c["cv_id"]] == "train" and c["level"] == lv for c in cards)
        b = sum(split[c["cv_id"]] == "test" and c["level"] == lv for c in cards)
        out.append(f"| {lv} | {a} | {b} |")
    a = sum(split[c["cv_id"]] == "train" and c["career_changer"] for c in cards)
    b = sum(split[c["cv_id"]] == "test" and c["career_changer"] for c in cards)
    out.append(f"| career changers | {a} | {b} |")
    test_jobs = {p["job_refnr"] for p in pairs if p["split"] == "test"}
    train_jobs = {p["job_refnr"] for p in pairs if p["split"] == "train"}
    out += ["", f"No CV is in both. Job ads are shared: {len(test_jobs)} job ads are in test pairs, "
            f"{len(test_jobs & train_jobs)} of them also in train pairs (the split is by CV only).", ""]
    return "\n".join(out)


def pick_examples(pairs):
    """One test pair per fit, from three different CV fields."""
    rng = random.Random(SEED + 3)
    out, fields = [], set()
    for fit, want in (("good", "same"), ("medium", "close"), ("bad", "far")):
        options = [p for p in pairs if p["split"] == "test" and p["expected_fit"] == fit and p["field_relation"] == want
                   and p["cv_field"] not in fields and p["level_gap"] == "none" and not p["cv_messy"]
                   and (fit != "good" or (p["skill_match"] >= 0.6 and len(p["matched_skills"]) >= 4)) and (fit != "bad" or p["job_field"] != OTHER)]
        p = rng.choice(options)
        fields.add(p["cv_field"])
        out.append(p)
    return out


def example_text(p, cvs, jobs):
    job = next(j for j in jobs if j["refnr"] == p["job_refnr"])
    cv = cvs[p["cv_id"]]
    desc = job["full_description"].strip()
    if len(desc) > 1500:
        desc = desc[:1500].rsplit("\n", 1)[0] + "\n[...]"
    lines = [f"## {p['pair_id']}: expected_fit **{p['expected_fit']}**", "",
             f"- CV: {p['cv_id']}, {p['cv_field']}, {p['cv_level']}, {cv['experience_years']} years, "
             f"German {cv['german_level']}, target role {p['cv_target_role']}",
             f"- job: {job['title']} ({job['employer']}, {job['city']}); field {p['job_field']} "
             f"(category {p['job_category']}), seniority {job['seniority']}, German {job['german_level']} {job['german_required']}",
             f"- field: {p['field_relation']}; skill match: {p['skill_match']:.0%} "
             f"(on the CV: {', '.join(p['matched_skills']) or 'none'}; missing: {', '.join(p['missing_skills']) or 'none'})",
             f"- level gap: {p['level_gap']}; German gap: {p['german_gap']}", "",
             "### Job ad", "",
             f"Must have: {', '.join(job['_must']) or '-'}  ",
             f"Nice to have: {', '.join(job['_nice']) or '-'}", "", "```text", desc, "```", "",
             "### CV", "", cv["cv_text"], ""]
    return "\n".join(lines)


def main():
    cards, cvs, jobs = load()
    cands = candidates(cards, jobs)
    picked = Assigner(cards, jobs, cands, random.Random(SEED)).run()
    split = split_cvs(cards)
    pairs = make_pairs(cards, jobs, cands, picked, split)
    problems = check(pairs, cards, jobs, split)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(PAIRS_FILE, "w", encoding="utf-8") as f:
        for p in pairs:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    text = report(pairs, cards, jobs, cands, split, problems)
    REPORT_FILE.write_text(text + "\n", encoding="utf-8")
    examples = pick_examples(pairs)
    EXAMPLES_FILE.write_text("# Three example pairs (test set)\n\n" +
                             "\n".join(example_text(p, cvs, jobs) for p in examples), encoding="utf-8")
    print(text)
    print(f"\nWritten: {PAIRS_FILE.relative_to(ROOT)}, {REPORT_FILE.relative_to(ROOT)}, "
          f"{EXAMPLES_FILE.relative_to(ROOT)} ({', '.join(p['pair_id'] for p in examples)})")
    if problems:
        sys.exit(1)


if __name__ == "__main__":
    main()
