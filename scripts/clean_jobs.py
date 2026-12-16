#!/usr/bin/env python3
"""Clean the raw job ads.

Reads   data/raw/jobs_raw.jsonl   (never changed)
Writes  data/clean/jobs_clean.jsonl
        data/clean/jobs_clean.csv
        data/clean/removed_ads.jsonl          every removed ad and why
        data/clean/examples_before_after.md   3 ads in full, before and after

    python3 scripts/clean_jobs.py
"""

import csv
import html
import json
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_FILE = ROOT / "data" / "raw" / "jobs_raw.jsonl"
CLEAN_DIR = ROOT / "data" / "clean"
OUT_JSONL = CLEAN_DIR / "jobs_clean.jsonl"
OUT_CSV = CLEAN_DIR / "jobs_clean.csv"
OUT_REMOVED = CLEAN_DIR / "removed_ads.jsonl"
OUT_EXAMPLES = CLEAN_DIR / "examples_before_after.md"

MIN_DESCRIPTION_CHARS = 300
DUPLICATE_SIMILARITY = 0.9  # share of identical 5-word sequences (Jaccard), for ads with the same title
DUPLICATE_SIMILARITY_OTHER_TITLE = 0.98  # ads with different titles must be practically identical
# (e.g. "Senior C# Entwickler" and "Senior Python Entwickler" share 96% of a template: not duplicates)
REMOVED = "[REMOVED]"

FIELDS = ["refnr", "title", "employer", "city", "category", "search_keyword",
          "published_date", "age_days", "url", "full_description"]


# ---------------------------------------------------------------- 1. text

BLOCK_TAG = re.compile(r"<\s*(?:br|/p|/div|/li|/h[1-6]|/tr)\b[^>]*>", re.I)
TAG = re.compile(r"</?[a-zA-Z][^<>]*>")
ENTITY = re.compile(r"&(?:#\d+|#x[0-9a-f]+|[a-z]+);", re.I)
SPACES = re.compile(r"[ \t\f\v\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]+")  # all kinds of spaces
ZERO_WIDTH = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff]")


def clean_text(text):
    """Remove HTML tags and entities, extra spaces and empty lines."""
    text = re.sub(r"\r\n?|[\u2028\u2029\x85]", "\n", text)  # all line break kinds -> \n
    for _ in range(2):  # some ads are escaped twice ("&amp;nbsp;")
        if ENTITY.search(text):
            text = html.unescape(text)
    text = BLOCK_TAG.sub("\n", text)
    text = TAG.sub("", text)
    text = ZERO_WIDTH.sub("", text)
    lines = []
    for line in text.split("\n"):
        line = SPACES.sub(" ", line).strip()
        if re.search(r"[^\W_]", line):  # drop empty lines and lines like "-", "**", "---"
            lines.append(line)
    return "\n".join(lines)


# ---------------------------------------------------------------- 3. title

def title_from_description(description):
    """First line of the description, if it looks like a title."""
    first = description.split("\n", 1)[0]
    first = re.sub(r"[#*_`>]+", " ", first)
    first = SPACES.sub(" ", first).strip(" -–:|")
    if 5 <= len(first) <= 150 and re.search(r"[^\W\d_]", first):
        return first
    return None


# ---------------------------------------------------------------- 4. duplicates

GENDER_TAG = re.compile(r"\(\s*[mwfdx]\s*/\s*[mwfdx]\s*(?:/\s*[mwfdx]\s*)?\)|\b[mwfdx]/[mwfdx](?:/[mwfdx])?\b", re.I)


def same_ad_key(ad):
    def norm(s):
        s = GENDER_TAG.sub(" ", (s or "").lower())
        return " ".join(re.findall(r"\w+", s))
    return norm(ad["title"]), norm(ad["employer"]), normalize_city(ad["city"]).lower()


def word_5grams(text):
    words = re.findall(r"\w+", text.lower())
    return {" ".join(words[i:i + 5]) for i in range(max(1, len(words) - 4))}


