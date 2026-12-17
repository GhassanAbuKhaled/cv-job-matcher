#!/usr/bin/env python3
"""Write the CV texts from the CV profile cards with an AI model.

Reads   data/cvs/cv_profiles.jsonl   the 1,200 cards (read only, never changed); 200 of them are "messy"
Writes  data/cvs/cvs.jsonl           one line per CV: facts from the card + the CV text (Markdown) + check results
        data/cvs/progress.jsonl      one line per finished CV, so a stopped run can continue
        data/cvs/cvs_report.md       counts and check results (also printed)
        data/cvs/example_cvs.md      CVs to read: a junior, a senior, a career changer and two messy CVs

    .venv/bin/python scripts/make_cvs.py --limit 10          # test run: the next 10 cards
    .venv/bin/python scripts/make_cvs.py --only cv_0601 ...  # only these cards (if not written yet)
    .venv/bin/python scripts/make_cvs.py                     # all cards that are not done yet
    .venv/bin/python scripts/make_cvs.py --show cv_0002      # print saved CVs (no API call)
    .venv/bin/python scripts/make_cvs.py --plan cv_0002      # print what the model gets for a card (no API call)
    .venv/bin/python scripts/make_cvs.py --redo cv_0002      # write these CVs again
    .venv/bin/python scripts/make_cvs.py --redo-problems     # write again every CV that fails a check
    .venv/bin/python scripts/make_cvs.py --report            # only check the saved CVs and write the report

Needs the model provider SDK (.venv/bin/pip install -r requirements.txt)
and the API key variable expected by this script in .env.
"""

import argparse
import hashlib
import json
import os
import random
import re
import statistics
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from itertools import combinations
from pathlib import Path

import anthropic

from extract_jobs import ENV_FILE, PRICES, ROOT, load_env

CARDS_FILE = ROOT / "data" / "cvs" / "cv_profiles.jsonl"
OUT_DIR = ROOT / "data" / "cvs"
OUT_FILE = OUT_DIR / "cvs.jsonl"
PROGRESS_FILE = OUT_DIR / "progress.jsonl"
REPORT_FILE = OUT_DIR / "cvs_report.md"
EXAMPLES_FILE = OUT_DIR / "example_cvs.md"

MODEL = "claude-haiku-5-5"
EFFORT = "medium"          # low | medium | high: how much the model thinks before it answers
MAX_TOKENS = 16000         # thinking counts toward this limit
WORKERS = 4                # requests at the same time
MAX_ATTEMPTS = 3           # first answer + up to 2 fixes when a check fails
STOP_AFTER_FAILURES = 10   # failed CVs in a row before the script stops
SIMILAR = 0.5              # two CVs with more 5-word sequences in common than this are "almost the same"
WORDS = {"short": (100, 400), "long": (180, 900)}  # outside this range: a warning, not a problem

# ---------------------------------------------------------------- prompt

SCHEMA = {
    "type": "object",
    "properties": {"cv_text": {"type": "string"}},
    "required": ["cv_text"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = """\
You write the text of one CV (Lebenslauf) for a made-up IT job seeker. The plan for the CV comes \
as JSON inside <cv_plan> tags. Answer with the JSON object of the output format: cv_text holds the \
whole CV as Markdown.

# Language
Write the whole CV in the language of cv_language ("de" = German, "en" = English): headings, \
summary, tasks. Texts in the plan are already in that language. Skill names, certificate names \
and English job titles stay as they are.

# Only what is in the plan
Every statement in the CV must come from the plan. Do not add anything:
- no skills, tools, versions, methods, companies, clients, products, numbers, percentages, team \
sizes, results or duties that are not in the plan
- no soft skills ("teamfähig", "belastbar", "communication skills"), hobbies, interests, \
references, driving licence
- no contact data, address, links, signature, or place-and-date line
You may shorten, merge, reorder and rephrase the tasks. Do not add a tool to a task that does \
not name it: the tech of an entry goes into its own line ("Technologien: ..." / "Tech: ..."). Never \
count years yourself: the only number of years of experience you may write is years_of_experience.

# Anonymous
- The person's name is not known. Write [NAME] where the name goes. No other placeholders.
- No date of birth, age, photo, gender, nationality, citizenship, place of birth, marital status, \
religion or residence permit.
- The gender must not be visible. The job and education titles in the plan are already neutral \
("Fachinformatiker/in", "Werkstudent/in", "Software Engineer"): copy them exactly. In German, use \
no other word about the person that shows a gender: no "Entwickler" or "Entwicklerin" on its own, \
no "erfahrener" / "erfahrene" before a title, no "Quereinsteiger", no "Herr" / "Frau". Write the \
summary without a noun for the person ("Backend-Entwicklung mit Java seit 2021 ...", "4 Jahre \
Berufserfahrung in ...") or with a neutral title from the plan. In English, no he / she / his / \
her: write without pronouns.
- All companies and schools are in the plan. Name no other company, client or product.

# Copy exactly
These must appear in the CV exactly as written in the plan (same spelling, same capitals):
- the title and the company or school of every experience and education entry (in the entry \
itself; in the summary, name the education in normal words, e.g. "Ausbildung als ...")
- the period of every experience entry, education entry and gap, e.g. "08/2024 – heute". Write \
every date in the format of the plan; never use another date format.
- every skill and method name. All of them appear in the skills section, also those used in the \
tasks.
- the name of every project and certificate in the plan
- the languages: German first, then English, then the others; each language on its own line \
with its level as in the plan ("Deutsch: C1", "Englisch: B2", "Spanisch: Muttersprache"). A \
language certificate goes on the line of its language. No grid of sub-levels.

# Sections
Each section starts with a Markdown heading "## ..." in the CV language. The first line is \
"# [NAME]", the second line the target_role and the location. Then, in this order unless the \
format says otherwise:
1. Profile summary (Profil / Kurzprofil / Profile / Summary): from the plan only: target role, \
years_of_experience ("4 Jahre Berufserfahrung", "4 years of experience"; write no number of years \
if it is 0), main skills, industries, education. years_of_experience counts IT jobs only, not \
internships, working-student jobs or jobs outside IT. For a career changer: the earlier work and \
the retraining.
2. Work experience (Berufserfahrung / Work experience): every experience entry, newest first, \
with period, title, company and place, and the tasks as bullets. Put each gap into the timeline \
where it falls, with its period and reason. Leave this section out only if the plan has no \
experience entries.
3. Education (Ausbildung / Education): every education entry, newest first, with period, title, \
school and place.
4. Skills (Kenntnisse / Skills): all skills and methods.
5. Languages (Sprachen / Languages).
6. Projects (Projekte / Projects) and certificates (Zertifikate / Certificates), only if the plan \
has them: each project with name, context, year and a short description, each certificate with \
its year.

# Format (cv_format)
- classic_table: the classic German tabular CV. Each entry starts with its period (on its own \
line, or in the left column of a Markdown table), then title, company and place; tasks as bullets.
- modern_profile: a strong profile summary, then a line with the 4–6 main skills; experience \
with bullets; skills grouped by area, each group on its own line with a short label.
- compact_one_page: dense. One line per entry: "period · title · company, place", then at most \
2 short bullets; all skills in one comma-separated line.
- skills_first: the skills section comes right after the summary, grouped by area (e.g. \
programming languages, frameworks, databases, cloud, tools, methods: use groups that fit the \
skills; a group label must not be a skill that is not in the plan), then experience, education, \
languages.
- europass: the Europass layout. Headings in German "Berufserfahrung", "Schul- und \
Berufsbildung", "Persönliche Fähigkeiten" with "### Sprachen" and "### Digitale Kompetenzen" \
(the skills); in English "Work experience", "Education and training", "Personal skills" with \
"### Languages" and "### Digital skills". Each entry: period on its own line, then title, \
organisation and place, then the tasks. A short profile summary comes first. No block of \
personal data.
- project_list: in each job, the tasks are grouped into 1–3 short project descriptions with the \
tech used ("Projekt: ..." / "Project: ..."). Name the projects with words from the tasks, never \
with new names, clients or results. Projects from the plan get their own section.

# Length (cv_length)
Length comes from detail, never from added facts.
- short: summary of 2 sentences; at most 2 bullets per entry (shorten and merge tasks); no tech \
lines; one line per project.
- long: summary of 3–4 sentences; every task as its own bullet; a tech line for each entry that \
has tech; each project with its description and tech.
"""

# Changes to the model, prompt or schema change this id, and then every CV is written again,
# so all CVs in the output always follow the same rules.
PROMPT_ID = hashlib.sha256(json.dumps([MODEL, EFFORT, SYSTEM_PROMPT, SCHEMA]).encode()).hexdigest()

# Messy CVs get this second block of the system prompt. The plan names the features in a "messy" block.
# Typos are not in it: they are added in code after the answer (add_typos), so they never hit a skill,
# title or date.
MESSY_RULES = """\
# Messy CV
This plan has a "messy" block. Many real CVs are less tidy than the rules above, and this CV must \
look like that: in the ways listed in messy.features, and only in those. Where a point below \
differs from a rule above, the point below wins. All other rules stay, above all: only what is in \
the plan; anonymous; titles, companies, schools, skill names, periods and language levels copied \
exactly.
- year_only_dates, mixed_date_formats: the periods in the plan are already written the messy way \
(only years, or formats mixed within the CV). Copy every period exactly as it is in the plan. Do \
not make them uniform and do not add months.
- unusual_section_order: the sections come in the order of messy.section_order, not in the usual \
order and not in the order of the format.
- no_section_titles: no section headings at all: no "## ..." lines, no bold lines and no labels \
that name a section (such as "Berufserfahrung", "Ausbildung", "Kenntnisse", "Sprachen", "Skills", \
"Experience"). The first line is still "# [NAME]". Separate the parts with a blank line or a line \
"---". Entries keep their period, title, company and place.
- long_skill_list: the skills section is one long list: every item of messy.skill_list (all \
skills and methods) on its own line, as a bullet or a plain line, in exactly that order, with no \
blank line inside the list. No groups, no labels inside the list, no sorting, no item twice, also \
when the format groups the skills or puts them in one line.
- mixed_languages: the parts named in messy.mixed_language.parts are written in \
messy.mixed_language.language ("en" = English, "de" = German): translate them. Everything else is \
in cv_language. Titles, companies, schools, skill names, periods and the language lines stay \
exactly as in the plan.
- short_tasks: every task is a short fragment of 2 to 5 words, not a sentence, e.g. "REST-APIs mit \
Spring Boot", "Code-Reviews", "Kundenberatung" / "REST APIs with Spring Boot", "Code reviews". \
Projects get one short line each.
- no_old_job_tasks: some old entries have no tasks in the plan. Write them with period, title, \
company and place only, with no bullets and no description.
"""
MESSY_PROMPT_ID = hashlib.sha256((PROMPT_ID + MESSY_RULES).encode()).hexdigest()

# ---------------------------------------------------------------- words in the CV language

PRESENT = {"de": "heute", "en": "present"}
MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTHS_EN_LONG = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
                  "October", "November", "December"]
MONTHS_DE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
             "November", "Dezember"]
