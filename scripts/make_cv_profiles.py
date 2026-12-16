#!/usr/bin/env python3
"""Make 1,200 fake CV profile cards: the plan for each CV (who, what, where, when), not the CV text.

Reads   data/extracted/jobs_final.jsonl   skill and city names, with how many ads name them (read only)
        scripts/cv_profile_lists.py        names, fake companies, skill stacks, task templates
Writes  data/cvs/cv_profiles.jsonl         one card per line
        data/cvs/example_cards.md          5 cards to read by eye

    python3 scripts/make_cv_profiles.py                           make, check and count the cards
    python3 scripts/make_cv_profiles.py --show cv_0007 cv_0123    print cards from the file

Two batches of 600 with the same mix and their own fixed seed; 200 cards of batch 2 are "messy".
No API calls. The random seeds are fixed, so every run writes the same file.
"""

import argparse
import json
import math
import random
import string
import sys
from collections import Counter
from pathlib import Path

import cv_profile_lists as L

ROOT = Path(__file__).resolve().parent.parent
JOBS_FILE = ROOT / "data" / "extracted" / "jobs_final.jsonl"
OUT_DIR = ROOT / "data" / "cvs"
OUT_FILE = OUT_DIR / "cv_profiles.jsonl"
EXAMPLES_FILE = OUT_DIR / "example_cards.md"

SEED = 42
# Each batch has the full mix below (groups, levels, German levels) and its own random seed, so the
# people differ. Batch 1 is the first 600 cards and stays exactly as it was; batch 2 adds 600 more,
# 200 of them "messy" (see MESSY_ITEMS).
BATCHES = [{"seed": SEED, "messy": 0, "more_names": False}, {"seed": 2027, "messy": 200, "more_names": True}]
NOW = 2026 * 12 + 11  # December 2026: the last month of every card, written "present"
OLDEST = 1990 * 12

# ---------------------------------------------------------------- the mix
GROUPS = {"Frontend": 100, "Backend": 100, "Mobile": 90, "Fullstack": 90, "Data / AI": 90, "DevOps": 90,
          "Career changer": 40}
CHANGER = "Career changer"
LEVELS = ("junior", "mid", "senior")
LEVEL_SHARE = {"junior": 0.40, "mid": 0.35, "senior": 0.25}
CHANGER_LEVELS = {"junior": 24, "mid": 12, "senior": 4}  # counted in the 40/35/25 above
CHANGER_FIELDS = {"Frontend": 10, "Fullstack": 9, "Data / AI": 8, "Backend": 6, "DevOps": 5, "Mobile": 2}
GERMAN_LEVELS = {"B1": 75, "B2": 105, "C1": 120, "C2": 70, "native": 230}  # half B1-C1, half C2/native
LEVEL_YEARS = {"junior": (0, 2), "mid": (3, 4), "senior": (5, 99)}  # completed years of paid IT work
SKILL_COUNT = {"junior": (5, 9), "mid": (8, 13), "senior": (11, 17)}
JUNIOR_MAX_MONTHS = 36  # a job title with "Junior" only for a job of at most 3 years
SENIOR_YEARS = {5: 14, 6: 13, 7: 12, 8: 11, 9: 9, 10: 8, 11: 7, 12: 6, 13: 5, 14: 4, 15: 3, 16: 3, 17: 2, 18: 2,
                19: 1, 20: 1}
METHODS = ("Agile", "Scrum", "Kanban")
EN_CV = {"B1": 0.75, "B2": 0.50, "C1": 0.20, "C2": 0.05, "native": 0.03}  # chance of an English CV
BE_LANGS = ["Java", "Kotlin", "Python", "C#", "PHP", "Go", "TypeScript"]
PRIMARY = {  # skills that describe a job best, for its "tech" line
    "Frontend": ["fe", "fe_lang", "style", "fe_test", "api", "state"],
    "Backend": ["be", "be_lang", "db", "api", "queue", "cloud"],
    "Mobile": ["m_lang", "m_ui", "api", "m_arch", "m_async"],
    "Fullstack": ["fe", "fe_lang", "be", "be_lang", "db", "api"],
    "Data / AI": ["ml", "pydata", "bigdata", "dwh", "bi", "genai_fw", "llm_api", "cloud"],
    "DevOps": ["k8s", "cloud", "iac", "ci", "monitor", "script"],
}
DEGREE_RANK = {"phd": 5, "master": 4, "bachelor": 3, "ausbildung": 2}
FMT = string.Formatter()

# Messy CVs: like many real CVs, less tidy. A messy card gets 1-3 of these items, each as one of its
# variants. The card only names the features; step 6 (make_cvs.py) carries them out.
MESSY_ITEMS = {
    "typos": ["typos"],                                            # small typos in normal words (added in code)
    "dates": ["year_only_dates", "mixed_date_formats"],            # 2021 – 2023 / 03/2021, März 2021, 2021
    "sections": ["unusual_section_order", "no_section_titles"],
    "skills": ["long_skill_list"],                                 # one skill per line, unsorted: looks long
    "languages": ["mixed_languages"],                              # German and English in one CV
    "tasks": ["short_tasks", "no_old_job_tasks"],                  # 2-5 word tasks / an old job without tasks
}
MESSY_FEATURES = [f for variants in MESSY_ITEMS.values() for f in variants]
MESSY_COUNT = {1: 35, 2: 40, 3: 25}  # how many items a messy card gets


# ---------------------------------------------------------------- small helpers
def ym(i):
    return f"{i // 12:04d}-{i % 12 + 1:02d}"


def to_str(i):
    return "present" if i == NOW else ym(i)


def parse(s):
    if s == "present":
        return NOW
    y, m = s.split("-")
    return int(y) * 12 + int(m) - 1


def gendered(text, g):
    """'Koch|Köchin' -> one form; 'Entwickler{in}' -> 'Entwickler' / 'Entwicklerin'."""
    if "|" in text:
        male, female = text.split("|", 1)
        text = female if g == "f" else male
    return text.replace("{in}", "in" if g == "f" else "")


def keys_of(text):
    return [f for _, f, _, _ in FMT.parse(text) if f]


def load_jobs():
    skills, cities = Counter(), Counter()
    with JOBS_FILE.open(encoding="utf-8") as f:
        for line in f:
            ad = json.loads(line)
            for s in dict.fromkeys(ad["must_have_skills"] + ad["nice_to_have_skills"]):
                skills[s] += 1
            cities[ad["city"]] += 1
    return skills, cities


def check_lists(skill_counts):
    """Stop if a skill in the lists is not in the job ads, or a template has different keys in de/en."""
    names = set(L.GENERAL_POOL) | set(L.SINCE)
    for stacks in L.STACKS.values():
        for st in stacks.values():
            for item in st["core"] + st["pool"]:
                names.update([item] if isinstance(item, str) else item[:1] if isinstance(item, tuple) else item)
    for pool in L.FIELD_POOL.values():
        names.update(pool)
    for members in L.TAGS.values():
        names.update(members)
    for d in (L.FE_LANG, L.BE_LANG):
        for k, v in d.items():
            names.update([k, *v])
    for m in L.MOBILE.values():
        names.update(m["lang"] + m["ui"])
    templates = (L.GENERIC_TASKS + L.LEAD_TASKS + L.INTERN_GENERIC
                 + [t for pool in L.FIELD_TASKS.values() for t in pool]
                 + [t for pool in L.INTERN_TASKS.values() for t in pool]
                 + [t for pool in L.PROJECTS.values() for t in pool])
    for t in templates:
        names.update(n for n in t["needs"] if n not in METHODS)
        if sorted(keys_of(t["de"])) != sorted(keys_of(t["en"])):
            sys.exit(f"template keys differ between German and English: {t['de']!r}")
    for cert in L.CERTS:
        names.update(n for n in cert[1] if n not in METHODS)
    missing = sorted(n for n in names if n not in skill_counts)
    if missing:
        sys.exit(f"{len(missing)} skill names are not in {JOBS_FILE.name}: {', '.join(missing)}")


def largest_remainder(total, sizes):
    """Split total over the keys of sizes, in proportion, as whole numbers."""
    whole = sum(sizes.values())
    raw = {k: total * v / whole for k, v in sizes.items()}
    out = {k: int(v) for k, v in raw.items()}
    order = sorted(sizes, key=lambda k: (-(raw[k] - out[k]), list(sizes).index(k)))
    for k in order[: total - sum(out.values())]:
        out[k] += 1
    return out


def level_quotas():
    """group -> level -> count: exactly 40/35/25 over the 600 cards of a batch, career changers fixed."""
    regular = {g: n for g, n in GROUPS.items() if g != CHANGER}
    total = sum(GROUPS.values())
    junior = largest_remainder(round(total * LEVEL_SHARE["junior"]) - CHANGER_LEVELS["junior"], regular)
    mid = largest_remainder(round(total * LEVEL_SHARE["mid"]) - CHANGER_LEVELS["mid"], regular)
    quotas = {g: {"junior": junior[g], "mid": mid[g], "senior": n - junior[g] - mid[g]} for g, n in regular.items()}
    quotas[CHANGER] = dict(CHANGER_LEVELS)
    return quotas