def remove_duplicates(ads):
    """Return (kept, removed). From each group of duplicates the newest ad stays."""
    newest_first = sorted(ads, key=lambda a: a["published_date"] or "", reverse=True)
    kept, removed, by_key = [], [], {}
    for ad in newest_first:
        key = same_ad_key(ad)
        if key in by_key:
            removed.append((ad, "same title + employer + city", by_key[key]))
            continue
        grams = word_5grams(ad["full_description"])
        twin = None
        for other, other_grams in kept:
            needed = DUPLICATE_SIMILARITY if same_ad_key(other)[0] == key[0] else DUPLICATE_SIMILARITY_OTHER_TITLE
            small, big = sorted((len(grams), len(other_grams)))
            if small / big < needed:
                continue  # sizes too different to reach the threshold
            if len(grams & other_grams) / len(grams | other_grams) >= needed:
                twin = other
                break
        if twin:
            removed.append((ad, "almost the same description", twin))
            continue
        by_key[key] = ad
        kept.append((ad, grams))
    return [ad for ad, _ in kept], removed


# ---------------------------------------------------------------- 5. city

CITY_KEEP = {"Frankfurt (Oder)"}  # must not become "Frankfurt"


def normalize_city(city):
    """'Frankfurt am Main' -> 'Frankfurt', 'Nürnberg, Mittelfranken' -> 'Nürnberg'."""
    if not city:
        return city or ""
    city = city.strip()
    if city in CITY_KEEP:
        return city
    city = city.split(",")[0]                    # Nürnberg, Mittelfranken
    city = city.split("/")[0]                    # Glienicke/Nordbahn
    city = re.sub(r"\s*\(.*?\)", "", city)       # Langenfeld (Rheinland)
    city = re.sub(r"\s+(?:am|an der|im|in der|bei|vor der|ob der|auf der)\s+.*$", "", city)  # am Main, bei München
    return city.strip()


# ---------------------------------------------------------------- 6. personal data

