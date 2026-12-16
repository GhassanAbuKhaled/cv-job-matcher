#!/usr/bin/env python3
"""Merge different names for the same skill ("VS Code" -> "Visual Studio Code", "JS" -> "JavaScript").

Reads   data/extracted/jobs_extracted.jsonl   (read only, never changed)
        config/skill_aliases.txt              the mapping, one line per skill: "Name: alias, alias"
Writes  data/extracted/jobs_final.jsonl       the same ads, skill names merged

    python3 scripts/merge_skills.py

No API calls: run it again after every change to config/skill_aliases.txt.
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IN_FILE = ROOT / "data" / "extracted" / "jobs_extracted.jsonl"
ALIAS_FILE = ROOT / "config" / "skill_aliases.txt"
OUT_FILE = ROOT / "data" / "extracted" / "jobs_final.jsonl"
SKILL_FIELDS = ("must_have_skills", "nice_to_have_skills")
NAME_FIELDS = (*SKILL_FIELDS, "methods")  # all fields whose names are merged
TOP_SKILLS, TOP_METHODS = 50, 10


def key(name):
    """Compare names without capital letters and extra spaces."""
    return " ".join(name.split()).lower()


def load_aliases(path):
    """alias -> name, both by key(). Every name also maps to itself."""
    aliases = {}
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            sys.exit(f"{path.name}, line {n}: no ':' in {line!r}  (format: Name: alias, alias)")
        name, rest = line.split(":", 1)
        name = " ".join(name.split())
        for alias in [name, *rest.split(",")]:
            alias = key(alias)
            if not alias:
                continue
            if aliases.get(alias, name) != name:
                sys.exit(f"{path.name}, line {n}: {alias!r} is already used for {aliases[alias]!r}")
            aliases[alias] = name
    return aliases


def loose(name):
    """A rough form of a name, only to suggest new aliases: no versions, punctuation, '.js', 'API'."""
    n = name.lower()
    n = re.sub(r"[\s-]*v?\d+(\.\d+)*\+?$", "", n)  # "Angular 17", "Python 3", "HTML5"
    n = re.sub(r"[^a-z0-9+#]", "", n)
    return re.sub(r"(js|apis?|framework)$", "", n) or n


def main():
    rows = [json.loads(line) for line in IN_FILE.open(encoding="utf-8") if line.strip()]
    aliases = load_aliases(ALIAS_FILE)

    # names not in the mapping: the spelling used most often wins ("git" / "Git" -> "Git")
    spellings = {}
    for row in rows:
        for field in NAME_FIELDS:
            for skill in row[field]:
                spellings.setdefault(key(skill), Counter())[" ".join(skill.split())] += 1

    def final_name(skill):
        k = key(skill)
        return aliases.get(k) or spellings[k].most_common(1)[0][0]

    changed = Counter()  # (old, new) -> times
    names_before, names_after = set(), set()
    for row in rows:
        for field in NAME_FIELDS:  # must first: a skill in both lists stays a must-have
            if field != "nice_to_have_skills":
                seen = set()  # methods are checked for duplicates on their own
            merged = []
            for skill in row[field]:
                new = final_name(skill)
                names_before.add(skill)
                names_after.add(new)
                if new != skill:
                    changed[(skill, new)] += 1
                if new.lower() not in seen:
                    seen.add(new.lower())
                    merged.append(new)
            row[field] = merged

    with OUT_FILE.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    # report
    print(f"{len(rows)} ads -> {OUT_FILE.relative_to(ROOT)}")
    print(f"Different skill names: {len(names_before)} before, {len(names_after)} after merging")
    print(f"Names replaced: {sum(changed.values())} times, {len(changed)} different replacements")
    for (old, new), n in sorted(changed.items(), key=lambda x: -x[1])[:40]:
        print(f"    {old!r:<32} -> {new!r}  ({n}x)")
    if len(changed) > 40:
        print(f"    ... and {len(changed) - 40} more")

    in_ads, must, nice = Counter(), Counter(), Counter()
    for row in rows:
        for skill in row["must_have_skills"]:
            must[skill] += 1
            in_ads[skill] += 1
        for skill in row["nice_to_have_skills"]:
            nice[skill] += 1
            in_ads[skill] += 1
    print(f"\nTop {TOP_SKILLS} skills (n={len(rows)} IT ads: ads that name the skill, must-have / nice-to-have)")
    for rank, (skill, n) in enumerate(in_ads.most_common(TOP_SKILLS), 1):
        print(f"  {rank:>2}. {skill:<26}{n:>4}  {100 * n / len(rows):5.1f}%   must {must[skill]:>4}   nice {nice[skill]:>4}")

    methods = Counter(m for row in rows for m in row["methods"])
    print(f"\nTop {TOP_METHODS} methods (n={len(rows)} IT ads: ads that name the method; "
          f"{sum(1 for row in rows if row['methods'])} ads name at least one)")
    for rank, (method, n) in enumerate(methods.most_common(TOP_METHODS), 1):
        print(f"  {rank:>2}. {method:<26}{n:>4}  {100 * n / len(rows):5.1f}%")

    # names that still look alike: candidates for config/skill_aliases.txt
    uses = in_ads + methods
    groups = {}
    for name in names_after:
        groups.setdefault(loose(name), set()).add(name)
    alike = sorted((sorted(g, key=lambda s: -uses[s]) for g in groups.values() if len(g) > 1),
                   key=lambda g: -sum(uses[s] for s in g))
    print(f"\nNames that still look alike ({len(alike)} groups): add them to "
          f"{ALIAS_FILE.relative_to(ROOT)} if they mean the same skill")
    for g in alike[:40]:
        print("    " + "  |  ".join(f"{s} ({uses[s]})" for s in g))


if __name__ == "__main__":
    main()