# ---------------------------------------------------------------- the card maker
class Maker:
    def __init__(self, rng, skill_counts, city_counts, names, more_names=False):
        self.rng = rng
        self.more_names = more_names  # also use L.MORE_NAMES (batch 2 on)
        self.counts = skill_counts
        self.city_w = {c: max(city_counts.get(c, 0), 4) for c in L.GERMAN_CITIES}
        self.names = names  # shared by all batches: no two cards have the same name

    def pick(self, weights):
        keys = list(weights)
        return self.rng.choices(keys, weights=[weights[k] for k in keys])[0]

    def chance(self, p):
        return self.rng.random() < p

    def german_city(self):
        return self.pick(self.city_w)

    # ------------------------------------------------------------ one card
    def make(self, group, level, german, changer_field):
        rng = self.rng
        changer = group == CHANGER
        field = changer_field if changer else group
        c = {"group": group, "field": field, "level": level, "changer": changer, "german": german}
        self.refs, self.used_t, self.companies = {}, set(), set()
        self.stack = None

        # person
        if german == "native":
            c["background"] = "german_heritage" if self.chance(0.15) else "german"
        elif german == "C2":
            c["background"] = "international_in_germany"
        else:
            abroad_p = {"B1": 0.30, "B2": 0.20}.get(german, 0)
            c["background"] = ("international_abroad" if not changer and self.chance(abroad_p)
                               else "international_in_germany")
        c["intl"] = c["background"].startswith("international")
        c["g"] = "f" if self.chance(0.4) else "m"
        if c["background"] == "german":
            c["origin"], name_country = "Germany", "Germany"
        elif c["background"] == "german_heritage":
            c["origin"], name_country = "Germany", self.pick(L.HERITAGE)
        else:
            c["origin"] = name_country = self.pick({k: v["weight"] for k, v in L.COUNTRIES.items()})
        c["name_country"] = name_country
        c["name"] = self.make_name(name_country, c["g"])
        if c["background"] == "international_abroad":
            c["city"], c["country"] = rng.choice(L.COUNTRIES[c["origin"]]["cities"]), c["origin"]
        else:
            c["city"], c["country"] = self.german_city(), "Germany"

        # languages and CV style come first: tasks and titles are written in the CV language
        c["english"] = self.english_level(c)
        c["cv_language"] = "en" if self.chance(EN_CV[german] + (0.1 if c["country"] != "Germany" else 0)) else "de"

        # skills
        stacks = (L.CHANGER_STACKS[field] if changer
                  else {k: v["weight"] for k, v in L.STACKS[field].items()})
        c["stack"] = self.stack = self.pick(stacks)
        c["skills"] = self.make_skills(field, c["stack"], level, changer)
        c["methods"] = self.make_methods(level)
        family = L.TITLES[field].get(c["stack"], []) + L.TITLES[field].get("*", [])
        c["titles"], c["title"] = family, rng.choice(family)

        # work history
        segs = self.plan_changer(c) if changer else self.plan_regular(c)
        segs = self.layout(segs)
        self.fill(c, segs)
        c["projects"] = self.make_projects(c)
        c["certificates"] = self.make_certificates(c)
        c["german_certificate"] = self.german_certificate(c)
        c["other_languages"] = self.other_languages(c)
        c["cv_length"], c["cv_format"] = self.cv_style(c)
        return self.output(c)

    def make_name(self, country, g):
        data = L.GERMANY if country == "Germany" else L.COUNTRIES[country]
        firsts, lasts = data[g], data["last"]
        if self.more_names and country in L.MORE_NAMES:
            firsts, lasts = firsts + L.MORE_NAMES[country][g], lasts + L.MORE_NAMES[country]["last"]
        for _ in range(200):
            full = f"{self.rng.choice(firsts)} {gendered(self.rng.choice(lasts), g)}"
            if full not in self.names:
                self.names.add(full)
                return full
        sys.exit(f"ran out of names for {country}")

    def english_level(self, c):
        if c["intl"] and L.COUNTRIES[c["origin"]]["english"] == "high":
            return self.pick({"C1": 40, "C2": 60})  # English is an official language there
        if c["changer"]:
            return self.pick({"B2": 50, "C1": 40, "C2": 10})
        if c["intl"]:
            return self.pick({"B2": 25, "C1": 50, "C2": 25})
        return self.pick({"B2": 35, "C1": 50, "C2": 15})

    def other_languages(self, c):
        out = []
        if c["intl"]:
            out.append({"language": L.COUNTRIES[c["origin"]]["language"], "level": "native"})
        elif c["background"] == "german_heritage":
            out.append({"language": L.COUNTRIES[c["name_country"]]["language"],
                        "level": self.rng.choice(["native", "native", "C1", "B2"])})
        if self.chance(0.25):
            have = {o["language"] for o in out}
            extra = [x for x in L.OTHER_LANGUAGES if x not in have]
            out.append({"language": self.rng.choice(extra), "level": self.rng.choice(["A2", "B1", "B2"])})
        return out

    def german_certificate(self, c):
        if not c["intl"]:
            return None
        lvl = c["german"]
        if lvl == "C2":
            return "Goethe-Zertifikat C2 (GDS)" if self.chance(0.3) else None
        if not self.chance(0.6):
            return None
        options = {"B1": ["Goethe-Zertifikat B1", "telc Deutsch B1"],
                   "B2": ["Goethe-Zertifikat B2", "telc Deutsch B2"],
                   "C1": ["Goethe-Zertifikat C1", "telc Deutsch C1 Hochschule", "TestDaF (TDN 4)"]}[lvl]
        if lvl == "C1" and c["path"] in ("master_de", "bachelor_de"):
            options.append("DSH-2")
        return self.rng.choice(options)

    def cv_style(self, c):
        long_p = 0.5 if c["changer"] else {"junior": 0.25, "mid": 0.5, "senior": 0.7}[c["level"]]
        length = "long" if self.chance(long_p) else "short"
        early = c["changer"] or c["level"] == "junior"
        w = {"classic_table": 30 if length == "short" else 35, "modern_profile": 25 if length == "short" else 30,
             "skills_first": (25 if length == "short" else 15) if early else (8 if length == "short" else 5),
             "europass": 15 if c["intl"] else 2}
        if length == "short":
            w["compact_one_page"] = 30
        else:
            w["project_list"] = {"senior": 30, "mid": 10}.get(c["level"], 0) if not c["changer"] else 0
        return length, self.pick(w)

    # ------------------------------------------------------------ skills
    def make_skills(self, field, stack, level, changer):
        rng = self.rng
        st = L.STACKS[field][stack]
        skills = []
        for item in st["core"]:
            if isinstance(item, list):
                s = rng.choice(item)
            elif isinstance(item, tuple):
                s = item[0] if self.chance(item[1]) else None
            else:
                s = item
            if s and s not in skills:
                skills.append(s)
        if self.chance(0.75) and "Git" not in skills:
            skills.append("Git")
        lo, hi = SKILL_COUNT[level]
        if changer and level == "junior":
            hi = 8
        target = rng.randint(lo, hi)

        def w(s):
            return 1 + math.log1p(self.counts[s])

        pool = {}
        for factor, names in ((3, st["pool"]), (1.5, L.FIELD_POOL[field]), (0.8, L.GENERAL_POOL)):
            for s in names:
                if s not in skills:
                    pool[s] = pool.get(s, 0) + factor * w(s)
        while len(skills) < target and pool:
            s = self.pick(pool)
            skills.append(s)
            del pool[s]
        return skills

    def make_methods(self, level):
        if not self.chance({"junior": 0.35, "mid": 0.5, "senior": 0.6}[level]):
            return []
        return list(self.pick({("Agile",): 30, ("Scrum",): 30, ("Agile", "Scrum"): 20, ("Kanban",): 10,
                               ("Agile", "Kanban"): 5, ("Scrum", "Kanban"): 5}))

    # ------------------------------------------------------------ planning: segments in time order
    # A segment is one block of time: edu, job, intern, non_it, hole (unlisted, a few weeks) or gap (listed).
    # Student jobs during studies are "inner" segments of their edu segment.
    def hole(self, lo, hi):
        return {"kind": "hole", "months": self.rng.randint(lo, hi)}

    def slot(self, lo, hi, reasons, move=False, end=False):
        """A hole that may become a listed gap."""
        return {"kind": "hole", "months": self.rng.randint(lo, hi), "slot": True, "reasons": reasons,
                "move": move, "end": end}

    def to_gap(self, seg, reasons=None):
        seg.update(kind="gap", months=self.rng.randint(2, 6), reason=self.rng.choice(reasons or seg["reasons"]))

    def plan_months(self, level, changer):
        rng = self.rng
        if changer:
            return rng.randint(*{"junior": (4, 35), "mid": (36, 59), "senior": (60, 84)}[level])
        if level == "junior":
            y = self.pick({0: 30, 1: 35, 2: 35})
            if y == 0:
                return 0 if self.chance(0.5) else rng.randint(3, 11)
            return 12 * y + rng.randint(0, 11)
        if level == "mid":
            return rng.randint(36, 59)
        return 12 * self.pick(SENIOR_YEARS) + rng.randint(0, 11)

    def split(self, total, n, min_each):
        """total months in n random parts of at least min_each (less if total is too small)."""
        min_each = min(min_each, total // n)
        rest = total - n * min_each
        weights = [self.rng.uniform(0.5, 1.5) for _ in range(n)]
        parts = [min_each + math.floor(rest * w / sum(weights)) for w in weights]
        for i in range(total - sum(parts)):
            parts[i % n] += 1
        return parts

    def job_durations(self, level, months, changer):
        if months == 0:
            return []
        if level == "junior":
            n = 1
        elif level == "mid":
            n = (1 if self.chance(0.6) else 2) if changer else (1 if self.chance(0.45) else 2)
        else:
            n = 2 if changer else self.pick({2: 35, 3: 40, 4: 25})
        return self.split(months, n, 6 if changer else 10)

    def job_seg(self, months):
        return {"kind": "job", "jtype": "job", "months": months, "abroad": False, "lead": False}

    def intern_seg(self, itype, lo, hi, abroad=False, during=True):
        return {"kind": "intern", "itype": itype, "months": self.rng.randint(lo, hi), "abroad": abroad,
                "during": during}

    def choose_path(self, c):
        f, lvl = c["field"], c["level"]
        if c["background"] in ("german", "german_heritage"):
            w = {"de_bachelor": 32, "de_master": 28, "de_ausbildung": 14, "de_dropout": 12, "self_taught": 8,
                 "german_abroad": 4}
            if f == "DevOps":
                w["de_ausbildung"] = 26
            if f == "Data / AI":
                w.update(de_master=40, de_ausbildung=5, self_taught=3)
                if lvl != "junior":
                    w["de_phd"] = 8
            if f in ("Frontend", "Mobile"):
                w.update(self_taught=12, de_dropout=14)
            return self.pick(w)
        if c["background"] == "international_abroad":
            return self.pick({"abroad_degree": 88, "none": 12})
        if c["german"] == "C2":
            return self.pick({"bachelor_de": 50, "master_de": 40, "abroad_degree": 10 if lvl == "senior" else 0})
        w = {"abroad_degree": 52, "master_de": 35, "bachelor_de": 4, "none": 5}
        if f == "Data / AI" and lvl != "junior":
            w["phd"] = 4
        return self.pick(w)

    def edu_seg(self, etype, title, school, city, country, months, rng_, snap, it=True, finished=True):
        return {"kind": "edu", "etype": etype, "title": title, "school": school, "city": city, "country": country,
                "months": months, "range": rng_, "snap": snap, "it": it, "finished": finished, "inner": []}

    def uni_de(self, c, etype):
        rng = self.rng
        if etype != "bachelor" and "uni" in c and self.chance(0.5):
            school, city = c["uni"]
        else:
            school, city = rng.choice(L.GERMAN_UNIS)
        c["uni"] = (school, city)
        de, en, it = c["subject"]
        if etype == "bachelor":
            return self.edu_seg("bachelor", (f"B.Sc. {de}", f"B.Sc. {en}"), school, city, "Germany",
                                rng.randint(36, 44), (36, 48), [10, 4], it)
        if etype == "master":
            return self.edu_seg("master", (f"M.Sc. {de}", f"M.Sc. {en}"), school, city, "Germany",
                                rng.randint(22, 28), (18, 30), [10, 4], it)
        return self.edu_seg("phd", (f"Promotion (Dr. rer. nat.) in {de}", f"PhD in {en}"), school, city, "Germany",
                            rng.randint(42, 60), (36, 66), [10, 4, 1, 7], it)

    def uni_abroad(self, c, etype):
        rng = self.rng
        k = L.COUNTRIES[c["origin"]]
        school, city = rng.choice(k["unis"])
        subj = c["abroad_subject"]
        it = subj not in L.NON_IT_SUBJECTS
        if etype == "bachelor":
            title, base = k["bachelor"]
            return self.edu_seg("bachelor", (f"{title} {subj}",) * 2, school, city, c["origin"],
                                base + rng.randint(0, 4), (base - 2, base + 8), k["term"], it)
        title, base = k["master"]
        return self.edu_seg("master", (f"{title} {subj}",) * 2, school, city, c["origin"],
                            base + rng.randint(0, 4), (base - 2, base + 8), k["term"], it)

    def education(self, c, path):
        """Education segments for a path, in time order."""
        rng = self.rng
        c["subject"] = rng.choice(L.SUBJECTS[c["field"]])
        c["abroad_subject"] = rng.choice(L.ABROAD_SUBJECTS[c["field"]])
        if path == "de_bachelor" or path == "bachelor_de":
            return [self.uni_de(c, "bachelor")]
        if path == "de_master":
            return [self.uni_de(c, "bachelor"), self.uni_de(c, "master")]
        if path == "de_phd":
            return [self.uni_de(c, "bachelor"), self.uni_de(c, "master"), self.uni_de(c, "phd")]
        if path == "de_ausbildung":
            de, en = L.AUSBILDUNG.get(c["field"], L.AUSBILDUNG["default"])
            ind = self.pick({i["key"]: i["weight"] for i in L.INDUSTRIES if i["key"] != "agency"})
            ind = next(i for i in L.INDUSTRIES if i["key"] == ind)
            company = self.company(ind)
            seg = self.edu_seg("ausbildung", (f"Ausbildung: {gendered(de, c['g'])}", f"Apprenticeship: {en}"),
                               company, self.german_city(), "Germany", rng.randint(30, 36), (30, 42), [8, 9])
            self.refs["ausbildung"] = (company, ind, seg["city"])
            return [seg]
        if path == "de_dropout":
            school, city = rng.choice(L.GERMAN_UNIS)
            de, en, it = c["subject"]
            return [self.edu_seg("dropout", (f"Studium {de} (ohne Abschluss)", f"{en} studies (not completed)"),
                                 school, city, "Germany", rng.randint(12, 36), (10, 40), [10, 4], it, False)]
        if path == "german_abroad":
            school, city, country = rng.choice(L.ABROAD_UNIS_FOR_GERMANS)
            de, en, it = c["subject"]
            if self.chance(0.6):
                master = self.edu_seg("master", (f"M.Sc. {en}",) * 2, school, city, country,
                                      rng.randint(20, 26), (12, 30), [9, 10], it)
                return [self.uni_de(c, "bachelor"), master]
            return [self.edu_seg("bachelor", (f"B.Sc. {en}",) * 2, school, city, country,
                                 rng.randint(36, 44), (36, 48), [9, 10], it)]
        if path == "abroad_degree":
            if self.chance(0.65):
                return [self.uni_abroad(c, "bachelor")]
            return [self.uni_abroad(c, "bachelor"), self.uni_abroad(c, "master")]
        if path in ("master_de", "phd"):
            # the German degree keeps the subject of the degree from abroad
            subj = c["abroad_subject"]
            c["subject"] = next((s for s in L.SUBJECTS[c["field"]] if s[1] == subj),
                                (subj, subj, subj not in L.NON_IT_SUBJECTS))
            if path == "master_de":
                return [self.uni_abroad(c, "bachelor"), self.uni_de(c, "master")]
            return [self.uni_abroad(c, "bachelor"), self.uni_abroad(c, "master"), self.uni_de(c, "phd")]
        if path == "none" and self.chance(0.5):
            k = L.COUNTRIES[c["origin"]]
            school, city = rng.choice(k["unis"])
            subj = c["abroad_subject"]
            return [self.edu_seg("dropout", (f"{subj} (ohne Abschluss)", f"{subj} (not completed)"), school, city,
                                 c["origin"], rng.randint(12, 30), (10, 40), k["term"], True, False)]
        return []

    def plan_regular(self, c):
        rng = self.rng
        lvl = c["level"]
        path = c["path"] = self.choose_path(c)
        months = self.plan_months(lvl, False)
        if path in ("self_taught", "none") and months == 0:
            months = rng.randint(3, 11)  # no degree and no job: nothing to put on a CV
        c["experience_months"] = months
        jobs = [self.job_seg(d) for d in self.job_durations(lvl, months, False)]
        if c["background"] == "international_abroad":
            for j in jobs:
                j["abroad"] = True
        elif c["intl"] and path in ("abroad_degree", "none") and len(jobs) >= 2:
            for j in jobs[: 1 if len(jobs) == 2 else rng.randint(1, len(jobs) - 1)]:
                j["abroad"] = True
        if jobs and lvl == "senior":
            if months >= 84 and self.chance(0.45):
                jobs[-1]["lead"] = True
            elif self.chance(0.12):
                jobs[-1]["jtype"] = "freelance"

        edu = self.education(c, path)
        between = None  # bachelor abroad -> job abroad -> master in Germany
        if path == "master_de" and len(jobs) >= 2 and self.chance(0.35):
            between = jobs.pop(0)
            between["abroad"] = True

        # student jobs during the last bachelor/master
        uni = [e for e in edu if e["etype"] in ("bachelor", "master")]
        if uni:
            last = uni[-1]
            studied_abroad = last["country"] != "Germany"
            p_ws = {"junior": 0.6, "mid": 0.35, "senior": 0.2}[lvl]
            p_in = {"junior": 0.5, "mid": 0.3, "senior": 0.15}[lvl]
            if months == 0:
                p_ws, p_in = 0.75, 0.6
            if self.chance(p_in):  # Germans who studied abroad do their internship at home
                last["inner"].append(self.intern_seg("internship", 3, 6, studied_abroad and c["intl"]))
            if not studied_abroad and self.chance(p_ws):
                last["inner"].append(self.intern_seg("werkstudent", 6, 24))
                if jobs and not jobs[0]["abroad"] and self.chance(0.3):
                    jobs[0]["same_company"] = "werkstudent"
        if path == "de_ausbildung" and jobs and self.chance(0.5):
            jobs[0]["same_company"] = "ausbildung"
        seq_intern = None
        if lvl == "junior" and path != "de_ausbildung" and (
                self.chance(0.2) or (months == 0 and not any(e["inner"] for e in edu))):
            seq_intern = self.intern_seg("internship", 3, 6, c["background"] == "international_abroad", False)

        segs = []
        if between:
            segs += [edu[0], self.hole(0, 3), between, self.slot(0, 3, L.GAP_REASONS_MOVE, move=True), edu[1]]
        else:
            for i, e in enumerate(edu):
                if i:
                    segs.append(self.hole(0, 3))
                segs.append(e)
        edu_abroad = bool(edu) and edu[-1]["country"] != "Germany"
        if seq_intern:
            if segs:
                segs.append(self.hole(0, 3))
            segs.append(seq_intern)
        for i, j in enumerate(jobs):
            if i == 0 and segs:
                move = c["background"] == "international_in_germany" and edu_abroad and not j["abroad"]
                segs.append(self.slot(0, 3, L.GAP_REASONS_MOVE if move else L.GAP_REASONS, move=move))
            elif i:
                move = jobs[i - 1]["abroad"] and not j["abroad"]
                segs.append(self.slot(0, 1, L.GAP_REASONS_MOVE if move else L.GAP_REASONS, move=move))
            segs.append(j)
        segs.append(self.slot(0, 0 if jobs else 3, L.GAP_REASONS_END if jobs else L.GAP_REASONS_END_NO_JOB,
                              end=True))
        self.place_gaps(segs, 0.15)
        return segs

    def plan_changer(self, c):
        rng = self.rng
        c["path"] = "career_changer"
        field = c["field"]
        old = self.pick({j["key"]: 1 + 3 * j["fields"].count(field) for j in L.NON_IT_JOBS})
        old = c["old_job"] = next(j for j in L.NON_IT_JOBS if j["key"] == old)
        segs = []
        if c["intl"] and old["edu_abroad"]:
            etype, title = old["edu_abroad"]
            k = L.COUNTRIES[c["origin"]]
            school, city = rng.choice(k["unis"])
            segs += [self.edu_seg(etype, (title, title), school, city, c["origin"], rng.randint(36, 48), (36, 52),
                                  k["term"], it=False), self.hole(0, 2)]
        elif not c["intl"] and old["edu_de"]:
            etype, de, en, lo, hi = old["edu_de"]
            if etype == "ausbildung":
                school, city = self.fill_name(rng.choice(old["employers"])), self.german_city()
                self.refs["old_training"] = school
            else:
                school, city = rng.choice(L.GERMAN_UNIS)
            snap = [8, 9] if etype == "ausbildung" else [10, 4]
            segs += [self.edu_seg(etype, (gendered(de, c["g"]), en), school, city, "Germany", rng.randint(lo, hi),
                                  (lo, hi + 6), snap, it=False), self.hole(0, 2)]
        n_old = 1 if self.chance(0.65) else 2
        for i, d in enumerate(self.split(rng.randint(24, 96 if c["level"] == "junior" else 120), n_old, 12)):
            if i:
                segs.append(self.hole(0, 1))
            segs.append({"kind": "non_it", "months": d, "abroad": c["intl"] and bool(old["edu_abroad"])})
        if c["intl"] and old["edu_abroad"]:
            switch = self.slot(0, 1, L.GAP_REASONS_MOVE, move=True)
        else:
            switch = self.slot(0, 1, [("Berufliche Neuorientierung", "Career reorientation")])
        if self.chance(0.7 if switch["move"] else 0.3):
            self.to_gap(switch)
        switch["slot"] = False  # decided here, not again in place_gaps
        segs.append(switch)

        key = self.pick(L.RETRAIN_BY_FIELD[field])
        spec = c["retraining"] = L.RETRAINING[key]
        months = rng.randint(*spec["months"])
        retr = self.edu_seg("retraining", (gendered(spec["de"], c["g"]), spec["en"]),
                            self.fill_name(rng.choice(spec["providers"])), c["city"], "Germany", months,
                            (months, months), None, it=True)
        retr["ihk"] = spec["ihk"]
        retr["inner_offset"] = 10
        if spec["praktikum"]:
            retr["inner"].append(self.intern_seg("internship", *spec["praktikum"]))
        segs.append(retr)
        if not spec["praktikum"] and self.chance(0.35):
            segs += [self.hole(0, 1), self.intern_seg("internship", 2, 4, during=False)]

        months = c["experience_months"] = self.plan_months(c["level"], True)
        jobs = [self.job_seg(d) for d in self.job_durations(c["level"], months, True)]
        if spec["praktikum"] and self.chance(0.4):
            jobs[0]["same_company"] = "praktikum"
        for i, j in enumerate(jobs):
            segs.append(self.slot(0, 3 if i == 0 else 1,
                                  [r for r in L.GAP_REASONS if r[0] != "Berufliche Neuorientierung"]))
            segs.append(j)
        segs.append(self.slot(0, 0, L.GAP_REASONS_END, end=True))
        if not any(s["kind"] == "gap" for s in segs):
            self.place_gaps(segs, 0.15)
        return segs

    def place_gaps(self, segs, p):
        """Turn at most one or two slots into listed gaps: a move to Germany often, anything else sometimes."""
        slots = [s for s in segs if s.get("slot") and s["kind"] == "hole"]
        moved = False
        for s in slots:
            if s["move"] and self.chance(0.35):
                self.to_gap(s)
                moved = True
        rest = [s for s in slots if s["kind"] == "hole" and not s["move"]]
        if not moved and rest and self.chance(p):
            self.to_gap(self.rng.choice(rest))

    # ------------------------------------------------------------ layout: dates from the present backwards
    def layout(self, segs):
        while segs and segs[0]["kind"] in ("hole", "gap"):
            segs = segs[1:]
        cursor = NOW
        for seg in reversed(segs):
            n = seg["months"]
            if seg["kind"] == "hole" and n <= 0:
                seg["skip"] = True
                continue
            seg["end"] = cursor
            start = cursor - n + 1
            if seg["kind"] == "edu" and seg.get("snap"):
                start = self.snap(start, seg)
            seg["start"], seg["months"] = start, cursor - start + 1
            cursor = start - 1
        for seg in segs:
            if seg.get("inner"):
                self.place_inner(seg)
        return [s for s in segs if not s.get("skip")]

    def snap(self, start, seg):
        """Move the start of a study to a usual start month, within the allowed length."""
        lo, hi = seg["range"]
        for delta in range(12):
            for cand in (start - delta, start + delta):
                if cand % 12 + 1 in seg["snap"] and lo <= seg["end"] - cand + 1 <= hi:
                    return cand
        return start

    def place_inner(self, seg):
        """Student jobs at the end of the studies, one after the other."""
        cursor = seg["end"] - self.rng.randint(0, 1)
        earliest = seg["start"] + seg.get("inner_offset", 6)
        placed = []
        for item in reversed(seg["inner"]):
            n = min(item["months"], cursor - earliest + 1)
            if n < 2:
                continue
            item["end"], item["start"], item["months"] = cursor, cursor - n + 1, n
            placed.append(item)
            cursor = item["start"] - 1 - self.rng.randint(0, 3)
        seg["inner"] = placed[::-1]

    # ------------------------------------------------------------ filling in companies, titles, tasks
    def fill_name(self, pattern):
        s1, s2 = self.rng.sample(L.GERMANY["last"], 2)
        return pattern.format(PX=self.rng.choice(L.PREFIX) + self.rng.choice(L.SUFFIX),
                              W=self.rng.choice(L.WORDS), S=s1, S2=s2)

    def company(self, industry, abroad_country=None):
        for _ in range(50):
            if abroad_country:
                name = (f"{self.rng.choice(L.FOREIGN_WORDS)} {self.rng.choice(L.FOREIGN_KINDS)} "
                        f"{L.COUNTRIES[abroad_country]['suffix']}")
            else:
                name = self.fill_name(self.rng.choice(industry["names"]))
            if name not in self.companies:
                self.companies.add(name)
                return name
        return name

    def industry(self):
        key = self.pick({i["key"]: i["weight"] for i in L.INDUSTRIES})
        return next(i for i in L.INDUSTRIES if i["key"] == key)

    def binding(self, c, year, industry):
        """What the {keys} of templates can be filled with, from the person's skills known by then."""
        rng = self.rng
        ok = [s for s in c["skills"] if L.SINCE.get(s, 0) <= year]
        okset = set(ok)
        b = {}
        for key, members in L.TAGS.items():
            cands = [m for m in members if m in okset]
            if cands:
                b[key] = rng.choice(cands)
        langs = [x for x in L.FE_LANG.get(b.get("fe"), []) if x in okset] or \
                (["JavaScript"] if "JavaScript" in okset else [])
        if langs:
            b["fe_lang"] = rng.choice(langs)
        langs = [x for x in L.BE_LANG.get(b.get("be"), []) if x in okset] or [x for x in BE_LANGS if x in okset]
        if langs:
            b["be_lang"] = rng.choice(langs)
        mob = L.MOBILE.get(c["stack"])
        if mob:
            b["m_os"], b["m_store"] = mob["os"], mob["store"]
            for key in ("lang", "ui"):
                cands = [x for x in mob[key] if x in okset]
                if cands:
                    b["m_" + key] = rng.choice(cands)
        b["product"] = industry["product"] if industry else ("Kundenprojekte", "client projects")
        n = str(rng.randint(3, 9))
        b["n"] = (n, n)
        return b, okset | set(c["methods"])

    def render(self, c, t, b):
        """Fill a template; return the text and the skills it names."""
        li = 0 if c["cv_language"] == "de" else 1
        vals = {k: (v if isinstance(v, str) else v[li]) for k, v in b.items()}
        text = t[c["cv_language"]].format(**vals)
        used = [b[k] for k in keys_of(t["de"]) if isinstance(b[k], str)]
        used += [n for n in t["needs"] if n in c["skills"]]
        return text, used

    def take(self, chosen, pool, n, b, have, experienced=True, reuse=False):
        """Add n fitting templates from pool. Templates that name the person's skills are 3x as likely.
        reuse=False: only templates not used on this card yet."""
        done = {t["de"] for t in chosen}
        cands = [t for t in pool if t["de"] not in done and all(k in b for k in keys_of(t["de"]))
                 and all(x in have for x in t["needs"]) and (experienced or not t.get("exp"))
                 and (not t.get("stacks") or self.stack in t["stacks"])]
        for _ in range(max(n, 0)):
            if not cands:
                return
            fresh = cands if reuse else [t for t in cands if t["de"] not in self.used_t]
            if not fresh:
                return
            weights = [3 if t["needs"] or any(isinstance(b[k], str) for k in keys_of(t["de"])) else 1
                       for t in fresh]
            t = self.rng.choices(fresh, weights=weights)[0]
            chosen.append(t)
            cands.remove(t)

    def tasks_and_tech(self, c, b, have, k, kind, lead=False, cum=0):
        rng = self.rng
        field = c["field"]
        exp = cum >= 24  # some tasks need two years of work first
        lead_t, main, generic = [], [], []
        if kind == "intern":
            for reuse in (False, True):  # new tasks first, a repeat only if nothing new fits
                self.take(main, L.INTERN_TASKS[field], k - len(main), b, have, reuse=reuse)
                self.take(main, L.INTERN_GENERIC, k - len(main), b, have, reuse=reuse)
        else:
            if lead:
                self.take(lead_t, L.LEAD_TASKS, rng.randint(1, 2), b, have)
            if self.chance(0.35):
                self.take(generic, L.GENERIC_TASKS, 1, b, have, exp)
            for reuse in (False, True):
                self.take(main, L.FIELD_TASKS[field], k - len(lead_t) - len(main) - len(generic), b, have, exp,
                          reuse)
                self.take(generic, L.GENERIC_TASKS, k - len(lead_t) - len(main) - len(generic), b, have, exp,
                          reuse)
        chosen = lead_t + main + generic
        self.used_t.update(t["de"] for t in chosen)
        tasks, tech = [], []
        for t in chosen:
            text, used = self.render(c, t, b)
            tasks.append(text)
            tech += [s for s in used if s not in tech]
        extra = [b[key] for key in PRIMARY[field] if isinstance(b.get(key), str)]
        if field == "Mobile":
            extra += [s for s in ("iOS", "Android") if s in c["skills"]]
        rng.shuffle(extra)
        extra += [s for s in c["skills"][:6] if s in have and s not in METHODS]  # core skills come first
        want = rng.randint(2, 4) if kind == "intern" else rng.randint(3, 6)
        for s in extra:
            if len(tech) >= want:
                break
            if s not in tech:
                tech.append(s)
        return tasks, tech

    def area(self, c):
        return L.AREA_BY_STACK.get(c["stack"], L.AREA[c["field"]])

    def job_title(self, c, s, cum):
        rng = self.rng
        de_cv = c["cv_language"] == "de"
        base = c["title"] if self.chance(0.7) else rng.choice(c["titles"])
        if c["stack"] == "Linux / On-Prem" and cum == 0 and self.chance(0.5):  # only the first job
            base = ("Linux System Administrator", "Linux-Systemadministrator{in}")
        while L.TITLE_SINCE.get(base[0], 0) > s["start"] // 12:  # no "GenAI Engineer" in 2015
            base = L.TITLE_FALLBACK[base[0]]
        en, de = base
        if s["lead"]:
            area_de, area_en = self.area(c)
            en_t, de_t = rng.choice([(f"Lead {en}", f"Lead {en}"), ("Tech Lead", "Tech Lead"),
                                     (f"Team Lead {area_en}", f"Teamleiter{{in}} {area_de}")])
            return gendered(de_t, c["g"]) if de_cv else en_t
        if s["jtype"] == "freelance":
            return f"Freelance {en}"
        title = gendered(de, c["g"]) if de_cv and de != en and self.chance(0.35) else en
        # "Junior" only for a job of at most 3 years. The chance is drawn before the months are looked
        # at, so the random numbers (and everything else on the cards) stay as they were.
        if cum < 12 and self.chance(0.7 if c["changer"] else 0.55) and s["months"] <= JUNIOR_MAX_MONTHS:
            return "Junior " + title
        if cum >= 48 and self.chance(0.7):
            return "Senior " + title
        return title

    def place_city(self, s, c, is_last, near=None):
        if s.get("abroad"):
            return self.rng.choice(L.COUNTRIES[c["origin"]]["cities"])
        if near:
            return near
        if is_last and c["country"] == "Germany":
            return c["city"]  # people live where they work now
        return c["city"] if c["country"] == "Germany" and self.chance(0.5) else self.german_city()

    def fill(self, c, segs):
        lang = c["cv_language"]
        li = 0 if lang == "de" else 1
        jobs = [s for s in segs if s["kind"] == "job"]
        experience, education, gaps = [], [], []
        cum = 0
        for s in segs:
            kind = s["kind"]
            if kind == "edu":
                education.append(self.edu_entry(c, s))
                for inner in s["inner"]:
                    experience.append(self.intern_entry(c, inner, s))
            elif kind == "intern":
                experience.append(self.intern_entry(c, s, None))
            elif kind == "non_it":
                experience.append(self.non_it_entry(c, s))
            elif kind == "job":
                experience.append(self.job_entry(c, s, cum, s is jobs[-1]))
                cum += s["months"]
            elif kind == "gap":
                gaps.append({"from": ym(s["start"]), "to": to_str(s["end"]), "months": s["months"],
                             "reason": s["reason"][li]})
        by_start = lambda e: parse(e["from"])  # noqa: E731
        c["experience"] = sorted(experience, key=by_start, reverse=True)
        c["education"] = sorted(education, key=by_start, reverse=True)
        c["gaps"] = sorted(gaps, key=by_start, reverse=True)
        c["currently_employed"] = bool(jobs) and jobs[-1]["end"] == NOW
        c["timeline_start"] = min(s["start"] for s in segs)

    def edu_entry(self, c, s):
        li = 0 if c["cv_language"] == "de" else 1
        title = s["title"][li]
        for subject, (since, de, en) in L.SUBJECT_SINCE.items():
            if subject in title and s["start"] // 12 < since:  # no "B.Sc. Data Science" in 2002
                title = title.replace(subject, de if li == 0 and s["country"] == "Germany" else en)
        entry = {"type": s["etype"], "title": title, "school": s["school"], "city": s["city"],
                 "country": s["country"], "from": ym(s["start"]), "to": ym(s["end"]), "finished": s["finished"],
                 "it_related": s["it"], "ihk_exam": s.get("ihk", s["etype"] == "ausbildung"), "tasks": [],
                 "tech": []}
        if s["etype"] == "ausbildung" and s["it"]:  # an IT apprenticeship is work in a company: it gets tasks
            ind = self.refs["ausbildung"][1]
            b, have = self.binding(c, s["end"] // 12, ind)
            entry["tasks"], entry["tech"] = self.tasks_and_tech(c, b, have, self.rng.randint(2, 3), "intern")
        return entry

    def intern_entry(self, c, s, parent):
        rng = self.rng
        lang = c["cv_language"]
        area_de, area_en = self.area(c)
        abroad = s["abroad"]
        country = c["origin"] if abroad else "Germany"
        ind = self.industry()
        company = self.company(ind, country if abroad else None)
        if parent and not abroad and parent["country"] == "Germany" and self.chance(0.8):
            near = parent["city"]  # a student job near the university
        elif not parent and not abroad and c["country"] == "Germany" and self.chance(0.8):
            near = c["city"]  # an internship after the studies, where the person lives
        else:
            near = None
        city = self.place_city(s, c, False, near)
        if s["itype"] == "werkstudent":
            role = gendered(f"Werkstudent{{in}} {area_de}", c["g"]) if lang == "de" else f"Working Student {area_en}"
            self.refs["werkstudent"] = (company, ind, city)
        else:
            role = f"Praktikum {area_de}" if lang == "de" else f"Intern {area_en}"
            if parent and parent["etype"] == "retraining":
                self.refs["praktikum"] = (company, ind, city)
        b, have = self.binding(c, s["end"] // 12, ind)
        tasks, tech = self.tasks_and_tech(c, b, have, rng.randint(2, 3), "intern")
        return self.entry(s, s["itype"], role, company, ind[lang], city, country, False, tasks, tech,
                          during=bool(parent))

    def job_entry(self, c, s, cum, is_last):
        rng = self.rng
        lang = c["cv_language"]
        abroad = s["abroad"]
        country = c["origin"] if abroad else "Germany"
        ref = self.refs.get(s.get("same_company"))
        if s["jtype"] == "freelance":
            ind = None
            company = "Selbstständig" if lang == "de" else "Self-employed"
            industry = "Freiberuflich, verschiedene Kunden" if lang == "de" else "Freelance, various clients"
            city = self.place_city(s, c, is_last)
        elif ref and not abroad:
            company, ind, city = ref
            industry = ind[lang]
            if is_last and c["country"] == "Germany":
                c["city"] = city  # stayed with the company, so lives where it is
        else:
            ind = self.industry()
            company = self.company(ind, country if abroad else None)
            industry = ind[lang]
            city = self.place_city(s, c, is_last)
        title = self.job_title(c, s, cum)
        k = 4 if s["lead"] else rng.randint(2, 3) if cum < 24 else 3 if cum < 60 else rng.randint(3, 4)
        b, have = self.binding(c, s["end"] // 12, ind)
        tasks, tech = self.tasks_and_tech(c, b, have, k, "job", s["lead"], cum)
        return self.entry(s, s["jtype"], title, company, industry, city, country, True, tasks, tech,
                          lead=s["lead"])

    def non_it_entry(self, c, s):
        rng = self.rng
        lang = c["cv_language"]
        li = 0 if lang == "de" else 1
        old = c["old_job"]
        if s["abroad"]:
            k = L.COUNTRIES[c["origin"]]
            company = f"{rng.choice(L.FOREIGN_WORDS)} {old['abroad_kind']} {k['suffix']}"
            city, country = rng.choice(k["cities"]), c["origin"]
        else:
            company = self.refs.get("old_training") if self.chance(0.4) and "old_training" in self.refs \
                else self.fill_name(rng.choice(old["employers"]))
            city, country = self.place_city(s, c, False), "Germany"
        role = gendered(old["de"], c["g"]) if lang == "de" else old["en"]
        fresh = [t for t in old["tasks"] if t[0] not in self.used_t]  # a second old job: other tasks first
        rest = [t for t in old["tasks"] if t[0] in self.used_t]
        rng.shuffle(fresh)
        rng.shuffle(rest)
        picked = (fresh + rest)[: rng.randint(2, 3)]
        self.used_t.update(t[0] for t in picked)
        tasks = [t[li] for t in picked]
        return self.entry(s, "non_it_job", role, company, old["industry"][li], city, country, False, tasks, [])

    def entry(self, s, etype, role, company, industry, city, country, counts, tasks, tech, during=False,
              lead=False):
        return {"type": etype, "role": role, "company": company, "industry": industry, "city": city,
                "country": country, "from": ym(s["start"]), "to": to_str(s["end"]), "months": s["months"],
                "counts_as_experience": counts, "during_education": during, "lead": lead, "tasks": tasks,
                "tech": tech}

    # ------------------------------------------------------------ extras
    def make_projects(self, c):
        rng = self.rng
        lvl = c["level"]
        p = 0.7 if c["changer"] else {"junior": 0.65, "mid": 0.3, "senior": 0.2}[lvl]
        if lvl == "junior" and (c["experience_months"] == 0 or not c["education"]):
            p = 0.9
        if not self.chance(p):
            return []
        lang = c["cv_language"]
        li = 0 if lang == "de" else 1
        retr = next((e for e in c["education"] if e["type"] == "retraining"), None)
        uni = next((e for e in c["education"] if e["type"] in ("bachelor", "master")), None)
        lo = max(2016, c["timeline_start"] // 12 + 1, 2026 - (4 if lvl != "junior" else 6),
                 parse(retr["from"]) // 12 if retr else 0)  # career changers code after they start retraining
        out, done = [], set()
        for i in range(self.pick({1: 55, 2: 35, 3: 10})):
            if c["changer"] and retr and i == 0:
                year = parse(retr["to"]) // 12
                context = ("Abschlussprojekt der Weiterbildung", "Final project of the course")
            else:
                year = rng.randint(min(lo, 2026), 2026)
                options = [("Privatprojekt", "Personal project"), ("Open-Source-Projekt", "Open source project")]
                if uni and lvl == "junior" and parse(uni["to"]) // 12 >= year:
                    options.append(("Studienprojekt", "University project"))
                context = rng.choice(options)
            b, have = self.binding(c, year, None)
            cands = [t for t in L.PROJECTS[c["field"]] if t["name"][0] not in done
                     and all(k in b for k in keys_of(t["de"])) and all(x in have for x in t["needs"])]
            if not cands:
                break
            t = rng.choice(cands)
            done.add(t["name"][0])
            text, tech = self.render(c, t, b)
            tech = list(dict.fromkeys(tech))
            out.append({"name": t["name"][li], "context": context[li], "year": year, "description": text,
                        "tech": tech})
        return out

    def make_certificates(self, c):
        rng = self.rng
        field, lvl = c["field"], c["level"]
        p = {"DevOps": 0.45, "Data / AI": 0.30, "Backend": 0.25}.get(field, 0.18)
        p += {"junior": -0.05, "mid": 0.0, "senior": 0.10}[lvl] + (0.05 if c["changer"] else 0)
        if not self.chance(p):
            return []
        have = set(c["skills"]) | set(c["methods"])
        start = min((parse(e["from"]) for e in c["experience"] if e["type"] != "non_it_job"),
                    default=c["timeline_start"]) // 12
        cands = [x for x in L.CERTS if any(n in have for n in x[1]) and (x[3] is None or field in x[3])
                 and (x[4] is None or lvl in x[4]) and max(x[2], start) <= 2026]
        rng.shuffle(cands)
        out = []
        for name, _, since, _, _ in cands[: self.pick({1: 60, 2: 30, 3: 10})]:
            out.append({"name": name, "year": rng.randint(max(since, start), 2026)})
        return sorted(out, key=lambda x: -x["year"])

    # ------------------------------------------------------------ the card as written
    def output(self, c):
        months = c["experience_months"]
        degree = {"level": "none", "title": None, "country": None, "in_germany": None, "it_related": False}
        best = 0
        for e in c["education"]:
            lvl = "ausbildung" if e["type"] == "retraining" and e["ihk_exam"] else e["type"]
            if e["finished"] and DEGREE_RANK.get(lvl, 0) > best:
                best = DEGREE_RANK[lvl]
                degree = {"level": lvl, "title": e["title"], "country": e["country"],
                          "in_germany": e["country"] == "Germany", "it_related": e["it_related"]}
        base = c["title"][0]
        lead = any(e["lead"] for e in c["experience"])
        target = {"junior": f"Junior {base}", "mid": base,
                  "senior": f"Lead {base}" if lead else f"Senior {base}"}[c["level"]]
        return {
            "cv_id": None,
            "group": c["group"],
            "field": c["field"],
            "stack": c["stack"],
            "career_changer": c["changer"],
            "level": c["level"],
            "experience_years": months // 12,
            "experience_months": months,
            "target_role": target,
            "name": c["name"],
            "city": c["city"],
            "country": c["country"],
            "background": c["background"],
            "origin": c["origin"],
            "german_level": c["german"],
            "german_certificate": c["german_certificate"],
            "english_level": c["english"],
            "other_languages": c["other_languages"],
            "degree": degree,
            "education": c["education"],
            "experience": c["experience"],
            "gaps": c["gaps"],
            "currently_employed": c["currently_employed"],
            "skills": c["skills"],
            "methods": c["methods"],
            "projects": c["projects"],
            "certificates": c["certificates"],
            "cv_language": c["cv_language"],
            "cv_length": c["cv_length"],
            "cv_format": c["cv_format"],
        }


# ---------------------------------------------------------------- messy cards
def pick_messy(rng, n_cards, n_messy):
    """For each card of a batch: None, or the messy items (keys of MESSY_ITEMS) it gets."""
    plan = [None] * n_cards
    for i in sorted(rng.sample(range(n_cards), n_messy)):
        k = rng.choices(list(MESSY_COUNT), weights=list(MESSY_COUNT.values()))[0]
        plan[i] = rng.sample(list(MESSY_ITEMS), k)
    return plan


def messy_features(card, items, rng):
    """One variant for each item, where it fits the card."""
    out = []
    for item, variants in MESSY_ITEMS.items():
        if item not in items:
            continue
        if item == "sections" and card["cv_format"] == "europass":
            variants = ["unusual_section_order"]  # the Europass layout is made of its headings
        if item == "tasks" and len(card["experience"]) < 2:
            variants = ["short_tasks"]  # "an old job without tasks" needs a newer entry above it
        out.append(rng.choice(variants))
    return out


# ---------------------------------------------------------------- checks
def check_card(card, skill_names):
    problems = []
    cid = card["cv_id"]

    def bad(msg):
        problems.append(f"{cid}: {msg}")

    skills = card["skills"]
    if len(set(skills)) != len(skills):
        bad("a skill is listed twice")
    for s in skills:
        if s not in skill_names:
            bad(f"skill not in the job ads: {s}")
    lo, hi = SKILL_COUNT[card["level"]]
    feats = card["messy_features"]
    if not lo - 2 <= len(skills) <= hi:
        bad(f"{len(skills)} skills for a {card['level']}")

    if card["messy"] != bool(feats):
        bad("messy flag does not match the messy features")
    if feats:
        items = [i for f in feats for i, v in MESSY_ITEMS.items() if f in v]
        if not 1 <= len(feats) <= 3 or len(items) != len(feats) or len(set(items)) != len(items):
            bad(f"messy features {feats}")
        if "no_section_titles" in feats and card["cv_format"] == "europass":
            bad("no section titles in a Europass CV")
        if "no_old_job_tasks" in feats and len(card["experience"]) < 2:
            bad("no_old_job_tasks with fewer than 2 entries")

    exp, edu, gaps = card["experience"], card["education"], card["gaps"]
    for e in exp + edu + gaps:
        f, t = parse(e["from"]), parse(e["to"])
        if f > t or f < OLDEST or t > NOW:
            bad(f"bad dates {e['from']} - {e['to']}")
        if "months" in e and e["months"] != t - f + 1:
            bad(f"months do not match the dates: {e['from']} - {e['to']}")

    def span(e):
        return parse(e["from"]), parse(e["to"])

    def overlaps(items, what):
        items = sorted(items, key=lambda e: span(e))
        for a, b in zip(items, items[1:]):
            if span(b)[0] <= span(a)[1]:
                bad(f"{what} overlap: {a['from']}-{a['to']} and {b['from']}-{b['to']}")

    overlaps(exp, "experience")
    overlaps(edu, "education")
    for e in exp:
        inside = any(span(d)[0] <= span(e)[0] and span(e)[1] <= span(d)[1] for d in edu)
        if e["during_education"] and not inside:
            bad(f"student job {e['from']} is not inside a study period")

    # the timeline: education and work one after the other; holes over 1 month between jobs and over
    # 3 months elsewhere must be listed gaps
    top = sorted(edu + [e for e in exp if not e["during_education"]], key=span)
    listed = {span(g): g for g in gaps}
    used = set()
    jobish = ("job", "freelance", "non_it_job")
    for a, b in zip(top, top[1:]):
        if span(b)[0] <= span(a)[1]:
            bad(f"overlap: {a['from']}-{a['to']} and {b['from']}-{b['to']}")
            continue
        hole = (span(a)[1] + 1, span(b)[0] - 1)
        if hole[1] < hole[0]:
            continue
        if hole in listed:
            used.add(hole)
        elif hole[1] - hole[0] + 1 > (1 if a["type"] in jobish and b["type"] in jobish else 3):
            bad(f"unlisted gap {ym(hole[0])} - {ym(hole[1])}")
    if top:
        last = top[-1]
        tail = (span(last)[1] + 1, NOW)
        if tail[0] <= NOW:
            if tail in listed:
                used.add(tail)
            elif last["type"] in jobish or tail[1] - tail[0] + 1 > 3:
                bad(f"unlisted gap at the end, from {ym(tail[0])}")
    for g in gaps:
        if span(g) not in used:
            bad(f"listed gap {g['from']} does not match a hole in the timeline")
        if not 2 <= g["months"] <= 6:
            bad(f"gap of {g['months']} months")

    counted = [e for e in exp if e["counts_as_experience"]]
    total = sum(e["months"] for e in counted)
    if total != card["experience_months"] or total // 12 != card["experience_years"]:
        bad(f"job months add up to {total}, card says {card['experience_months']}")
    lo, hi = LEVEL_YEARS[card["level"]]
    if not lo <= card["experience_years"] <= hi:
        bad(f"{card['experience_years']} years for a {card['level']}")
    n = len(counted)
    rule = {"junior": (1, 1) if card["career_changer"] else (0, 1), "mid": (1, 2), "senior": (2, 4)}
    if not rule[card["level"]][0] <= n <= rule[card["level"]][1]:
        bad(f"{n} IT jobs for a {card['level']}")
    if any(e["lead"] for e in exp) and card["level"] != "senior":
        bad("lead role below senior")
    for e in exp:
        if e["role"].startswith("Junior") and e["months"] > JUNIOR_MAX_MONTHS:
            bad(f"{e['role']!r} for {e['months']} months (Junior only up to {JUNIOR_MAX_MONTHS})")
    if card["currently_employed"] != any(e["to"] == "present" and e["counts_as_experience"] for e in exp):
        bad("currently_employed does not match the dates")

    for e in exp:
        if not 2 <= len(e["tasks"]) <= 4:
            bad(f"{len(e['tasks'])} tasks at {e['company']}")
        for t in e["tasks"]:
            if "{" in t or "}" in t:
                bad(f"unfilled task: {t}")
        for s in e["tech"]:
            if s not in skills:
                bad(f"tech {s} at {e['company']} is not in the skills")
    # nothing before its time: titles, skills used in a job, degree subjects
    titles = {t for fam in L.TITLES.values() for lst in fam.values() for t, _ in lst} | set(L.TITLE_FALLBACK)
    for e in exp + edu:
        start_y, end_y = span(e)[0] // 12, span(e)[1] // 12
        for t in titles:
            if L.TITLE_SINCE.get(t, 0) > start_y and e.get("role", "").endswith(t):
                bad(f"title {e['role']!r} in {start_y}")
        for s in e["tech"]:
            if L.SINCE.get(s, 0) > end_y:
                bad(f"{s} used in a job that ended in {end_y}")
        for subject, (since, _, _) in L.SUBJECT_SINCE.items():
            if e.get("title") and subject in e["title"] and start_y < since:
                bad(f"{e['title']} started in {start_y}")
    now = [e for e in exp if e["to"] == "present" and e["counts_as_experience"]]
    if card["country"] == "Germany" and now and now[0]["city"] != card["city"]:
        bad(f"lives in {card['city']} but works in {now[0]['city']}")

    for e in edu:
        if e["tasks"] and not 2 <= len(e["tasks"]) <= 4:
            bad(f"{len(e['tasks'])} tasks in {e['title']}")
        for s in e["tech"]:
            if s not in skills:
                bad(f"tech {s} in {e['title']} is not in the skills")
    for p in card["projects"]:
        for s in p["tech"]:
            if s not in skills:
                bad(f"project tech {s} is not in the skills")

    if card["career_changer"]:
        old = [e for e in exp if e["type"] == "non_it_job"]
        retr = [e for e in edu if e["type"] == "retraining"]
        if not old or not retr or not counted:
            bad("career changer needs an old job, a retraining and an IT job")
        elif not (max(span(e)[1] for e in old) < span(retr[0])[0]
                  and span(retr[0])[1] < min(span(e)[0] for e in counted)):
            bad("career changer: old job, retraining and IT job are not in this order")

    # rough age: studies start at about 19, an apprenticeship at 16; with no education we only know
    # the first job, so assume 20 then
    first = min((span(e)[0] for e in edu + exp), default=NOW) // 12
    first_edu = min(edu, key=lambda e: span(e)[0], default=None)
    start_age = 20 if not first_edu else 16 if first_edu["type"] == "ausbildung" else 19
    age = 2026 - (first - start_age)
    if not 18 <= age <= 62:
        bad(f"implied age {age}")
    return problems


def check_all(cards, skill_names):
    problems = []
    size = sum(GROUPS.values())
    if len(cards) != size * len(BATCHES):
        problems.append(f"{len(cards)} cards, planned {size * len(BATCHES)}")
    quotas = level_quotas()
    for b, batch in enumerate(BATCHES):  # every batch has the full mix
        part = cards[b * size:(b + 1) * size]
        groups = Counter(c["group"] for c in part)
        if dict(groups) != {g: n for g, n in GROUPS.items()}:
            problems.append(f"batch {b + 1}: group counts {dict(groups)}")
        for g in GROUPS:
            got = Counter(c["level"] for c in part if c["group"] == g)
            if dict(got) != {k: v for k, v in quotas[g].items() if v}:
                problems.append(f"batch {b + 1}: {g}: levels {dict(got)}, planned {quotas[g]}")
        german = Counter(c["german_level"] for c in part)
        if dict(german) != GERMAN_LEVELS:
            problems.append(f"batch {b + 1}: German levels {dict(german)}")
        messy = sum(c["messy"] for c in part)
        if messy != batch["messy"]:
            problems.append(f"batch {b + 1}: {messy} messy cards, planned {batch['messy']}")
    if [c["cv_id"] for c in cards] != [f"cv_{i:04d}" for i in range(1, len(cards) + 1)]:
        problems.append("card ids are not cv_0001, cv_0002, ... in order")
    if len({c["name"] for c in cards}) != len(cards):
        problems.append("two cards have the same name")
    for c in cards:
        problems += check_card(c, skill_names)
    return problems


# ---------------------------------------------------------------- report
def pct(n, total):
    return f"{n} ({100 * n / total:.0f}%)"


def report(cards, skill_counts):
    total = len(cards)
    print(f"{total} cards written to {OUT_FILE.relative_to(ROOT)}\n")
    print(f"{'Group':<16}{'junior':>8}{'mid':>6}{'senior':>8}{'total':>7}")
    for g in GROUPS:
        lv = Counter(c["level"] for c in cards if c["group"] == g)
        print(f"{g:<16}{lv['junior']:>8}{lv['mid']:>6}{lv['senior']:>8}{sum(lv.values()):>7}")
    lv = Counter(c["level"] for c in cards)
    print(f"{'total':<16}{lv['junior']:>8}{lv['mid']:>6}{lv['senior']:>8}{total:>7}   "
          f"({', '.join(f'{100 * lv[k] / total:.0f}% {k}' for k in LEVELS)})")
    ch = [c for c in cards if c["career_changer"]]
    print(f"Career changers by IT field: {dict(Counter(c['field'] for c in ch).most_common())}")

    print("\nYears of paid IT work")
    for lvl in LEVELS:
        ys = sorted(c["experience_years"] for c in cards if c["level"] == lvl)
        jobs = Counter(sum(e["counts_as_experience"] for e in c["experience"]) for c in cards if c["level"] == lvl)
        print(f"  {lvl:<7} {ys[0]}-{ys[-1]} years, median {ys[len(ys) // 2]}; "
              f"IT jobs per card: {dict(sorted(jobs.items()))}")
    leads = sum(any(e["lead"] for e in c["experience"]) for c in cards)
    free = sum(any(e["type"] == "freelance" for e in c["experience"]) for c in cards)
    zero = sum(c["experience_months"] == 0 for c in cards)
    print(f"  lead roles: {leads} seniors; freelancers: {free}; juniors with no job yet: {zero}")
    stud = Counter(e["type"] for c in cards for e in c["experience"] if e["type"] in ("werkstudent", "internship"))
    print(f"  student jobs: {stud['werkstudent']} Werkstudent, {stud['internship']} internships")

    print("\nLanguages")
    g = Counter(c["german_level"] for c in cards)
    low = g["B1"] + g["B2"] + g["C1"]
    print(f"  German:  B1 {g['B1']}, B2 {g['B2']}, C1 {g['C1']} = {pct(low, total)} | "
          f"C2 {g['C2']}, native {g['native']} = {pct(total - low, total)}")
    e = Counter(c["english_level"] for c in cards)
    print(f"  English: B2 {pct(e['B2'], total)}, C1 {pct(e['C1'], total)}, C2 {pct(e['C2'], total)}")
    gc = sum(bool(c["german_certificate"]) for c in cards)
    print(f"  German certificate on the card: {gc}")
    bg = Counter(c["background"] for c in cards)
    print(f"  Background: {', '.join(f'{k} {v}' for k, v in bg.most_common())}")
    origins = Counter(c["origin"] for c in cards if c["origin"] != "Germany")
    print(f"  Countries of origin: {', '.join(f'{k} {v}' for k, v in origins.most_common())}")

    print("\nDegree (highest finished)")
    for where, test in (("Germany", lambda d: d["in_germany"] is True),
                        ("abroad", lambda d: d["in_germany"] is False), ("none", lambda d: d["level"] == "none")):
        sel = [c["degree"] for c in cards if test(c["degree"])]
        kinds = Counter(d["level"] for d in sel)
        detail = ", ".join(f"{k} {v}" for k, v in kinds.most_common()) if where != "none" else ""
        print(f"  {where:<8} {pct(len(sel), total):<10} {detail}")
    drop = sum(any(e["type"] == "dropout" for e in c["education"]) for c in cards)
    print(f"  (no degree: {drop} studied without finishing, the rest learned on their own or at work)")
    if ch:
        rt = Counter("Umschulung (IHK)" if any(e["type"] == "retraining" and e["ihk_exam"] for e in c["education"])
                     else "bootcamp / course" for c in ch)
        old = Counter(next(e["role"] for e in c["experience"] if e["type"] == "non_it_job") for c in ch)
        print(f"  career changers' retraining: {dict(rt)}; {len(old)} different old jobs")

    print("\nCV")
    lang = Counter(c["cv_language"] for c in cards)
    print(f"  language: German {pct(lang['de'], total)}, English {pct(lang['en'], total)}")
    ln = Counter(c["cv_length"] for c in cards)
    print(f"  length:   short {ln['short']}, long {ln['long']}")
    fm = Counter(c["cv_format"] for c in cards)
    print(f"  format:   {', '.join(f'{k} {v}' for k, v in fm.most_common())}")

    print("\nExtras")
    m = Counter(x for c in cards for x in c["methods"])
    anym = sum(bool(c["methods"]) for c in cards)
    print(f"  methods:      {pct(anym, total)} name one (Agile {m['Agile']}, Scrum {m['Scrum']}, "
          f"Kanban {m['Kanban']})")
    print(f"  projects:     {pct(sum(bool(c['projects']) for c in cards), total)}")
    print(f"  certificates: {pct(sum(bool(c['certificates']) for c in cards), total)}")
    gaps = [g for c in cards for g in c["gaps"]]
    reasons = Counter(g["reason"] for g in gaps)
    print(f"  gaps:         {pct(sum(bool(c['gaps']) for c in cards), total)}, {len(gaps)} gaps of "
          f"{min(g['months'] for g in gaps)}-{max(g['months'] for g in gaps)} months")
    print(f"                {', '.join(f'{k} {v}' for k, v in reasons.most_common())}")
    print(f"  employed now: {pct(sum(c['currently_employed'] for c in cards), total)}")

    print("\nSkills")
    for lvl in LEVELS:
        n = [len(c["skills"]) for c in cards if c["level"] == lvl]
        print(f"  {lvl:<7} {min(n)}-{max(n)} skills, average {sum(n) / len(n):.1f}")
    used = Counter(s for c in cards for s in c["skills"])
    top50 = [s for s, _ in skill_counts.most_common(50)]
    covered = [s for s in top50 if s in used]
    print(f"  {len(used)} different skills on the cards, all from the job ads "
          f"({len(skill_counts)} names there)")
    print(f"  top 50 skills of the job ads on at least one card: {len(covered)}/50; "
          f"missing: {', '.join(s for s in top50 if s not in used) or '-'}")
    print(f"  most common: {', '.join(f'{s} {n}' for s, n in used.most_common(15))}")

    messy = [c for c in cards if c["messy"]]
    if messy:
        size = sum(GROUPS.values())
        print("\nMessy cards")
        print(f"  {len(messy)} cards: " + ", ".join(
            f"batch {b + 1} ({b * size + 1}-{(b + 1) * size}): {sum(c['messy'] for c in cards[b * size:(b + 1) * size])}"
            for b in range(len(BATCHES))))
        k = Counter(len(c["messy_features"]) for c in messy)
        print(f"  features per card: {', '.join(f'{n}: {k[n]}' for n in sorted(k))}")
        f = Counter(x for c in messy for x in c["messy_features"])
        print(f"  features: {', '.join(f'{x} {f[x]}' for x in MESSY_FEATURES)}")
        lv = Counter(c["level"] for c in messy)
        print(f"  levels: {', '.join(f'{x} {lv[x]}' for x in LEVELS)}; groups: "
              f"{', '.join(f'{g} {n}' for g, n in Counter(c['group'] for c in messy).most_common())}")
        ln = Counter(c["cv_language"] for c in messy)
        print(f"  CV language: German {ln['de']}, English {ln['en']}")


# ---------------------------------------------------------------- reading cards
def card_text(c):
    lines = []
    yrs = c["experience_years"]
    lines.append(f"### {c['cv_id']} · {c['group']} · {c['level']} · {yrs} year{'s' if yrs != 1 else ''} "
                 f"({c['experience_months']} months of paid IT work)")
    lines.append("")
    other = ", ".join(f"{o['language']} {o['level']}" for o in c["other_languages"])
    cert = f" ({c['german_certificate']})" if c["german_certificate"] else ""
    lines.append(f"**{c['name']}**, {c['city']} ({c['country']}) · background: {c['background']}, "
                 f"origin {c['origin']}  ")
    lines.append(f"German {c['german_level']}{cert} · English {c['english_level']}"
                 f"{' · ' + other if other else ''}  ")
    lines.append(f"Target role: {c['target_role']} · field {c['field']}, stack {c['stack']}  ")
    d = c["degree"]
    deg = "no degree" if d["level"] == "none" else f"{d['title']} ({d['level']}, {d['country']})"
    lines.append(f"Degree: {deg}  ")
    lines.append(f"CV: {c['cv_language']}, {c['cv_length']}, {c['cv_format']} · "
                 f"currently employed: {'yes' if c['currently_employed'] else 'no'}"
                 + (f"  \nMessy: {', '.join(c['messy_features'])}" if c["messy"] else ""))
    lines.append("")
    lines.append("**Experience**")
    for e in c["experience"]:
        flags = [e["type"]]
        if e["counts_as_experience"]:
            flags.append("counts")
        if e["during_education"]:
            flags.append("during studies")
        lines.append(f"- {e['from']} – {e['to']} ({e['months']} mo) · **{e['role']}** · {e['company']}, "
                     f"{e['city']} ({e['country']}) · {e['industry']} · _{', '.join(flags)}_")
        for t in e["tasks"]:
            lines.append(f"  - {t}")
        if e["tech"]:
            lines.append(f"  - Tech: {', '.join(e['tech'])}")
    lines.append("")
    lines.append("**Education**")
    for e in c["education"]:
        done = "" if e["finished"] else " (not finished)"
        lines.append(f"- {e['from']} – {e['to']} · {e['title']}{done} · {e['school']}, {e['city']} ({e['country']})")
        for t in e["tasks"]:
            lines.append(f"  - {t}")
        if e["tech"]:
            lines.append(f"  - Tech: {', '.join(e['tech'])}")
    if c["gaps"]:
        lines.append("")
        lines.append("**Gaps:** " + "; ".join(f"{g['from']} – {g['to']} ({g['months']} mo): {g['reason']}"
                                             for g in c["gaps"]))
    lines.append("")
    lines.append(f"**Skills ({len(c['skills'])}):** {', '.join(c['skills'])}  ")
    lines.append(f"**Methods:** {', '.join(c['methods']) or '-'}")
    if c["projects"]:
        lines.append("")
        lines.append("**Projects**")
        for p in c["projects"]:
            lines.append(f"- {p['name']} ({p['context']}, {p['year']}): {p['description']}")
    if c["certificates"]:
        lines.append("")
        lines.append("**Certificates:** " + "; ".join(f"{x['name']} ({x['year']})" for x in c["certificates"]))
    return "\n".join(lines)


def pick_examples(cards):
    """One junior, mid, senior, career changer and international card, from different fields."""
    rules = [
        ("junior", lambda c: c["level"] == "junior" and c["background"] == "german" and not c["career_changer"]
         and c["experience_months"] > 0 and any(e["during_education"] for e in c["experience"])),
        ("mid", lambda c: c["level"] == "mid" and c["background"] == "german" and not c["career_changer"]
         and sum(e["counts_as_experience"] for e in c["experience"]) == 2),
        ("senior", lambda c: c["level"] == "senior" and c["background"] == "german" and not c["career_changer"]
         and sum(e["counts_as_experience"] for e in c["experience"]) >= 3 and any(e["lead"] for e in c["experience"])),
        ("career changer", lambda c: c["career_changer"] and bool(c["gaps"])),
        ("international", lambda c: c["background"] == "international_in_germany" and not c["career_changer"]
         and c["cv_language"] == "en" and c["german_level"] in ("B1", "B2") and c["degree"]["in_germany"] is False
         and len({e["country"] for e in c["experience"] if e["counts_as_experience"]}) == 2),
        ("messy", lambda c: c["messy"] and len(c["messy_features"]) == 3
         and "long_skill_list" in c["messy_features"]),
    ]
    picked, fields = [], set()
    for label, rule in rules:
        match = [c for c in cards if rule(c)]
        if not match:
            continue
        best = next((c for c in match if c["field"] not in fields), match[0])
        fields.add(best["field"])
        picked.append((label, best))
    return picked


def write_examples(cards):
    parts = ["# Six example CV profile cards", "",
             f"Made by `scripts/make_cv_profiles.py` (seeds {', '.join(str(b['seed']) for b in BATCHES)}). One "
             "junior, one mid, one senior, one career changer, one international candidate and one messy card. "
             "Newest entries first.", ""]
    for label, c in pick_examples(cards):
        parts += [f"## {label.capitalize()}", "", card_text(c), ""]
    EXAMPLES_FILE.write_text("\n".join(parts), encoding="utf-8")


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--show", nargs="+", metavar="CV_ID", help="print these cards from the output file")
    args = ap.parse_args()
    if args.show:
        cards = {c["cv_id"]: c for c in map(json.loads, OUT_FILE.read_text(encoding="utf-8").splitlines())}
        for cid in args.show:
            print(card_text(cards[cid]) if cid in cards else f"{cid}: not found", end="\n\n")
        return

    skill_counts, city_counts = load_jobs()
    check_lists(skill_counts)
    quotas = level_quotas()
    cards, names = [], set()
    for batch in BATCHES:
        rng = random.Random(batch["seed"])
        slots = [(g, lvl) for g in GROUPS for lvl in LEVELS for _ in range(quotas[g][lvl])]
        rng.shuffle(slots)
        german = [lvl for lvl, n in GERMAN_LEVELS.items() for _ in range(n)]
        rng.shuffle(german)
        changer_fields = [f for f, n in CHANGER_FIELDS.items() for _ in range(n)]
        rng.shuffle(changer_fields)
        # the messy picks have their own random numbers, so batch 1 is made exactly as before
        messy_rng = random.Random(f"messy-{batch['seed']}")
        messy = pick_messy(messy_rng, len(slots), batch["messy"])

        maker = Maker(rng, skill_counts, city_counts, names, batch["more_names"])
        for ((group, level), de_level), items in zip(zip(slots, german), messy):
            field = changer_fields.pop() if group == CHANGER else None
            card = maker.make(group, level, de_level, field)
            card["cv_id"] = f"cv_{len(cards) + 1:04d}"
            card["messy"] = bool(items)
            card["messy_features"] = messy_features(card, items, messy_rng) if items else []
            cards.append(card)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with OUT_FILE.open("w", encoding="utf-8") as f:
        for c in cards:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    write_examples(cards)
    report(cards, skill_counts)

    problems = check_all(cards, set(skill_counts))
    print(f"\nChecks (dates, overlaps, years per level, skills, tasks): {len(problems)} problems")
    for p in problems[:30]:
        print("  " + p)
    if problems:
        sys.exit(1)
    print(f"Example cards: {EXAMPLES_FILE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