# messy CVs with mixed_date_formats: every date gets one of these (03/2021, März 2021, 2021, ...)
MIXED_DATE_STYLES = {"de": ["{m:02d}/{y}", "{month} {y}", "{y}", "{m:02d}.{y}"],
                     "en": ["{m:02d}/{y}", "{mon} {y}", "{month} {y}", "{y}"]}
DATE_STYLES = {"de": [("{m:02d}/{y}", 7), ("{m:02d}.{y}", 3)],
               "en": [("{m:02d}/{y}", 5), ("{mon} {y}", 5)]}
LANGUAGE_DE = {"German": "Deutsch", "English": "Englisch", "Arabic": "Arabisch", "Chinese": "Chinesisch",
               "French": "Französisch", "Hindi": "Hindi", "Italian": "Italienisch", "Persian": "Persisch",
               "Polish": "Polnisch", "Portuguese": "Portugiesisch", "Romanian": "Rumänisch",
               "Spanish": "Spanisch", "Turkish": "Türkisch", "Ukrainian": "Ukrainisch", "Urdu": "Urdu",
               "Vietnamese": "Vietnamesisch", "Yoruba": "Yoruba"}
NATIVE = {"de": "Muttersprache", "en": "native"}
NATIVE_WORDS = ["muttersprache", "muttersprachlich", "native", "mother tongue"]
COUNTRY_DE = {"Germany": "Deutschland", "India": "Indien", "Turkey": "Türkei", "Mexico": "Mexiko",
              "Ukraine": "Ukraine", "Poland": "Polen", "Iran": "Iran", "Nigeria": "Nigeria",
              "Romania": "Rumänien", "Vietnam": "Vietnam", "Brazil": "Brasilien", "Italy": "Italien",
              "Pakistan": "Pakistan", "China": "China", "Syria": "Syrien", "Egypt": "Ägypten",
              "Spain": "Spanien", "Colombia": "Kolumbien", "Argentina": "Argentinien"}
KIND = {"job": "job", "freelance": "freelance work", "internship": "internship",
        "werkstudent": "working-student job", "non_it_job": "job outside IT (before the career change)",
        "bachelor": "bachelor", "master": "master", "phd": "doctorate", "ausbildung": "vocational training",
        "retraining": "retraining", "dropout": "studies not finished"}

# ---------------------------------------------------------------- neutral titles

# German person nouns: "Entwickler" / "Entwicklerin" -> "Entwickler/in". They are German words, so
# they are changed wherever they stand ("Webentwickler", "Backend-Entwickler", "Lehrer für ...").
PERSON_STEMS = ("Entwickler", "Informatiker", "Leiter", "Lehrer", "Redakteur", "Ingenieur", "Laborant",
                "Elektroniker", "Mechaniker", "Therapeut", "Pfleger", "Berater", "Student")
# Also English words ("Data Analyst", "UX Designer"): changed only inside a German compound ("Datenanalyst").
COMPOUND_STEMS = ("analyst", "designer", "administrator")
STEM_RE = re.compile(r"((?:" + "|".join(f"[{s[0]}{s[0].lower()}]{s[1:]}" for s in PERSON_STEMS) + r")"
                     r"|(?<=[a-zäöüß])(?:" + "|".join(COMPOUND_STEMS) + r"))(?:in)?\b(?!/)")


def neutral_title(text):
    """A German job or education title in a form that does not show a gender.

    Only for German CVs: English titles have no gender, and "Working Student" would become "Student/in".
    """
    text = re.sub(r"\b(Ausbildung|Umschulung) zu[mr] ", r"\1: ", text)
    text = re.sub(r"\bPhysiotherapeuten\b", "Physiotherapeut", text)
    text = re.sub(r"([Kk]auf|[Ff]ach)(?:mann|frau)\b(?!/)", r"\1mann/-frau", text)
    text = re.sub(r"\b(?:Koch|Köchin)\b(?!/)", "Koch/Köchin", text)
    return STEM_RE.sub(r"\1/in", text)


# ---------------------------------------------------------------- the plan the model gets

def date_style(card):
    """The date format of one CV: picked at random, but the same on every run (seeded with the id)."""
    styles, weights = zip(*DATE_STYLES[card["cv_language"]])
    return random.Random(card["cv_id"]).choices(styles, weights)[0]


def fmt_date(value, card):
    lang = card["cv_language"]
    if value == "present":
        return PRESENT[lang]
    year, month = map(int, value.split("-"))
    return date_style(card).format(m=month, y=year, mon=MONTHS_EN[month - 1])


def period(entry, card):
    return f"{fmt_date(entry['from'], card)} – {fmt_date(entry['to'], card)}"


def place(city, country, lang):
    if country == "Germany":
        return city
    return f"{city}, {COUNTRY_DE.get(country, country) if lang == 'de' else country}"


def title(text, card):
    return neutral_title(text) if card["cv_language"] == "de" else text


def language_lines(card):
    """[(language name, level label, certificate or None)], German first, in the CV language."""
    lang = card["cv_language"]
    name = (lambda n: LANGUAGE_DE.get(n, n)) if lang == "de" else (lambda n: n)
    level = lambda lv: NATIVE[lang] if lv == "native" else lv
    lines = [(name("German"), level(card["german_level"]), card["german_certificate"]),
             (name("English"), level(card["english_level"]), None)]
    lines += [(name(o["language"]), level(o["level"]), None) for o in card["other_languages"]]
    return lines


def year_period(entry, card):
    """The period with years only: "2019 – 2021", "2023 – heute", or "2022" when both years are the same."""
    start = entry["from"][:4]
    end = PRESENT[card["cv_language"]] if entry["to"] == "present" else entry["to"][:4]
    return start if start == end else f"{start} – {end}"


def mixed_period(entry, card, rng, used):
    """A period whose two dates may have different formats: "März 2019 – 08/2021"."""
    lang = card["cv_language"]

    def one(value):
        if value == "present":
            return PRESENT[lang]
        year, month = map(int, value.split("-"))
        style = rng.choice(MIXED_DATE_STYLES[lang])
        used.add(style)
        month_name = (MONTHS_DE if lang == "de" else MONTHS_EN_LONG)[month - 1]
        return style.format(m=month, y=year, mon=MONTHS_EN[month - 1], month=month_name)

    start, end = one(entry["from"]), one(entry["to"])
    return start if start == end else f"{start} – {end}"


def periods(card):
    """The period of every entry as it must be written: {("experience", 0): "08/2024 – heute", ...}.

    Normal CVs: one date format per CV. Messy CVs: years only, or the formats mixed (at least two).
    """
    entries = [(kind, i, e) for kind in ("experience", "education", "gaps") for i, e in enumerate(card[kind])]
    features = card.get("messy_features", [])
    if "year_only_dates" in features:
        return {(kind, i): year_period(e, card) for kind, i, e in entries}
    if "mixed_date_formats" in features:
        rng = random.Random(f"dates-{card['cv_id']}")
        for _ in range(100):  # draw again until the CV has at least two formats
            used = set()
            out = {(kind, i): mixed_period(e, card, rng, used) for kind, i, e in entries}
            if len(used) >= 2:
                break
        return out
    return {(kind, i): period(e, card) for kind, i, e in entries}


def without_tasks(card):
    """Messy no_old_job_tasks: the oldest experience entry (the two oldest from 4 entries on) gets no tasks."""
    if "no_old_job_tasks" not in card.get("messy_features", []):
        return set()
    n = len(card["experience"])
    return set(range(n - (2 if n >= 4 else 1), n))


SECTION_ORDER = ["profile summary", "work experience", "education", "skills", "languages", "projects",
                 "certificates"]