EMAIL_LINK = re.compile(r"\[[^\]\n]*@[^\]\n]*\]\([^)\n]*\)")  # [a@b.de](mailto:a@b.de)
EMAIL = re.compile(r"(?:mailto:)?[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
EMAIL_AT = re.compile(r"[\w.+-]+\s?[(\[]\s?(?:at|ät)\s?[)\]]\s?[\w-]+(?:\s?(?:[(\[]\s?(?:dot|punkt)\s?[)\]]|\.)\s?[\w-]+)+", re.I)
PHONE = re.compile(
    r"(?:(?<![\w+])(?:\+\d{2,3}|00\d{2,3})[\s\-/().–]*\(?\d(?:[\s\-/().–]*\d){5,}"  # +49 30 1234567, 0049 ...
    r"|(?<![\w.,])\(?0\d{2,5}\)?(?:[\s\-/–]*\d){4,})"                             # 030 / 20 60 67-27, 01742130293
    r"(?!\d|-[^\W\d_])"  # but not a reference number like "041226-1-MÜN"
)

NAME = r"[A-ZÄÖÜ][a-zäöüßéèêáàíìóòúùçñ]+(?:-[A-ZÄÖÜ][a-zäöüßéèêáàíìóòúùçñ]+)?"
PARTICLE = r"(?:von|van|de|der|den|zu|da|di|del|la|le|ten)"
SP = r"[ \t]"  # names never run over a line break
ACADEMIC = rf"(?:(?:Dr|Prof|Dipl)\.(?:-\w+\.?)?{SP}*|PD{SP}+)*"
PERSON = rf"{ACADEMIC}{NAME}(?:{SP}+(?:{PARTICLE}{SP}+)*{NAME}){{1,2}}(?![\w-])"  # 2-3 name words

# Words that start with a capital but are not names in these places.
NOT_NAME = set("""
GmbH AG KG SE Co Consulting Recruiting Recruiter Recruiterin Recruitment Team Personal Personalabteilung
Human Resources Talent Acquisition People Culture Senior Junior Lead Head Manager Managerin Abteilung
Bewerbung Bewerbungen Karriere Jobs Job Group Gruppe Holding Solutions Services Service Systems Software
Technologies Technology Digital Bank Universität Hochschule Institut Standort Deutschland Germany Kontakt
Fragen Rückfragen Interesse Ansprechpartner Ansprechpartnerin Telefon Mail E-Mail Email Online Homepage
Website Webseite Berlin München Hamburg Frankfurt Köln Stuttgart Düsseldorf Leipzig Hannover Nürnberg
Dresden Karlsruhe Darmstadt Straße Strasse Platz Weg Allee Ring Personalvermittlung Personaldienstleistung
Office Officer Management Development Business Partner Partnerin Specialist Spezialist Spezialistin
Referenznummer Kennziffer Bewerbungsprozess Zeitarbeit Arbeitnehmerüberlassung Direktvermittlung Herr Frau
Wir Sie Du Ihr Ihre Dein Deine Unser Unsere Bitte Gerne Weitere Informationen Hinweis Datenschutz
Vollzeit Teilzeit Homeoffice Remote Standorte Bereich Unternehmen Firma Kunde Kunden Projekt Projekte
Die Der Das Den Dem Des Ein Eine Einen Lebenslauf Unterlagen Anschreiben Zeugnisse Kollegen Kolleginnen
Dich Dir Bewirb Melde Freu Kennenlernen Deiner Deinem Deinen Deines Ihrer Ihrem Ihren Ihres Verstärkung
Zur Zum Für Bei Mit Als Im Am In Von Nach Auskünfte Entwickler Developer Engineer Frontend Backend Fullstack
Geschäftsführer Geschäftsführerin Kaufmännischer Kaufmännische Technischer Technische Leiter Leiterin Leitung
Pflegedienstleitung Referent Referentin Personalreferent Personalreferentin Niederlassungsleiter Vorstand
Expertin Experte
""".split())

# Places in a sentence where only a person's name fits. Group "name" is the name.
DATIVE = r"(?:Ihnen|ihnen|dir|Dir|euch|Euch)"
FILLER = r"(?:(?:gerne|gern|bitte|direkt|vorab|unsere[rn]?|unser|our|HR|Recruiting|Senior|[\w-]*(?:[Rr]eferent|[Ee]xpert|[Mm]anager|[Rr]ecruiter|[Pp]artner)\w*)\s+)*"
# what may stand between a name and its (already removed) contact data, on the same line
GLUE = (r"(?:[ \t*|·–:,(\-]|unter\b|at\b|per\b|via\b|E-?Mail\b|Mail\b|Tel\b\.?|Telefon\b|T\b|"
        r"Personalreferent\w*|Recruiter\w*|Recruiting\b|Zentrales\b|HR\b)*")
ROLE_IN_BRACKETS = r"\([^)\n]{0,40}?(?:HR|Recruiting|People|Personal|Leitung|Leiter|Manager|Recruit|Referent|CEO|CTO|Gründer|Founder)[^)\n]{0,40}\)"
NAME_RULES = [  # (pattern, replace the whole match instead of only the name, a single word is enough)
    # "Frau Müller", "Herrn Dr. Luca Derjung", "Frau PD Dr. Maja Lindenmeyer"
    (re.compile(rf"\b(?:Frau|Herrn?|Hr\.|Mr\.|Mrs\.|Ms\.){SP}+(?P<name>{ACADEMIC}{NAME}(?:{SP}+(?:{PARTICLE}{SP}+)*{NAME})?)(?![\w-])"), True, True),
    # "Fr. Ekaterina Bakhareva", but not "Mo.-Fr. Gleitzeit"
    (re.compile(rf"(?<![-–\w])(?<![-–] )Fr\.{SP}+(?P<name>{NAME}{SP}+{NAME})(?![\w-])"), True, True),
    # "Hi, ich bin Annekatrin", "Mein Name ist ..."
    (re.compile(rf"\b(?:(?:Hi|Hallo|Hey),?\s+ich bin|[Mm]ein Name ist|[Mm]y name is)\s+(?P<name>{PERSON}|{NAME}(?![\w-]))"), False, True),
    # right before removed contact data: "Tina Dawn unter [REMOVED]", "Doris Böhner: [REMOVED]", "Chris Rziha ([REMOVED])"
    (re.compile(rf"(?<![\w\[-])\**(?P<name>{PERSON})(?={GLUE}\[REMOVED\])"), False, True),
    # "steht dir Carolin Preusker", "beantwortet gerne Franz Staudigl", "Sie erreichen Leroy Brown"
    (re.compile(rf"\b(?:steht|stehen)\s+{DATIVE}\s+{FILLER}\**(?P<name>{PERSON})"), False, False),
    (re.compile(rf"\b(?:beantwortet|beantworten|erreichen|erreichst|freuen sich|freut sich|contact|reach out to)\s+"
                rf"(?:{DATIVE}\s+)?{FILLER}\**(?P<name>{PERSON})"), False, False),
    # "Christina Schreck hilft Ihnen", "Ann-Kathrin Rupp will be happy"
    (re.compile(rf"(?<![\w-])\**(?P<name>{PERSON})\**\s+(?:hilft|beantwortet|freut sich|wird sich|will be happy|is happy)\b"), False, False),
    # "an Sarah [REMOVED]", "an Melissa (HR)", "bei Aylin Semerci (Personalreferentin)"
    (re.compile(rf"\b(?:bei|an|und|and|contact|to)\s+\**(?P<name>{PERSON}|{NAME}(?![\w-]))\**(?=\s*\[REMOVED\]|\s*{ROLE_IN_BRACKETS})"), False, True),
    # "The contact person for the department is Jens Riemann", "Ihr Ansprechpartner ist ..."
    (re.compile(rf"(?i:contact person|ansprechpartner\w*|ansprechperson\w*)\b[^.\n]{{0,40}}?\b(?:is|ist)\s+\**(?P<name>{PERSON})"), False, True),
    # the second of two names: "[REMOVED] und **Marco Ossendorf**"
    (re.compile(rf"\[REMOVED\]\**\s+(?:und|and|oder|or|//|&)\s+\**(?P<name>{PERSON})"), False, False),
]

# a short line that starts a contact block: "Ihre Ansprechpartnerin:", "Kontakt", "Noch Fragen?"
CONTACT_HEADING = re.compile(
    r"^(?:(?:ihr|ihre|dein|deine|unser|unsere|euer|eure|dein:e|deine:r)\??\s+)?(?:persönliche[rn]?\s+)?"
    r"(?:ansprechpartner(?:in|innen)?(?:[:*]in(?:nen)?)?|ansprechperson(?:en)?|kontaktperson(?:en)?|"
    r"kontaktdaten|kontakt|your contact(?: person)?|contact(?: person)?)\b\s*:?\s*(.*)$",
    re.I,
)
QUESTION_HEADING = re.compile(r"^(?:[\w ]{0,25}\s)?(?:noch\s)?fragen\b.{0,20}\?$", re.I)
BULLET = re.compile(r"^\s*(?:[-*•–·]|\d+[.)])\s")
# a line that starts with removed contact data or a contact label ("Telefon:", "T:", "E-Mail ...")
CONTACT_LINE = re.compile(r"^\W*(?:\[REMOVED\]|(?:tel|telefon|phone|fon|mobil|handy|e-mail|email|mail|t|e|m)\b)", re.I)
FULL_LINE_PERSON = re.compile(rf"^\**(?P<name>{PERSON})\**(?=\s*$|\s*[,|(/]|\s+[–-]\s)")
END_OF_LINE_PERSON = re.compile(rf"\b(?:an|bei|to|contact)\s+\**(?P<name>{PERSON})\**[\s:.]*$")  # "... an Ann-Katrin Plank"


def is_stopword(word):
    return any(part in NOT_NAME for part in re.findall(r"\w+", word))


def clean_name(candidate, single_ok=False):
    """Drop words that are not names from the edges ("Personalreferentin Hanna Hlawatsch" -> "Hanna Hlawatsch").
    Returns None if what is left is not a name. One word is only accepted where single_ok and nothing was cut."""
    words = candidate.split()
    single = len(words) == 1
    while words and is_stopword(words[0]):
        words.pop(0)
    while words and is_stopword(words[-1]):
        words.pop()
    if not words or any(is_stopword(w) for w in words):
        return None
    if len(words) < 2 and not (single_ok and single):
        return None
    return " ".join(words)


def remove_personal_data(text):
    """Replace emails, phone numbers and contact person names. Returns (text, counts)."""
    counts = {"emails": 0, "phones": 0, "names": 0}
    found = set()  # names found once are removed everywhere in the ad

    for pattern, kind in [(EMAIL_LINK, "emails"), (EMAIL, "emails"), (EMAIL_AT, "emails"), (PHONE, "phones")]:
        text, n = pattern.subn(REMOVED, text)
        counts[kind] += n

    def remember(name):  # full names, and first names from the strict rules ("ich bin Luisa")
        name = re.sub(rf"^{ACADEMIC}", "", name).strip()
        if len(name) >= 3:
            found.add(name)

    for pattern, whole, single_ok in NAME_RULES:
        def replace(m):
            name = clean_name(m.group("name"), single_ok)
            if not name:
                return m.group(0)
            counts["names"] += 1
            if whole:  # "Frau Julia Werner" -> [REMOVED], later "Julia Werner" too; not a lone surname
                if " " in name:
                    remember(name)
                return REMOVED
            remember(name)
            s, e = m.start("name") - m.start(), m.end("name") - m.start()
            return m.group(0)[:s] + m.group("name").replace(name, REMOVED, 1) + m.group(0)[e:]
        text = pattern.sub(replace, text)

    # a line that is only a name: after a contact heading, or next to contact data
    lines = text.split("\n")
    after_heading = 0
    for i, line in enumerate(lines):
        if BULLET.match(line):  # list items like "* Unbefristeter Arbeitsvertrag" are never names
            after_heading = max(0, after_heading - 1)
            continue
        plain = re.sub(r"^[#*_\s]+|[*_\s]+$", "", line)
        heading = CONTACT_HEADING.match(plain) if len(plain) <= 60 else None
        if heading or (len(plain) <= 50 and QUESTION_HEADING.match(plain)):
            after_heading = 3
            m = re.match(rf"\**(?P<name>{PERSON})", heading.group(1)) if heading else None
            name = m and clean_name(m.group("name"))
            if name:  # "Ansprechpartner: Gennadiy Nudelmann"
                lines[i] = line.replace(name, REMOVED, 1)
                remember(name)
                counts["names"] += 1
            continue
        # contact data within the next 3 lines (name, role, address, phone) or on the line before
        near_contact = (any(CONTACT_LINE.match(l) for l in lines[i + 1:i + 4])
                        or (i > 0 and CONTACT_LINE.match(lines[i - 1])))
        candidates = [FULL_LINE_PERSON.match(plain), END_OF_LINE_PERSON.search(plain)]
        if REMOVED in line:  # "Katharina Lausmann Friedenstr. 1 | 42699 Solingen Telefon [REMOVED]"
            near_contact = True
            candidates += [re.match(rf"\**(?P<name>{PERSON})", seg.strip()) for seg in re.split(r"\s[|·]\s", plain)[1:]]
            candidates.append(re.match(rf"\**(?P<name>{PERSON})", plain))
        if after_heading or near_contact:
            for m in candidates:
                name = m and clean_name(m.group("name"))
                if name and name in lines[i]:
                    lines[i] = lines[i].replace(name, REMOVED, 1)
                    remember(name)
                    counts["names"] += 1
        after_heading = max(0, after_heading - 1) if len(plain) <= 80 else 0
    text = "\n".join(lines)

    # later mentions of a name that was found: "Deine Fragen beantwortet Alena Nicolai ... Advantest Alena Nicolai"
    for name in sorted(found, key=len, reverse=True):
        text, n = re.subn(rf"(?<![\w-]){re.escape(name)}(?![\w-])", REMOVED, text)
        counts["names"] += n
    return text, counts


# ---------------------------------------------------------------- main

def age_days(published, today):
    try:
        return (today - date.fromisoformat(published)).days
    except (TypeError, ValueError):
        return None


def main():
    today = date.today()
    raw = [json.loads(line) for line in RAW_FILE.open(encoding="utf-8") if line.strip()]
    raw_by_refnr = {ad["refnr"]: ad for ad in raw}
    order = {ad["refnr"]: i for i, ad in enumerate(raw)}
    removed = []  # (refnr, step, reason, duplicate_of)
    notes = {}    # refnr -> what changed, to pick examples
    stats = {}

    # 1. text
    ads = [dict(ad) for ad in raw]  # copies: the raw records stay untouched
    changed = 0
    for ad in ads:
        ad["full_description"] = clean_text(ad["full_description"] or "")
        changed += ad["full_description"] != raw_by_refnr[ad["refnr"]]["full_description"]
    stats[1] = f"{changed} descriptions changed"

    # 2. short ads
    for ad in ads:
        if len(ad["full_description"]) < MIN_DESCRIPTION_CHARS:
            removed.append((ad, 2, f"description only {len(ad['full_description'])} characters", None))
    ads = [ad for ad in ads if len(ad["full_description"]) >= MIN_DESCRIPTION_CHARS]

    # 3. missing title
    filled, kept = 0, []
    for ad in ads:
        if not (ad["title"] or "").strip():
            ad["title"] = title_from_description(ad["full_description"])
            if not ad["title"]:
                removed.append((ad, 3, "no title, and the first line is not usable as one", None))
                continue
            filled += 1
            notes.setdefault(ad["refnr"], []).append("title")
        kept.append(ad)
    ads = kept
    stats[3] = f"{filled} titles taken from the first line"

    # 4. near-duplicates
    ads, dups = remove_duplicates(ads)
    for ad, reason, twin in dups:
        removed.append((ad, 4, reason, twin["refnr"]))
    by_reason = {}
    for _, reason, _ in dups:
        by_reason[reason] = by_reason.get(reason, 0) + 1
    stats[4] = ", ".join(f"{n} {r}" for r, n in by_reason.items()) or "none found"
    ads.sort(key=lambda a: order[a["refnr"]])

    # 5. city names
    renamed = {}
    for ad in ads:
        new = normalize_city(ad["city"])
        if new != ad["city"]:
            renamed[ad["city"]] = new
            notes.setdefault(ad["refnr"], []).append("city")
            ad["city"] = new
    n_renamed = sum(1 for ad in ads if "city" in notes.get(ad["refnr"], []))
    stats[5] = f"{n_renamed} ads changed, {len(renamed)} different names"

    # 6. personal data
    totals, ads_with_pii = {"emails": 0, "phones": 0, "names": 0}, 0
    pii_count = {}
    for ad in ads:
        for field in ("title", "employer"):  # one ad has an email address as employer name
            ad[field], n = EMAIL.subn(REMOVED, ad[field] or "")
            totals["emails"] += n
        ad["full_description"], counts = remove_personal_data(ad["full_description"])
        for k, v in counts.items():
            totals[k] += v
        if any(counts.values()):
            ads_with_pii += 1
            pii_count[ad["refnr"]] = sum(counts.values())
            notes.setdefault(ad["refnr"], []).append("pii")
    stats[6] = (f"in {ads_with_pii} ads: {totals['emails']} emails, {totals['phones']} phone numbers, "
                f"{totals['names']} names")

    # 7. age
    for ad in ads:
        ad["age_days"] = age_days(ad["published_date"], today)
    ages = [ad["age_days"] for ad in ads if ad["age_days"] is not None]
    over_1y = sum(1 for a in ages if a > 365)
    over_2y = sum(1 for a in ages if a > 730)
    stats[7] = f"{over_1y} older than 1 year, {over_2y} older than 2 years (not removed)"

    # write
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    ads = [{f: ad.get(f) for f in FIELDS} for ad in ads]
    with OUT_JSONL.open("w", encoding="utf-8") as f:
        for ad in ads:
            f.write(json.dumps(ad, ensure_ascii=False) + "\n")
    with OUT_CSV.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(ads)
    with OUT_REMOVED.open("w", encoding="utf-8") as f:
        for ad, step, reason, twin in removed:
            f.write(json.dumps({"refnr": ad["refnr"], "step": step, "reason": reason, "duplicate_of": twin,
                                "title": ad["title"], "employer": ad["employer"], "city": ad["city"],
                                "published_date": ad["published_date"]}, ensure_ascii=False) + "\n")

    # examples: one with a filled title, the one with most personal data, one with a new city + HTML
    final = {ad["refnr"]: ad for ad in ads}
    picks = []

    def pick(candidates):
        if len(picks) >= 3:
            return
        for refnr in candidates:
            if refnr in final and refnr not in picks:
                picks.append(refnr)
                return

    pick([r for r, n in notes.items() if "title" in n])
    pick(sorted(pii_count, key=pii_count.get, reverse=True))
    pick([r for r, n in notes.items() if "city" in n and "pii" in n
          and ENTITY.search(raw_by_refnr[r]["full_description"])])
    pick([r for r, n in notes.items() if "city" in n])
    write_examples(picks, raw_by_refnr, final)

    # summary
    names = {1: "Text cleaned", 2: f"Short ads (< {MIN_DESCRIPTION_CHARS} chars)", 3: "Missing title",
             4: "Near-duplicates", 5: "City names", 6: "Personal data", 7: "Age"}
    print(f"Read {len(raw)} ads from {RAW_FILE.relative_to(ROOT)} (file not changed)\n")
    print("Removed per step:")
    for step in range(1, 8):
        n = sum(1 for r in removed if r[1] == step)
        extra = f"  ({stats[step]})" if step in stats else ""
        print(f"  {step}. {names[step]:<26} {n:>4} removed{extra}")
    print(f"\nFinal: {len(ads)} ads (removed {len(raw) - len(ads)})")
    per_cat = {}
    for ad in ads:
        per_cat[ad["category"]] = per_cat.get(ad["category"], 0) + 1
    raw_cat = {}
    for ad in raw:
        raw_cat[ad["category"]] = raw_cat.get(ad["category"], 0) + 1
    for cat in raw_cat:
        print(f"  {cat:<10} {per_cat.get(cat, 0):>4}  (raw {raw_cat[cat]})")
    print(f"\nAge: {over_1y} ads older than 1 year, {over_2y} older than 2 years "
          f"(oldest {max(ages)} days)")
    print("\nCity names changed:")
    for old, new in sorted(renamed.items(), key=lambda kv: kv[1]):
        print(f"  {old} -> {new}")
    print(f"\nExamples (full text in {OUT_EXAMPLES.relative_to(ROOT)}): {', '.join(picks)}")
    print(f"Written: {OUT_JSONL.relative_to(ROOT)}, {OUT_CSV.relative_to(ROOT)}, "
          f"{OUT_REMOVED.relative_to(ROOT)}")


def write_examples(refnrs, raw_by_refnr, final):
    parts = ["# 3 ads before and after cleaning\n"]
    for refnr in refnrs:
        before, after = raw_by_refnr[refnr], final[refnr]
        parts.append(f"\n---\n\n## {refnr}\n\n| field | before | after |\n|---|---|---|")
        for f in FIELDS:
            if f != "full_description":
                b, a = before.get(f, "—"), after.get(f)
                parts.append(f"| {f} | {b} | {a} |" if b != a else f"| {f} | {b} | (same) |")
        parts.append(f"\n### Description before ({len(before['full_description'])} characters)\n")
        parts.append("```text\n" + before["full_description"] + "\n```")
        parts.append(f"\n### Description after ({len(after['full_description'])} characters)\n")
        parts.append("```text\n" + after["full_description"] + "\n```")
    OUT_EXAMPLES.write_text("\n".join(parts) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
