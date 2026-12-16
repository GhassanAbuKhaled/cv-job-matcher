#!/usr/bin/env python3
"""New-style test (doc/12_new_style_test.md), part 1: about 60 NEW IT job ads.

The scripts of steps 1-4 run unchanged; only their file paths point to data/ood/. Rules, prompt,
model and checks are the same as for the 839 ads of the training data.

    python3 scripts/ood_jobs.py download [--limit N]          # step 1: only ads whose refnr is not in data/raw/jobs_raw.jsonl
    python3 scripts/ood_jobs.py clean                          # step 2, then drop ads that copy an old ad
    .venv/bin/python scripts/ood_jobs.py extract [--limit N]   # step 3 with claude-haiku-5-5 (paid, about $0.05)
    python3 scripts/ood_jobs.py merge                          # step 4: skill names (config/skill_aliases.txt)

Output: data/ood/raw/, data/ood/clean/, data/ood/extracted/jobs_final.jsonl
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

OOD = ROOT / "data" / "ood"
OLD_RAW = ROOT / "data" / "raw" / "jobs_raw.jsonl"
OLD_CLEAN = ROOT / "data" / "clean" / "jobs_clean.jsonl"
PER_CATEGORY = 12        # 6 x 12 = 72 raw ads; after cleaning and the non-IT filter about 60 are left
COPY_SIMILARITY = 0.90   # an ad sharing this much text with an old ad (any title) is not new


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).open(encoding="utf-8") if line.strip()]


def download(argv):
    import download_jobs as D
    D.OUT_FILE = OOD / "raw" / "jobs_raw.jsonl"
    D.CATEGORIES = {cat: (PER_CATEGORY, keywords) for cat, (_, keywords) in D.CATEGORIES.items()}
    old = {ad["refnr"] for ad in read_jsonl(OLD_RAW)}
    load_saved = D.load_saved

    def load_saved_with_old(path):
        """The new file as usual, plus every refnr of the first download: those are skipped."""
        seen, counts = load_saved(path)
        return seen | old, counts

    D.load_saved = load_saved_with_old
    print(f"Skipping the {len(old)} refnrs of {OLD_RAW.relative_to(ROOT)}; {PER_CATEGORY} new ads per category")
    sys.argv = ["download_jobs.py", *argv]
    D.main()


def clean(argv):
    import clean_jobs as C
    C.RAW_FILE = OOD / "raw" / "jobs_raw.jsonl"
    C.CLEAN_DIR = OOD / "clean"
    C.OUT_JSONL = C.CLEAN_DIR / "jobs_clean.jsonl"
    C.OUT_CSV = C.CLEAN_DIR / "jobs_clean.csv"
    C.OUT_REMOVED = C.CLEAN_DIR / "removed_ads.jsonl"
    C.OUT_EXAMPLES = C.CLEAN_DIR / "examples_before_after.md"
    C.main()

    # Extra step for this test: a new refnr can still be an old job (posted again, or the same text for
    # another city). Such an ad is removed: same title + employer (any city), or 90% of the text the same.
    new = read_jsonl(C.OUT_JSONL)
    old = read_jsonl(OLD_CLEAN)
    old_keys = {C.same_ad_key(ad)[:2]: ad for ad in old}
    old_grams = [(ad, C.word_5grams(ad["full_description"])) for ad in old]
    kept, copies = [], []
    for ad in new:
        twin, reason = old_keys.get(C.same_ad_key(ad)[:2]), "same title + employer as an old ad"
        if not twin:
            grams = C.word_5grams(ad["full_description"])
            for other, other_grams in old_grams:
                small, big = sorted((len(grams), len(other_grams)))
                if small / big >= COPY_SIMILARITY and len(grams & other_grams) / len(grams | other_grams) >= COPY_SIMILARITY:
                    twin, reason = other, f"at least {COPY_SIMILARITY:.0%} the same text as an old ad"
                    break
        if twin:
            copies.append((ad, reason, twin))
        else:
            kept.append(ad)
    with C.OUT_JSONL.open("w", encoding="utf-8") as f:
        for ad in kept:
            f.write(json.dumps(ad, ensure_ascii=False) + "\n")
    with C.OUT_REMOVED.open("a", encoding="utf-8") as f:
        for ad, reason, twin in copies:
            f.write(json.dumps({"refnr": ad["refnr"], "step": 8, "reason": reason, "duplicate_of": twin["refnr"],
                                "title": ad["title"], "employer": ad["employer"], "city": ad["city"],
                                "published_date": ad["published_date"]}, ensure_ascii=False) + "\n")
    import csv
    with C.OUT_CSV.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=C.FIELDS)
        writer.writeheader()
        writer.writerows(kept)
    print(f"\n8. Copies of old ads (data/clean/jobs_clean.jsonl): {len(copies)} removed")
    for ad, reason, twin in copies:
        print(f"    {ad['title'][:60]} ({ad['employer'][:30]}): {reason} ({twin['refnr']})")
    print(f"New ads after cleaning: {len(kept)} -> {C.OUT_JSONL.relative_to(ROOT)}")


def extract(argv):
    import extract_jobs as E
    E.CLEAN_FILE = OOD / "clean" / "jobs_clean.jsonl"
    E.OUT_DIR = OOD / "extracted"
    E.OUT_JOBS = E.OUT_DIR / "jobs_extracted.jsonl"
    E.OUT_REMOVED = E.OUT_DIR / "removed_non_it.jsonl"
    E.PROGRESS_FILE = E.OUT_DIR / "progress.jsonl"
    sys.argv = ["extract_jobs.py", *argv]
    E.main()


def merge(argv):
    import merge_skills as M
    M.IN_FILE = OOD / "extracted" / "jobs_extracted.jsonl"
    M.OUT_FILE = OOD / "extracted" / "jobs_final.jsonl"
    M.main()


if __name__ == "__main__":
    commands = {"download": download, "clean": clean, "extract": extract, "merge": merge}
    if len(sys.argv) < 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]](sys.argv[2:])