def messy_block(card, plan):
    """What the model needs for the messy features of a card, or None (normal CV, or typos only)."""
    features = [f for f in card.get("messy_features", []) if f != "typos"]
    if not features:
        return None
    block = {"features": features}
    cid = card["cv_id"]
    if "long_skill_list" in features:  # the card's skills and methods, one per line, unsorted
        items = card["skills"] + card["methods"]
        rng = random.Random(f"skills-{cid}")
        while items == card["skills"] + card["methods"]:
            items = rng.sample(items, len(items))
        block["skill_list"] = items
    if "unusual_section_order" in features:
        have = [s for s in SECTION_ORDER if s in ("profile summary", "skills", "languages")
                or plan.get({"work experience": "experience"}.get(s, s))]
        rng = random.Random(f"sections-{cid}")
        order = list(have)
        # shuffle until the order is clearly not the usual one: at least 3 pairs the other way round
        while sum(have.index(a) > have.index(b) for i, a in enumerate(order) for b in order[i + 1:]) < 3:
            rng.shuffle(order)
        block["section_order"] = order
    if "mixed_languages" in features:
        rng = random.Random(f"mixed-{cid}")
        parts = [] if "no_section_titles" in features else ["section headings"]
        parts.append("profile summary")
        exp = [e for e in plan["experience"] if e["tasks"]]
        older = exp[max(1, len(exp) // 2):] if len(exp) >= 2 else exp
        if older:
            parts.append("tasks of: " + "; ".join(f"{e['title']} ({e['period']})" for e in older))
        block["mixed_language"] = {"language": "en" if card["cv_language"] == "de" else "de",
                                   "parts": rng.sample(parts, min(len(parts), rng.choice([1, 2])))}
    return block


def make_plan(card):
    """The card as the model sees it: no name, origin or background; neutral titles; dates as they must be written."""
    lang = card["cv_language"]
    per = periods(card)
    bare = without_tasks(card)
    plan = {
        "cv_language": lang,
        "cv_format": card["cv_format"],
        "cv_length": card["cv_length"],
        "target_role": title(card["target_role"], card),
        "location": place(card["city"], card["country"], lang),
        "years_of_experience": card["experience_years"],
        "career_changer": card["career_changer"],
        "currently_employed": card["currently_employed"],
        "experience": [{
            "period": per[("experience", i)], "kind": KIND[e["type"]], "title": title(e["role"], card),
            "company": e["company"], "place": place(e["city"], e["country"], lang),
            "industry": e["industry"], "tasks": [] if i in bare else e["tasks"], "tech": [] if i in bare else e["tech"],
        } for i, e in enumerate(card["experience"])],
        "education": [{
            "period": per[("education", i)], "kind": KIND[e["type"]], "title": title(e["title"], card),
            "school": e["school"], "place": place(e["city"], e["country"], lang),
            **({"tasks": e["tasks"]} if e["tasks"] else {}), **({"tech": e["tech"]} if e["tech"] else {}),
        } for i, e in enumerate(card["education"])],
        "gaps": [{"period": per[("gaps", i)], "reason": g["reason"]} for i, g in enumerate(card["gaps"])],
        "skills": card["skills"],
        "methods": card["methods"],
        "languages": [{"language": n, "level": lv, **({"certificate": c} if c else {})}
                      for n, lv, c in language_lines(card)],
        "projects": [{"name": p["name"], "context": p["context"], "year": p["year"],
                      "description": p["description"], "tech": p["tech"]} for p in card["projects"]],
        "certificates": [{"name": c["name"], "year": c["year"]} for c in card["certificates"]],
    }
    plan = {k: v for k, v in plan.items() if v != [] or k in ("experience", "skills")}
    messy = messy_block(card, plan)
    if messy:
        plan["messy"] = messy
    return plan


def plan_text(card):
    return json.dumps(make_plan(card), ensure_ascii=False, indent=1)


def uses_messy_rules(card):
    """The model gets MESSY_RULES: the card has a messy feature other than typos."""
    return any(f != "typos" for f in card.get("messy_features", []))


def input_hash(card):
    prompt_id = MESSY_PROMPT_ID if uses_messy_rules(card) else PROMPT_ID
    return hashlib.sha256((prompt_id + plan_text(card)).encode()).hexdigest()[:16]


# ---------------------------------------------------------------- checks

# Skill names from all cards: a name that is in a CV but not in its plan was added by the model.
# Left out: names that are also everyday words.
AMBIGUOUS_SKILLS = {"Go", "R", "Composer", "Combine", "Flux", "Cursor", "Express", "Dagger", "Transformers",
                    "Networking"}
REAL_COMPANIES = [
    "Google", "Amazon", "Microsoft", "Apple", "Facebook", "IBM", "SAP", "Siemens", "BMW", "Volkswagen",
    "Mercedes-Benz", "Daimler", "Bosch", "Allianz", "Deutsche Bank", "Commerzbank", "Telekom", "Lufthansa",
    "Zalando", "Otto", "Lidl", "Aldi", "Rewe", "Edeka", "DHL", "Deutsche Bahn", "BASF", "Bayer", "Henkel",
    "Infosys", "Wipro", "Tata", "TCS", "Accenture", "Capgemini", "Deloitte", "PwC", "KPMG", "Spotify",
    "Netflix", "Uber", "Airbnb", "Tesla", "Delivery Hero", "HelloFresh", "N26", "Celonis", "Personio",
    "Check24", "Trivago", "Adidas", "Puma", "Porsche", "Audi", "Continental", "Infineon", "Vodafone",
    "IONOS", "Axel Springer", "Bertelsmann",
]
# Personal data and extras that a CV here must not have (checked as whole words, any case)
BANNED = {
    "de": ["geboren", "Geburtsdatum", "Geburtsort", "Geburtstag", "Jahre alt", "Staatsangehörigkeit",
           "Nationalität", "Staatsbürgerschaft", "Familienstand", "verheiratet", "ledig", "Religion",
           "Konfession", "Foto", "Lichtbild", "Aufenthaltstitel", "Aufenthaltserlaubnis", "Arbeitserlaubnis",
           "Blaue Karte", "Visum", "Führerschein", "Hobbys", "Hobbies", "Interessen", "Freizeit",
           "Referenzen", "Unterschrift", "Telefon", "Handy", "E-Mail", "Adresse", "Anschrift", "LinkedIn",
           "Xing", "teamfähig", "Teamfähigkeit", "belastbar", "Belastbarkeit", "kommunikationsstark",
           "Kommunikationsstärke", "zuverlässig", "Zuverlässigkeit", "lernbereit", "Lernbereitschaft",
           "Quereinsteiger", "Quereinsteigerin"],
    "en": ["born", "date of birth", "birthday", "years old", "nationality", "citizenship", "citizen",
           "marital", "married", "religion", "photo", "visa", "work permit", "residence permit",
           "Blue Card", "driving licence", "driving license", "driver's license", "hobbies", "interests",
           "references", "signature", "phone", "email", "e-mail", "address", "LinkedIn", "team player",
           "communication skills", "problem-solving skills", "detail-oriented", "self-motivated",
           "hard-working", "reliable"],
}
ENGLISH_GENDER = re.compile(r"\b(?:he|she|him|his|her|hers|himself|herself|Mr|Mrs|Ms|Miss|male|female|"
                            r"salesman|saleswoman|chairman|businessman|businesswoman|waitress)\b", re.I)
# German: female forms ("Entwicklerin", "Studentin", "Kauffrau") ...
GERMAN_FEMALE = re.compile(r"(?<![/\w-])(\w+(?:erin|eurin|orin|ystin|istin|antin|entin|eutin)(?:nen)?|Köchin|"
                           r"\w*(?:[Kk]auf|[Ff]ach)frau)\b(?!\s+und\s)")
# ... male forms that are not written as "…/in" ...
GERMAN_MALE = re.compile(r"(?<![\w/])(\w*(?:" + "|".join(f"[{s[0]}{s[0].lower()}]{s[1:]}" for s in PERSON_STEMS
                                                   + ("Quereinsteiger", "Absolvent", "Spezialist", "Experte",
                                                      "Mitarbeiter", "Praktikant", "Programmierer", "Techniker",
                                                      "Freiberufler", "Architekt", "Wissenschaftler"))
                         + r")|\w+[a-zäöüß](?:" + "|".join(COMPOUND_STEMS) + r")|Koch|\w*[Kk]aufmann|\w*[Ff]achmann)"
                         r"\b(?!\s*/|\*in|:in|_in|\(in\)|In\b)")
# ... and adjectives with a male or female ending before a title: "erfahrener" before any noun,
# "erfahrene" only before a job word ("erfahrene Software Engineer"; "erfahrene Fachkraft" is neutral)
GERMAN_ADJECTIVE = re.compile(
    r"\b((?:[Ee]rfahren|[Mm]otiviert|[Ee]ngagiert|[Aa]mbitioniert|[Ll]eidenschaftlich|[Vv]ersiert|"
    r"[Qq]ualifiziert|[Zz]ertifiziert|[Aa]usgebildet|[Gg]eprüft)(?:er(?=\s+[A-ZÄÖÜ])|e(?=\s+(?:\S+\s+){0,2}"
    r"(?:Engineer|Developer|Scientist|Analyst|Architect|Administrator|Consultant|Designer|Lead|\w*[Ee]ntwickler|"
    r"\w*[Ii]nformatiker)\b)))")
# ... and an article before a neutral title: "zur Fachinformatiker/in" shows the gender through the article
GERMAN_ARTICLE = re.compile(r"\b((?:zum|zur|ein|eine|einen|einem|einer|eines|der|die|den|dem|des)\s+"
                            r"(?:[\w.]+\s+)?[\w.-]+(?:/-?in|/-frau|/Köchin))(?![\w-])", re.I)
SECTIONS = {
    "profile summary": r"profil|profile|summary|über mich|about me",
    "work experience": r"erfahrung|experience|werdegang|employment",
    "education": r"ausbildung|bildung|studium|education",
    "skills": r"kenntnisse|skills|kompetenzen|fähigkeiten|technologien|technologies|tech stack",
    "languages": r"sprache|language",
    "projects": r"projekt|project",
    "certificates": r"zertifi|certific",
}


def clean(text):
    """The CV without Markdown marks and with one kind of dash and space: for comparing strings."""
    text = re.sub(r"[*_`\\]", "", text)
    text = re.sub(r"[–—‐‑]", "-", text)
    return re.sub(r"[ \t ]+", " ", text)


def name_regex(name):
    """A name as a regex: words may be joined by spaces or hyphens; not part of a longer word."""
    parts = [re.escape(p) for p in re.split(r"[\s-]+", name.strip()) if p]
    return r"(?<![\w.#+])" + r"[\s-]+".join(parts) + r"(?![\w#+])"


def has(text, name, case=False):
    return re.search(name_regex(clean(name)), text, 0 if case else re.I) is not None


def has_period(text, value):
    if " – " not in value:  # a messy period with one date only ("2022": start and end in the same year)
        return re.search(r"(?<![\d/.])" + re.escape(clean(value).strip().lower()) + r"(?![\d/.])", text.lower()) is not None
    start, end = (re.escape(clean(p).strip().lower()) for p in value.split(" – "))
    return re.search(start + r"\s*(?:-|bis|to|until)\s*" + end, text.lower()) is not None


def card_numbers(card, plan_json):
    """Numbers the CV may use: all numbers in the plan, plus years from the months of each entry."""
    numbers = {int(n) for n in re.findall(r"\d+", plan_json)}
    non_it = 0
    for e in card["experience"]:
        numbers.update({e["months"] // 12, round(e["months"] / 12)})
        non_it += e["months"] if e["type"] == "non_it_job" else 0
    numbers.update({non_it // 12, round(non_it / 12), card["experience_years"]})
    return numbers


def check_cv(cv_text, card, skill_vocab):
    """Check one CV against its card. Returns (problems, warnings): problems break a rule, warnings are style."""
    plan = make_plan(card)
    plan_json = json.dumps(plan, ensure_ascii=False)
    lang = card["cv_language"]
    text = clean(cv_text)
    problems = []
    messy = card.get("messy", False)
    features = card.get("messy_features", [])
    mixed = "mixed_languages" in features

    def problem(kind, detail):
        problems.append(f"{kind}: {detail}")

    # planned facts
    for skill in card["skills"]:
        if not has(text, skill, case=len(skill) <= 2):
            problem("missing skill", skill)
    for method in card["methods"]:
        if not re.search(r"\bagil" if method == "Agile" else name_regex(method), text, re.I):
            problem("missing method", method)
    for e in plan["experience"]:
        for field in ("title", "company"):
            if not has(text, e[field]):
                problem("missing job", f"{field} {e[field]!r} ({e['period']})")
    for e in plan.get("education", []):
        for field in ("title", "school"):
            if not has(text, e[field]):
                problem("missing education", f"{field} {e[field]!r} ({e['period']})")
    card_entries = card["experience"] + card["education"] + card["gaps"]  # same order as in the plan
    for e, c in zip(plan["experience"] + plan.get("education", []) + plan.get("gaps", []), card_entries):
        # messy CVs: the period with years only is also accepted ("2019 – 2021" for "03/2019 – 08/2021")
        if not has_period(text, e["period"]) and not (messy and has_period(text, year_period(c, card))):
            problem("missing date", f"{e['period']} ({e.get('title') or e.get('reason')})")
    for p in plan.get("projects", []):
        if not has(text, p["name"]):
            problem("missing project", p["name"])
    for c in plan.get("certificates", []):
        if not has(text, c["name"]):
            problem("missing certificate", c["name"])

    # languages: a line with the language and its level, and no other CEFR level next to the language
    languages = language_lines(card)
    for i, (name, level, certificate) in enumerate(languages):
        kind = "German level" if i == 0 else "language level"
        lines = [line for line in text.splitlines() if re.search(rf"\b{name}\b", line, re.I)]
        labels = NATIVE_WORDS if level == NATIVE[lang] else [level]
        if not any(re.search(rf"\b{re.escape(lb)}", line, re.I) for line in lines for lb in labels):
            problem(kind, f"no line with {name} and {level}")
        # the level of a language is what follows its name, up to the next language
        # ("Deutsch (C1), Englisch (C1) und Spanisch (Muttersprache)")
        others = "|".join(re.escape(n) for n, _, _ in languages if n != name)
        wrong = set()
        for line in lines:
            for m in re.finditer(rf"\b{name}\b", line, re.I):
                rest = line[m.end():]
                nxt = re.search(rf"\b(?:{others})\b", rest, re.I) if others else None
                wrong |= set(re.findall(r"\b[ABC][12]\b", rest[:nxt.start()] if nxt else rest)) - {level}
        if wrong:
            problem(kind, f"{name} written with {', '.join(sorted(wrong))}, plan says {level}")
        # certificate: same words, punctuation free ("TestDaF, TDN 4" for "TestDaF (TDN 4)")
        if certificate and not re.search(r"(?<!\w)" + r"\W+".join(map(re.escape, re.findall(r"\w+", certificate)))
                                         + r"(?!\w)", text, re.I):
            problem(kind, f"certificate {certificate!r} missing")

    # sections
    headings = [line.lower() for line in text.splitlines()
                if line.lstrip().startswith("#") or re.fullmatch(r"\s*\*\*[^*]+\*\*:?\s*", line)]
    headings += [line.lower() for line in cv_text.splitlines() if re.fullmatch(r"\s*\*\*[^*]+\*\*:?\s*", line)]
    needed = ["profile summary", "skills", "languages"]
    needed += ["work experience"] if plan["experience"] else []
    needed += ["education"] if plan.get("education") else []
    needed += ["projects"] if plan.get("projects") else []
    needed += ["certificates"] if plan.get("certificates") else []
    if "no_section_titles" not in features:
        for section in needed:
            if not any(re.search(SECTIONS[section], h) for h in headings):
                problem("missing section", section)
    problems += [f"messy: {p}" for p in check_messy(cv_text, card, plan, plan_json)]

    # anonymous
    if "[NAME]" not in cv_text:
        problem("name", "[NAME] is missing")
    for placeholder in set(re.findall(r"\[[^\]\n]*\]", cv_text)) - {"[NAME]"}:
        problem("placeholder", placeholder)
    for part in re.split(r"[\s-]+", card["name"]):
        if len(part) >= 3 and part not in plan_json and re.search(rf"\b{re.escape(part)}\b", cv_text):
            problem("name", f"the person's name ({part}) is in the CV")
    for word in (BANNED["de"] + BANNED["en"] if mixed else BANNED[lang]):
        if re.search(rf"\b{re.escape(word)}\b", text, re.I) and not re.search(rf"\b{re.escape(word)}\b", plan_json, re.I):
            problem("not allowed", word)
    if re.search(r"@|https?:|www\.", text):
        problem("not allowed", "contact data or link")
    if lang == "en" or mixed:  # a mixed CV has both languages: both checks
        for m in sorted(set(ENGLISH_GENDER.findall(text))):
            problem("gender", m)
    if lang == "de" or mixed:
        for pattern in (GERMAN_FEMALE, GERMAN_MALE, GERMAN_ADJECTIVE):
            in_plan = set(pattern.findall(clean(plan_json)))  # words the card itself has: not the model's fault
            if lang == "en":
                in_plan |= {"Student", "student", "Students", "students"}  # English words in an English CV
            for m in sorted(set(pattern.findall(text)) - in_plan):
                problem("gender", m)
        for m in sorted(set(GERMAN_ARTICLE.findall(text))):
            problem("gender", f"{m} (the article shows a gender; write it without an article, "
                              f"e.g. \"als Fachinformatiker/in\" or \"Umschulung: Fachinformatiker/in\")")

    # nothing added: skills, companies, numbers
    allowed = [s for s in skill_vocab if re.search(name_regex(s), plan_json)]
    masked = text
    for s in sorted(allowed, key=len, reverse=True):
        masked = re.sub(name_regex(s), " § ", masked)
    for s in skill_vocab:
        if s not in AMBIGUOUS_SKILLS and s not in allowed and re.search(name_regex(s), masked):
            problem("added skill", s)
    for company in REAL_COMPANIES:
        if company not in plan_json and re.search(rf"\b{re.escape(company)}\b", masked):
            problem("added company", company)
    numbers = card_numbers(card, plan_json)
    body = re.sub(r"(?m)^\s*\d+[.)]\s", "", text)  # numbered lists
    for n in sorted({int(n) for n in re.findall(r"\d+", body)} - numbers):
        problem("added number", str(n))
    if re.search(r"%|\bProzent\b|\bpercent\b", text, re.I) and "%" not in plan_json:
        problem("added number", "a percentage")
    said = re.findall(r"(\d+)\s*\+?\s*(?:Jahre|Jahren|years?)\b[^.\n]{0,40}?(?:[Ee]rfahrung|[Ee]xperience|"
                      r"Berufspraxis)", text)
    allowed_years = {card["experience_years"]} | {e["months"] // 12 for e in card["experience"]
                                                  if e["type"] == "non_it_job"}
    for n in sorted({int(n) for n in said} - allowed_years):
        problem("years of experience", f"says {n}, plan says {card['experience_years']}")

    words = len(re.findall(r"\w+", cv_text))
    low, high = WORDS[card["cv_length"]]
    warnings = [] if low <= words <= high else [f"length: {words} words, {card['cv_length']} should be {low}–{high}"]
    return problems, warnings


# ---------------------------------------------------------------- checks of the messy features

# "## ..." headings: the first section a heading names, most specific first ("Sprachkenntnisse" is
# languages, not skills; "Zertifikate & Weiterbildung" is certificates, not education)
SECTION_PRIORITY = ["languages", "certificates", "projects", "work experience", "education", "skills",
                    "profile summary"]
HEADING_WORDS = {  # section words that belong to one language only
    "en": r"\b(?:experience|education|languages|summary|profile|projects|certificates|employment)\b",
    "de": r"(?:erfahrung|ausbildung|bildung|kenntnisse|sprachen|profil\b|projekte|zertifikate|werdegang|fähigkeiten)",
}
# small words of one language only ("in" and "an" are in both, so they do not count)
STOPWORDS = {"en": {"and", "with", "for", "the", "of", "to", "from", "using", "on", "by", "into"},
             "de": {"und", "mit", "für", "von", "der", "die", "das", "des", "dem", "den", "im", "zur", "zum",
                    "bei", "sowie", "auf", "aus", "einer", "eines", "nach", "zu", "über"}}
TECH_LABEL = re.compile(r"^\s*(?:[-*•]\s*)?(?:Tech|Technologien|Technologies|Stack|Tools|Tech-Stack)\b", re.I)
BULLET = re.compile(r"^\s*(?:[-*•]|\d+\.)\s+(.*)$")


def section_sequence(cv_text):
    """The sections in the order of their "## " headings."""
    seq = []
    for line in cv_text.splitlines():
        if re.match(r"\s*##\s", line):
            heading = clean(line).lower()
            section = next((s for s in SECTION_PRIORITY if re.search(SECTIONS[s], heading)), None)
            if section and section not in seq:
                seq.append(section)
    return seq


MESSY_PROBLEMS = [  # the messy feature a "messy: ..." problem is about, by the start of its text
    ("sections are in the order", "unusual_section_order"), ("section titles", "no_section_titles"),
    ("the skill", "long_skill_list"), ("tasks have more than", "short_tasks"),
    ("the section headings are not in", "mixed_languages"), ("no text in", "mixed_languages"),
]


def messy_feature_of(problem):
    text = problem.split(":", 1)[1].strip()
    return next((f for start, f in MESSY_PROBLEMS if re.match(r"\d* ?" + re.escape(start), text)), "other")


def count_words(text, words):
    return sum(w in words for w in re.findall(r"[^\W\d_]+", text.lower()))


def check_messy(cv_text, card, plan, plan_json):
    """Is each messy feature of the plan in the CV? Returns problems (without the "messy: " prefix)."""
    features = card.get("messy_features", [])
    text = clean(cv_text)
    out = []
    if "unusual_section_order" in features:
        planned = plan["messy"]["section_order"]
        got = [s for s in section_sequence(cv_text) if s in planned]
        want = [s for s in planned if s in got]
        if got != want:
            out.append(f"sections are in the order {', '.join(got)}; the plan says {', '.join(planned)}")
    if "no_section_titles" in features:
        titles = []
        for line in cv_text.splitlines()[1:]:
            words = re.findall(r"[^\W\d_]+", clean(line))
            heading_like = (line.lstrip().startswith("#") or re.fullmatch(r"\s*\*\*[^*]+\*\*:?\s*", line)
                            or re.fullmatch(r"\s*[^\W\d_][\w &/-]*:\s*", line))
            if heading_like and len(words) <= 4 and any(re.search(SECTIONS[s], clean(line).lower()) for s in SECTIONS) \
                    and not any(has(clean(line), e[k]) for e in plan["experience"] + plan.get("education", [])
                                for k in ("title", "company", "school") if k in e):
                titles.append(clean(line).strip())
        if titles:
            out.append(f"section titles: {'; '.join(titles)} (this CV has no section titles)")
    if "long_skill_list" in features:
        items = plan["messy"]["skill_list"]
        blocks = [b for b in re.split(r"\n\s*\n", text)
                  if all(has(b, s, case=len(s) <= 2) or (s == "Agile" and re.search(r"\bagil", b, re.I))
                         for s in items)]
        if not blocks:
            out.append("the skills and methods are not all in one list (no blank line inside the list)")
        elif not any(len([line for line in b.splitlines() if line.strip()]) >= 0.8 * len(items) for b in blocks):
            out.append("the skill list is not one item per line")
    if "short_tasks" in features:
        names = [p["name"] for p in plan.get("projects", [])] + [c["name"] for c in plan.get("certificates", [])]
        names += [n for n, _, _ in language_lines(card)]
        long = []
        for line in text.splitlines():
            m = BULLET.match(line)
            if not m or TECH_LABEL.match(line) or any(has(line, n) for n in names):
                continue
            rest = m.group(1)
            for skill in sorted(card["skills"] + card["methods"], key=len, reverse=True):
                rest = re.sub(name_regex(skill), " ", rest, flags=re.I)
            if len(re.findall(r"[^\W\d_]+", rest)) <= 3:  # a list of skills ("Backend: Java, Kotlin, ...")
                continue
            if len(re.findall(r"[^\W\d_]+", m.group(1))) > 8:
                long.append(m.group(1).strip())
        if long:
            out.append(f"{len(long)} tasks have more than 8 words, e.g. \"{long[0][:80]}\"")
    if "mixed_languages" in features:
        mixed = plan["messy"]["mixed_language"]
        other = mixed["language"]
        if "section headings" in mixed["parts"]:
            heads = [clean(line).lower() for line in cv_text.splitlines() if re.match(r"\s*##\s", line)]
            if sum(bool(re.search(HEADING_WORDS[other], h)) for h in heads) < 2:
                out.append(f"the section headings are not in {'English' if other == 'en' else 'German'}")
        if any(p != "section headings" for p in mixed["parts"]):
            # small words of the other language that are not in the texts of the plan (titles, tasks, ...;
            # not the JSON keys such as "years_of_experience"): at least one means a part was translated
            content = [plan["target_role"], plan["location"]]
            for e in plan["experience"] + plan.get("education", []):
                content += [e["title"], e.get("company", ""), e.get("school", ""), e["place"],
                            e.get("industry", "")] + e.get("tasks", [])
            content += [g["reason"] for g in plan.get("gaps", [])]
            content += [x for p in plan.get("projects", []) for x in (p["name"], p["context"], p["description"])]
            content += [c["name"] for c in plan.get("certificates", [])]
            extra = count_words(text, STOPWORDS[other]) - count_words(clean(" ".join(content)), STOPWORDS[other])
            if extra < 1:
                out.append(f"no text in {'English' if other == 'en' else 'German'} "
                           f"({', '.join(p for p in mixed['parts'] if p != 'section headings')})")
    return out


# ---------------------------------------------------------------- typos (messy feature, in code)

TYPO_WORD = re.compile(r"(?<![\w/.@#+-])([A-Za-zÄÖÜäöüß]{6,})(?![\w/#+-])")
PERSON_WORD = re.compile("|".join(PERSON_STEMS + COMPOUND_STEMS), re.I)


def make_typo(word, rng):
    """One small typo inside the word (first and last letter stay): two letters swapped, one left out or doubled."""
    inner = range(1, len(word) - 1)
    kind = rng.choice(["swap", "drop", "double"])
    if kind == "swap":
        spots = [i for i in range(1, len(word) - 2) if word[i] != word[i + 1]]
        if spots:
            i = rng.choice(spots)
            return word[:i] + word[i + 1] + word[i] + word[i + 2:]
    if kind == "double":  # not next to the same letter: no "sss"
        spots = [i for i in inner if word[i] not in (word[i - 1], word[i + 1])]
        if spots:
            i = rng.choice(spots)
            return word[:i] + word[i] + word[i:]
    i = rng.choice(inner)
    return word[:i] + word[i + 1:]


def add_typos(cv_text, card, skill_vocab):
    """Messy typos: 2-3 small typos in normal words (2-4 from 200 words on). Returns (text, [{"word", "typo"}, ...]).

    Never in a skill, method, title, company, school, place, project or certificate name, language,
    date or heading: every word of these is protected, and so is every word of the 270 skill names.
    Only words of 6+ letters, not in caps, not joined to other words by "-" or "/". The same CV always
    gets the same typos (seeded with the CV id).
    """
    if "typos" not in card.get("messy_features", []):
        return cv_text, []
    plan = make_plan(card)
    keep = list(skill_vocab) + card["skills"] + card["methods"] + [card["target_role"], "[NAME]"]
    for e in plan["experience"] + plan.get("education", []):
        keep += [e["title"], e.get("company", ""), e.get("school", ""), e["place"], e["period"]]
    keep += [plan["target_role"], plan["location"]] + [g["period"] for g in plan.get("gaps", [])]
    keep += [p["name"] for p in plan.get("projects", [])] + [c["name"] for c in plan.get("certificates", [])]
    keep += [x for line in language_lines(card) for x in line if x]
    protected = {w.lower() for k in keep for w in re.findall(r"[^\W\d_]+", k)}

    rng = random.Random(f"typos-{card['cv_id']}")
    lines = cv_text.split("\n")
    spots = []
    for i, line in enumerate(lines):
        if i == 0 or line.lstrip().startswith("#") or re.fullmatch(r"[\s|:-]*", line) \
                or re.fullmatch(r"\s*\*\*[^*]+\*\*:?\s*", line):
            continue
        for m in TYPO_WORD.finditer(line):
            w = m.group(1)
            if w.lower() not in protected and not w.isupper() and not PERSON_WORD.search(w):
                spots.append((i, m.start(1), m.end(1), w))
    rng.shuffle(spots)
    want = rng.randint(2, 4 if len(re.findall(r"\w+", cv_text)) >= 200 else 3)
    chosen, lines_used = [], set()
    for spot in spots:  # different lines first
        if spot[0] not in lines_used and len(chosen) < want:
            chosen.append(spot)
            lines_used.add(spot[0])
    chosen += [s for s in spots if s not in chosen][:want - len(chosen)]
    typos = []
    for i, start, end, word in sorted(chosen, key=lambda s: (s[0], -s[1])):  # right to left within a line
        new = make_typo(word, rng)
        lines[i] = lines[i][:start] + new + lines[i][end:]
        typos.append((i, start, {"word": word, "typo": new}))
    return "\n".join(lines), [t for _, _, t in sorted(typos, key=lambda t: (t[0], t[1]))]


def finish(cv_text, card, skill_vocab):
    """The model's answer -> the CV text: gap labels off, then the typos of a messy CV.

    Returns (text, gap label lines removed, typos)."""
    text, gap_labels = remove_gap_labels(cv_text, card)
    text, typos = add_typos(text, card, skill_vocab)
    return text, gap_labels, typos


# ---------------------------------------------------------------- clean-up in code

GAP_LABEL = r"(?:Lücke im Lebenslauf|Lücke|Gap|Pause)"
GAP_LABEL_LEFT = re.compile(rf"\b{GAP_LABEL}\b", re.I)


def remove_gap_labels(cv_text, card):
    """Take the label off the gaps: "Lücke: Umzug nach Deutschland" -> "Umzug nach Deutschland".

    A real CV gives only the period and the reason. The model often adds "Lücke", "Lücke im
    Lebenslauf", "Gap" or "Pause"; this removes them in code, with no API call. Only lines of a gap
    are changed (lines with its reason or period, or right after its period).
    Returns (text, number of lines changed).
    """
    gaps = make_plan(card).get("gaps", [])
    if not gaps:
        return cv_text, 0
    reasons = [clean(g["reason"]).lower() for g in gaps]
    lines, out, changed, prev = cv_text.split("\n"), [], 0, ""
    for line in lines:
        here = clean(line)
        is_gap = (any(r in here.lower() for r in reasons)
                  or any(has_period(here, g["period"]) or has_period(prev, g["period"])
                         for g in gaps if " – " in g["period"]))
        if line.strip():
            prev = here
        if not is_gap or not GAP_LABEL_LEFT.search(line):
            out.append(line)
            continue
        if re.fullmatch(rf"[\s#*>|-]*{GAP_LABEL}[\s:*]*", line, re.I):  # the label alone on a line
            changed += 1
            continue
        up = lambda m: m.group(1)[:1].upper() + m.group(1)[1:]  # "Gap: caring for …" -> "Caring for …"
        new = re.sub(rf"\*\*{GAP_LABEL}:?\*\*:?\s*(\w)", up, line, flags=re.I)      # "**Gap:** Job search"
        new = re.sub(rf"\b{GAP_LABEL}\s*\(([^)\n]*)\)", up, new, flags=re.I)         # "Lücke (Jobsuche)"
        new = re.sub(rf"\b{GAP_LABEL}\s*[:,·|–-]\s*(\w)", up, new, flags=re.I)        # "Lücke: …", "Gap · …"
        new = re.sub(rf"\s*\({GAP_LABEL}\)", "", new, flags=re.I)                      # "Job search (gap)"
        new = re.sub(rf"\s*[:,·|–-]\s*{GAP_LABEL}[\s*]*$", "", new, flags=re.I)        # "10/2026 – heute · Lücke"
        changed += new != line
        out.append(new)
    return "\n".join(out), changed


# ---------------------------------------------------------------- API

class BadAnswer(Exception):
    """The model gave no usable answer for a card, also after the retries."""

    def __init__(self, message, usage):
        super().__init__(message)
        self.usage = usage


class Fatal(Exception):
    """An error that will hit every card (wrong key, no credit, unknown model): stop the run."""


def add_usage(total, usage):
    total["input"] += usage.input_tokens
    total["cache_write"] += usage.cache_creation_input_tokens or 0
    total["cache_read"] += usage.cache_read_input_tokens or 0
    total["output"] += usage.output_tokens  # thinking included


def cost(usage, model=MODEL):
    return sum(usage.get(k, 0) * price for k, price in PRICES[model].items()) / 1_000_000


def ask(client, messages, messy=False):
    # Two cache breakpoints for messy CVs: all CVs share the cached SYSTEM_PROMPT, messy CVs also MESSY_RULES
    system = [{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}]
    if messy:
        system.append({"type": "text", "text": MESSY_RULES, "cache_control": {"type": "ephemeral"}})
    try:
        return client.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            system=system,
            messages=messages,
            output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}},
        )
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError,
            anthropic.NotFoundError, anthropic.BadRequestError) as e:
        raise Fatal(f"{type(e).__name__}: {e.message}") from e
    # RateLimitError, 5xx and network errors: the SDK has already retried them (max_retries)


def read_answer(response):
    """(cv_text, None) or (None, why the answer cannot be used)."""
    if response.stop_reason == "refusal":
        category = response.stop_details.category if response.stop_details else None
        return None, f"the model declined to answer ({category})"
    if response.stop_reason == "max_tokens":
        return None, f"the answer was cut off at max_tokens={MAX_TOKENS}"
    try:
        data = json.loads("".join(b.text for b in response.content if b.type == "text"))
    except json.JSONDecodeError as e:
        return None, f"not valid JSON ({e.msg})"
    cv_text = data.get("cv_text") if isinstance(data, dict) else None
    if not isinstance(cv_text, str) or len(cv_text.strip()) < 100:
        return None, "no CV text in the answer"
    return cv_text.strip(), None


def write_one(client, card, skill_vocab):
    """One card -> dict(cv_text, problems, warnings, attempts, usage, model).

    When a check fails, the model gets its CV back with the list of problems and writes it again
    (up to MAX_ATTEMPTS answers). The answer with the fewest problems is kept.
    """
    first = {"role": "user", "content": f"<cv_plan>\n{plan_text(card)}\n</cv_plan>"}
    messages, usage, best, error, history = [first], Counter(), None, None, []
    for attempt in range(1, MAX_ATTEMPTS + 1):
        response = ask(client, messages, uses_messy_rules(card))
        add_usage(usage, response.usage)
        cv_text, error = read_answer(response)
        if error:
            history.append([f"no usable answer: {error}"])
            messages = [first]  # start again
            continue
        problems, warnings = check_cv(finish(cv_text, card, skill_vocab)[0], card, skill_vocab)
        history.append(problems)
        if best is None or len(problems) <= len(best["problems"]):
            best = {"cv_text": cv_text, "problems": problems, "warnings": warnings, "model": response.model}
        if not problems:
            break
        note = ("Your CV breaks these rules:\n" + "\n".join(f"- {p}" for p in problems)
                + "\nWrite the whole CV again with these points fixed and everything else kept.")
        # Append, never rebuild: a thinking block is only valid after exactly the messages that came
        # before it when it was made (the API rejects it with a 400 otherwise).
        messages = messages + [{"role": "assistant", "content": response.content}, {"role": "user", "content": note}]
    if best is None:
        raise BadAnswer(error, dict(usage))
    return {**best, "attempts": attempt, "history": history, "usage": dict(usage)}


# ---------------------------------------------------------------- progress and output

def load_progress(cards):
    """Finished CVs from earlier runs: cv_id -> record. Old prompt or changed card -> not done."""
    hashes = {c["cv_id"]: input_hash(c) for c in cards}
    done, outdated = {}, set()
    if not PROGRESS_FILE.exists():
        return done, 0
    for line in PROGRESS_FILE.open(encoding="utf-8"):
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue  # a line cut off when the script was killed
        cv_id = record.get("cv_id")
        if cv_id not in hashes:
            continue
        if record.get("input_hash") == hashes[cv_id]:
            done[cv_id] = record  # a later line for the same CV wins
            outdated.discard(cv_id)
        elif cv_id not in done:
            outdated.add(cv_id)
    return done, len(outdated)


def run(client, todo, workers, skill_vocab):
    """Write all CVs in todo; every finished CV goes to the progress file at once.

    Returns (records of this run, failures [(card, error)], usage of this run, stop reason or None).
    """
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    records, failures, usage = [], [], Counter()
    stop_reason, in_a_row = None, 0
    width = len(str(len(todo)))
    with PROGRESS_FILE.open("a", encoding="utf-8") as progress, \
            ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(write_one, client, card, skill_vocab): card for card in todo}
        try:
            for n, future in enumerate(as_completed(futures), 1):
                card = futures[future]
                head = (f"[{n:>{width}}/{len(todo)}] {card['cv_id']} {card['group']:<14} {card['level']:<6} "
                        f"DE {card['german_level']:<6} {card['cv_language']} {card['cv_format']:<16} "
                        f"{card['cv_length']:<5}")
                try:
                    out = future.result()
                except Fatal as e:
                    stop_reason = str(e)
                    break
                except (BadAnswer, anthropic.APIError) as e:
                    usage.update(getattr(e, "usage", {}))
                    failures.append((card, str(e)))
                    print(f"{head} FAILED: {e}", flush=True)
                    in_a_row += 1
                    if in_a_row >= STOP_AFTER_FAILURES:
                        stop_reason = f"{STOP_AFTER_FAILURES} CVs failed in a row"
                        break
                    continue
                in_a_row = 0
                usage.update(out["usage"])
                record = {"cv_id": card["cv_id"], "input_hash": input_hash(card), **out}
                progress.write(json.dumps(record, ensure_ascii=False) + "\n")
                progress.flush()
                records.append(record)
                words = len(re.findall(r"\w+", out["cv_text"]))
                status = "ok" if not out["problems"] else f"{len(out['problems'])} problems"
                extra = f", {out['attempts']} answers" if out["attempts"] > 1 else ""
                extra += "".join(f"\n      {p}" for p in out["problems"] + out["warnings"])
                print(f"{head} {words:>4} words  {status}{extra}", flush=True)
        except KeyboardInterrupt:
            stop_reason = "stopped with Ctrl+C"
        if stop_reason:
            pool.shutdown(wait=True, cancel_futures=True)  # requests already running are lost
    return records, failures, usage, stop_reason


def output_rows(cards, done, skill_vocab):
    """All finished CVs in card order, checked again with the checks of this script."""
    rows = []
    for card in cards:
        record = done.get(card["cv_id"])
        if not record:
            continue
        # the progress file keeps the model's answer; the output gets the text after the clean-up
        cv_text, gap_labels, typos = finish(record["cv_text"], card, skill_vocab)
        problems, warnings = check_cv(cv_text, card, skill_vocab)
        rows.append({
            **{k: card[k] for k in ("cv_id", "group", "field", "stack", "level", "career_changer",
                                    "experience_years", "target_role", "german_level", "english_level",
                                    "cv_language", "cv_length", "cv_format", "skills", "methods")},
            "messy": card.get("messy", False),
            "messy_features": card.get("messy_features", []),
            "words": len(re.findall(r"\w+", cv_text)),
            "gap_labels_removed": gap_labels,
            "typos": typos,
            "problems": problems,
            "warnings": warnings,
            "cv_text": cv_text,
        })
    return rows


def write_outputs(rows):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with OUT_FILE.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- similarity

def shingles(text):
    """All runs of 5 words (lower case, no digits, no [NAME])."""
    words = re.findall(r"[^\W\d_]+", text.replace("[NAME]", " ").lower())
    return {" ".join(words[i:i + 5]) for i in range(len(words) - 4)}


def similar_pairs(rows):
    """[(similarity, cv_id, cv_id)] for all pairs of CVs in the same language, highest first."""
    sets = {r["cv_id"]: shingles(r["cv_text"]) for r in rows}
    lang = {r["cv_id"]: r["cv_language"] for r in rows}
    pairs = []
    for a, b in combinations(sets, 2):
        if lang[a] == lang[b] and sets[a] and sets[b]:
            pairs.append((len(sets[a] & sets[b]) / len(sets[a] | sets[b]), a, b))
    return sorted(pairs, reverse=True)


def plan_strings(value):
    """All texts in a plan (titles, tasks, names, ...), longest first."""
    if isinstance(value, dict):
        return sorted({t for v in value.values() for t in plan_strings(v)}, key=len, reverse=True)
    if isinstance(value, list):
        return [t for v in value for t in plan_strings(v)]
    return [clean(value).lower()] if isinstance(value, str) and len(value) > 2 else []


def repeated_sentences(rows, cards_by_id):
    """Sentences in more than one CV that have 6+ words of the model's own (not from the card)."""
    seen = Counter()
    for r in rows:
        strings = plan_strings(make_plan(cards_by_id[r["cv_id"]]))
        sentences = set()
        for s in re.split(r"(?<=[.!?])\s+|\n", clean(r["cv_text"])):
            s = re.sub(r"^[\s#>|-]+", "", s).strip()
            own = s.lower()
            for t in strings:
                own = own.replace(t, " ")
            if len(re.findall(r"[^\W\d_]+", own)) >= 6:
                sentences.add(s)
        seen.update(sentences)
    return [(s, n) for s, n in seen.most_common(10) if n > 1]


# ---------------------------------------------------------------- report

def table(title, counter, order, total):
    lines = [f"| {title} | CVs | % |", "|---|---|---|"]
    lines += [f"| {k} | {counter[k]} | {100 * counter[k] / total:.1f}% |" for k in order if counter[k]]
    return lines


def make_report(cards, rows, done, run_usage, run_count, failures, stop_reason):
    cards_by_id = {c["cv_id"]: c for c in cards}
    n = len(rows)
    out = ["# CV texts: report", "", f"Made by `scripts/make_cvs.py` with `{MODEL}` (effort {EFFORT}).", "",
           f"CVs written: **{n} of {len(cards)}**" + (f" (still to do: {len(cards) - n})" if n < len(cards) else ""),
           ""]
    if not rows:
        return "\n".join(out)

    out += ["## Counts", ""]
    groups = ["Frontend", "Backend", "Mobile", "Fullstack", "Data / AI", "DevOps", "Career changer"]
    levels = ["junior", "mid", "senior"]
    by_group = Counter((r["group"], r["level"]) for r in rows)
    out += ["| Field | junior | mid | senior | total |", "|---|---|---|---|---|"]
    for g in groups:
        if any(by_group[(g, lv)] for lv in levels):
            out.append(f"| {g} | " + " | ".join(str(by_group[(g, lv)]) for lv in levels)
                       + f" | {sum(by_group[(g, lv)] for lv in levels)} |")
    out.append("| **total** | " + " | ".join(str(sum(1 for r in rows if r["level"] == lv)) for lv in levels)
               + f" | {n} |")
    out += [""]
    out += table("German level", Counter(r["german_level"] for r in rows), ["B1", "B2", "C1", "C2", "native"], n)
    out += [""]
    out += table("CV language", Counter(r["cv_language"] for r in rows), ["de", "en"], n)
    out += [""]
    out += table("CV format", Counter(r["cv_format"] for r in rows),
                 ["classic_table", "modern_profile", "compact_one_page", "skills_first", "europass", "project_list"], n)
    out += [""]
    batches = Counter("cv_0001–cv_0600" if int(r["cv_id"][3:]) <= 600 else "cv_0601–cv_1200" for r in rows)
    out.append("- by batch: " + ", ".join(f"{k}: {v} CVs" for k, v in sorted(batches.items())))
    for length in ("short", "long"):
        words = [r["words"] for r in rows if r["cv_length"] == length]
        if words:
            out.append(f"- {length}: {len(words)} CVs, {min(words)}–{max(words)} words, median {statistics.median(words):.0f}")
    out += [""]

    out += ["## Checks", "",
            "Every CV is checked against its card: all skills, methods, jobs (title and company), "
            "education entries, periods of jobs, studies and gaps, projects, certificates, the German "
            "level and the other languages, the sections; no name, no personal data, no gendered words; "
            "no added skills, real companies or numbers.", ""]
    with_problems = [r for r in rows if r["problems"]]
    out.append(f"- pass all checks: **{n - len(with_problems)} of {n}**")
    kinds = Counter(p.split(":")[0] for r in with_problems for p in r["problems"])
    for kind, k in kinds.most_common():
        out.append(f"  - {kind}: {k}")
    with_warnings = [r for r in rows if r["warnings"]]
    out.append(f"- length outside the range (warning only): {len(with_warnings)}")
    labelled = [r for r in rows if r["gap_labels_removed"]]
    left = [r["cv_id"] for r in rows if GAP_LABEL_LEFT.search(r["cv_text"])]
    out.append(f"- gap labels (Lücke, Gap, Pause) removed in code: {sum(r['gap_labels_removed'] for r in labelled)} "
               f"lines in {len(labelled)} CVs; such words left anywhere in the texts: {len(left)}"
               + (f" ({', '.join(left)})" if left else ""))
    attempts = Counter(done[r["cv_id"]]["attempts"] for r in rows)
    out.append("- answers needed: " + ", ".join(f"{a}: {attempts[a]} CVs" for a in sorted(attempts)))
    fixed = Counter(p.split(":")[0] for r in rows for answer in done[r["cv_id"]].get("history", [])[:-1]
                    for p in answer)
    if fixed:
        out.append("- problems in earlier answers that the model then fixed: "
                   + ", ".join(f"{k} {v}" for k, v in fixed.most_common()))
    if with_problems:
        out += ["", "CVs with problems (write them again with `--redo-problems`):", ""]
        for r in with_problems:
            out.append(f"- {r['cv_id']}: " + "; ".join(r["problems"]))
    out += [""]

    pairs = similar_pairs(rows)
    too_close = [p for p in pairs if p[0] >= SIMILAR]
    messy = [r for r in rows if r["messy"]]
    if messy:
        features = Counter(f for r in messy for f in r["messy_features"])
        ok = Counter(f for r in messy if not r["problems"] for f in r["messy_features"])
        out += ["## Messy CVs", "",
                f"CVs written: **{len(messy)}** of {sum(c.get('messy', False) for c in cards)} messy cards; "
                f"pass all checks: **{sum(not r['problems'] for r in messy)} of {len(messy)}**", "",
                "| Feature | CVs | pass all checks |", "|---|---|---|"]
        out += [f"| {f} | {features[f]} | {ok[f]} |" for f in
                ["typos", "year_only_dates", "mixed_date_formats", "unusual_section_order", "no_section_titles",
                 "long_skill_list", "mixed_languages", "short_tasks", "no_old_job_tasks"] if features[f]]
        k = Counter(len(r["messy_features"]) for r in messy)
        typos = [len(r["typos"]) for r in messy if "typos" in r["messy_features"]]
        out += ["", "- features per CV: " + ", ".join(f"{x}: {k[x]} CVs" for x in sorted(k))]
        if typos:
            out.append(f"- typos added in code: {sum(typos)} in {len(typos)} CVs ({min(typos)}–{max(typos)} per CV)")
        fixed = Counter(messy_feature_of(p) for r in messy
                        for answer in done[r["cv_id"]].get("history", [])[:-1] for p in answer if p.startswith("messy:"))
        if fixed:
            out.append("- messy problems in earlier answers that the model then fixed (or the check was wrong): "
                       + ", ".join(f"{k} {v}" for k, v in fixed.most_common()))
        words = [r["words"] for r in messy]
        out.append(f"- words: {min(words)}–{max(words)}, median {statistics.median(words):.0f} "
                   f"(other CVs: median {statistics.median(r['words'] for r in rows if not r['messy']):.0f})"
                   if len(messy) < n else f"- words: {min(words)}–{max(words)}")
        out += [""]

    out += ["## Similarity", "",
            f"Share of 5-word sequences two CVs (same language) have in common. "
            f"From {SIMILAR:.0%} on, two CVs count as almost the same.", ""]
    if pairs:
        out.append(f"- pairs compared: {len(pairs)}, highest: {pairs[0][0]:.0%}, "
                   f"median: {statistics.median(p[0] for p in pairs):.0%}")
        out.append(f"- almost the same: **{len(too_close)}**")
        out += ["", "Most similar pairs:", ""]
        for sim, a, b in pairs[:5]:
            out.append(f"- {sim:.0%}  {a} ({cards_by_id[a]['stack']}, {cards_by_id[a]['level']}) – "
                       f"{b} ({cards_by_id[b]['stack']}, {cards_by_id[b]['level']})")
    repeated = repeated_sentences(rows, cards_by_id)
    if repeated:
        out += ["", "Sentences not from the cards that are in more than one CV:", ""]
        out += [f"- {k}×  {s[:110]}" for s, k in repeated]
    out += [""]

    out += ["## Cost", ""]
    if run_count:
        out.append(f"- this run: {run_count} CVs, ${cost(run_usage):.4f} (tokens: input {run_usage['input']:,}, "
                   f"cache write {run_usage['cache_write']:,}, cache read {run_usage['cache_read']:,}, "
                   f"output incl. thinking {run_usage['output']:,})")
    per_cv = sum(cost(done[r["cv_id"]]["usage"]) for r in rows) / n
    total = sum(cost(done[r["cv_id"]]["usage"]) for r in rows)
    out.append(f"- all CVs so far: ${total:.4f}, average ${per_cv:.5f} per CV")
    out.append(f"- estimate for all {len(cards)} CVs: **${per_cv * len(cards):.2f}** "
               f"(still to do: ${per_cv * (len(cards) - n):.2f})")
    if failures:
        out += ["", f"Failed in this run: {len(failures)} CVs (not saved; run the script again to retry them)"]
        out += [f"- {c['cv_id']}: {e}" for c, e in failures]
    if stop_reason:
        out += ["", f"STOPPED: {stop_reason}. Run the script again to continue."]
    return "\n".join(out) + "\n"


def pick_examples(rows):
    """A junior, a senior and a career changer (not messy), and two messy CVs with different features;
    without problems if possible."""
    picks = []
    for want in (lambda r: r["level"] == "junior" and not r["career_changer"] and not r["messy"],
                 lambda r: r["level"] == "senior" and not r["career_changer"] and not r["messy"],
                 lambda r: r["career_changer"] and not r["messy"],
                 lambda r: r["messy"] and len(r["messy_features"]) == 3,
                 lambda r: r["messy"] and len(r["messy_features"]) >= 2
                 and not set(r["messy_features"]) & {f for p in picks for f in p["messy_features"]}):
        found = sorted((r for r in rows if want(r)), key=lambda r: (bool(r["problems"]), r["cv_id"]))
        if found:
            picks.append(found[0])
    return picks


def show(row):
    head = (f"{row['cv_id']} · {row['group']} · {row['level']} · {row['experience_years']} years · "
            f"German {row['german_level']} · {row['cv_language']} · {row['cv_format']} · {row['cv_length']} · "
            f"{row['words']} words")
    if row["messy"]:
        head += f"\nMessy: {', '.join(row['messy_features'])}"
        if row["typos"]:
            head += "\nTypos: " + ", ".join(f"{t['word']} -> {t['typo']}" for t in row["typos"])
    checks = "all checks passed" if not row["problems"] else "; ".join(row["problems"])
    return f"{head}\nChecks: {checks}\n\n{row['cv_text']}\n"


def write_examples(rows):
    picks = pick_examples(rows)
    if not picks:
        return []
    parts = ["# Example CVs", "", "Made by `scripts/make_cvs.py`. A junior, a senior and a career changer, "
             "then two messy CVs.", ""]
    for row in picks:
        parts += ["---", "", "```text", show(row).rstrip(), "```", ""]
    EXAMPLES_FILE.write_text("\n".join(parts), encoding="utf-8")
    return picks


# ---------------------------------------------------------------- main

def load_cards():
    return [json.loads(line) for line in CARDS_FILE.open(encoding="utf-8") if line.strip()]


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--limit", type=int, help="only write this many CVs (test run)")
    parser.add_argument("--workers", type=int, default=WORKERS, help=f"parallel requests (default {WORKERS})")
    parser.add_argument("--only", nargs="+", metavar="CV_ID", help="only these cards (those not written yet)")
    parser.add_argument("--redo", nargs="+", metavar="CV_ID", help="write these CVs again")
    parser.add_argument("--redo-problems", action="store_true", help="write again every CV that fails a check")
    parser.add_argument("--show", nargs="+", metavar="CV_ID", help="print saved CVs and stop")
    parser.add_argument("--plan", nargs="+", metavar="CV_ID", help="print the plan the model gets and stop")
    parser.add_argument("--report", action="store_true", help="no API calls: check saved CVs, write the report")
    args = parser.parse_args()

    cards = load_cards()
    cards_by_id = {c["cv_id"]: c for c in cards}
    skill_vocab = sorted({s for c in cards for s in c["skills"]})
    for cv_id in (args.plan or []) + (args.show or []) + (args.redo or []) + (args.only or []):
        if cv_id not in cards_by_id:
            sys.exit(f"Unknown card: {cv_id}")
    if args.plan:
        for cv_id in args.plan:
            print(f"<cv_plan>\n{plan_text(cards_by_id[cv_id])}\n</cv_plan>\n")
        return

    done, outdated = load_progress(cards)
    if args.show:
        rows = {r["cv_id"]: r for r in output_rows(cards, done, skill_vocab)}
        for cv_id in args.show:
            print(show(rows[cv_id]) if cv_id in rows else f"{cv_id}: not written yet\n")
        return

    if args.redo or args.redo_problems:
        redo = set(args.redo or [])
        if args.redo_problems:
            redo |= {r["cv_id"] for r in output_rows(cards, done, skill_vocab) if r["problems"]}
        todo = [c for c in cards if c["cv_id"] in redo]
    elif args.report:
        todo = []
    else:
        todo = [c for c in cards if c["cv_id"] not in done and (not args.only or c["cv_id"] in args.only)]
    if args.limit is not None:
        todo = todo[:args.limit]
    print(f"{len(cards)} cards, {len(done)} CVs already written"
          + (f", {outdated} written with an older prompt or changed card (will be written again)" if outdated else "")
          + f". This run: {len(todo)} CVs with {MODEL}, effort {EFFORT}, {args.workers} at a time.\n")

    run_records, failures, run_usage, stop_reason = [], [], Counter(), None
    if todo:
        load_env(ENV_FILE)
        if not os.environ.get("ANTHROPIC_API_KEY"):
            sys.exit(f"No ANTHROPIC_API_KEY. Put this line into {ENV_FILE}:\nANTHROPIC_API_KEY=sk-ant-...")
        client = anthropic.Anthropic(max_retries=5, timeout=180)  # reads ANTHROPIC_API_KEY
        run_records, failures, run_usage, stop_reason = run(client, todo, args.workers, skill_vocab)
        done.update({r["cv_id"]: r for r in run_records})

    rows = output_rows(cards, done, skill_vocab)
    write_outputs(rows)
    report = make_report(cards, rows, done, run_usage, len(run_records), failures, stop_reason)
    REPORT_FILE.write_text(report, encoding="utf-8")
    picks = write_examples(rows)
    print("\n" + report)
    print(f"Written: {OUT_FILE.relative_to(ROOT)}, {REPORT_FILE.relative_to(ROOT)}"
          + (f", {EXAMPLES_FILE.relative_to(ROOT)} ({', '.join(r['cv_id'] for r in picks)})" if picks else ""))
    if stop_reason:
        sys.exit(1)


if __name__ == "__main__":
    main()
