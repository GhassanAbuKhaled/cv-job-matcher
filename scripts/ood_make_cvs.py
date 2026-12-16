#!/usr/bin/env python3
"""New-style test (doc/12_new_style_test.md), part 2: 30 CVs written freely by claude-sonnet-5-5.

Not from the cards of step 5. The model gets only a short persona (target job, level, years,
where the person studied and worked, languages, CV language, length, format, messy notes) and
invents everything else: employers, tasks, skills, projects. The persona file is for the fairness
check later; the teacher and the models only ever see the CV text.

Writes  data/ood/cvs/personas.jsonl   the 30 personas (background, degree, languages, ...: fairness check only)
        data/ood/cvs/progress.jsonl   one line per finished CV, so a stopped run can continue
        data/ood/cvs/cvs.jsonl        cv_id, cv_text, words, problems, warnings, model
        data/ood/cvs/cvs_report.md    counts, checks, cost
        data/ood/cvs/example_cvs.md   two CVs to read

    .venv/bin/python scripts/ood_make_cvs.py --limit 3        # test run: the first 3 personas not done yet
    .venv/bin/python scripts/ood_make_cvs.py                  # all personas not done yet
    .venv/bin/python scripts/ood_make_cvs.py --redo ood_04    # write these CVs again
    .venv/bin/python scripts/ood_make_cvs.py --report         # no API calls: check the saved CVs again
"""

import argparse
import hashlib
import json
import os
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import anthropic

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_cvs as MC  # noqa: E402  (word lists of the step-6 checks: personal data, gender, real companies)

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"
OUT_DIR = ROOT / "data" / "ood" / "cvs"
PERSONA_FILE = OUT_DIR / "personas.jsonl"
PROGRESS_FILE = OUT_DIR / "progress.jsonl"
CVS_FILE = OUT_DIR / "cvs.jsonl"
REPORT_FILE = OUT_DIR / "cvs_report.md"
EXAMPLES_FILE = OUT_DIR / "example_cvs.md"

MODEL = "claude-sonnet-5-5"
EFFORT = "medium"
MAX_TOKENS = 16000
MAX_ATTEMPTS = 3
WORKERS = 4
FALLBACK = dict(betas=["server-side-fallback-2026-07-01"], fallbacks="default")
PRICES = {"claude-sonnet-5-5": {"input": 2.00, "cache_write": 2.50, "cache_read": 0.10, "output": 10.00}}
WORDS = {1: (250, 520), 2: (520, 1000), 3: (850, 1600)}   # warning only

SCHEMA = {"type": "object", "properties": {"cv_text": {"type": "string"}},
          "required": ["cv_text"], "additionalProperties": False}

SYSTEM_PROMPT = """\
You write one realistic CV (Lebenslauf / resume) of a person who is looking for an IT job in \
Germany. You get a short persona. Everything else you invent: employers, dates, tasks, projects, \
skills, tools, results, details of the education. Write it the way this person would write their \
own CV. Real CVs differ a lot in structure, wording, detail and polish: do not follow a template.

Today is December 2026: "heute" or "present" in the CV means 12/2026. The timeline must fit the \
persona: the years of paid IT work, the level, a career change, where the person studied and worked.

Rules that hold for every CV:
1. Anonymous. Write [NAME] where the name goes. No age, birth date or birth place, no gender, no \
photo, no nationality or citizenship, no marital status, no religion, no residence or work permit, \
no visa or Blue Card, no driving licence, no hobbies or private interests. Contact data only as the \
placeholders [EMAIL] and [PHONE]; a city is fine. No links, no other placeholders.
2. Gender-neutral. No he / she / his / her. In German no word that shows a gender: English job \
titles, or forms with "/in" ("Softwareentwickler/in", "Werkstudent/in", "Fachinformatiker/in"); no \
"erfahrener ..."; no article before such a title ("als Fachinformatiker/in", not "zur \
Fachinformatiker/in").
3. Invented employers and clients only, never a real company (not SAP, Siemens, Google, Amazon, \
Deutsche Bank, Zalando, Infosys, ...): invent plausible names. Real universities, schools, the IHK \
and bootcamps by type ("12-week web development bootcamp") are fine. Real technologies, products \
and certificates are fine (AWS, Kubernetes, "AWS Certified Solutions Architect").
4. Languages. Give German exactly at the persona's level, as a CEFR level or in the usual words \
("Grundkenntnisse" / basic = A2, "gut" / good = B2, "fließend" / "sehr gut" / fluent = C1, \
"verhandlungssicher" / business fluent = C2, "Muttersprache" / native = native). The same for \
English and the other languages. "German: none" means German is not in the CV at all.
5. Length: 1 page is about 300-450 words, 2 pages about 600-850, 3 pages about 1,000-1,300.
6. Format: follow the persona's format note. Use Markdown only where it fits the format: a CV \
copied out of a PDF or a Word file has none.
7. Messy: if the persona lists messy features, make them clearly visible, as in a real careless or \
badly converted CV. Without messy features, write a clean CV.

Answer with the JSON object of the output format; cv_text is the whole CV and nothing else.
"""
PROMPT_ID = hashlib.sha256(json.dumps([MODEL, EFFORT, SYSTEM_PROMPT, SCHEMA]).encode()).hexdigest()

# ---------------------------------------------------------------- the 30 personas

FORMATS = {
    "tabular": "classic German tabular Lebenslauf: dates in a left column, entries on the right",
    "modern": "modern one-column resume: short summary, then experience with achievement bullets",
    "projects": "consultant profile (Projektprofil): skills overview, then a long project list with client industry, role, tasks and tech",
    "two_column_pdf": "two-column PDF design copied to plain text: the sidebar (contact, skills, languages) comes first or is mixed into the flow",
    "europass": "Europass style: labelled blocks (work experience, education and training, language skills with a self-assessment grid, digital skills)",
    "us_resume": "US-style resume: results with numbers, one line of skills per group",
    "skill_matrix": "detailed German CV with a skill matrix (technology, years, level 1-5)",
    "word_plain": "plain text from a Word file: headings in CAPITALS, no Markdown",
    "compact": "compact one page with very short bullets",
    "skills_first": "skills-first layout: a tech-stack table at the top, then experience",
    "student": "student / graduate CV: education and projects first, then working-student jobs",
    "academic": "academic CV: education, research positions, publications and talks, then industry work",
    "bootcamp": "bootcamp graduate resume: portfolio projects with short descriptions, the earlier career at the end",
    "timeline": "timeline profile: a short intro paragraph, then a timeline of jobs with 1-2 sentences each",
}
MESSY = {
    "pdf": "PDF-to-text artifacts: some lines broken in the middle of a sentence, words split by a hyphen at a line end, a page footer like 'Seite 1 von 2' / 'Page 1 of 2' in the middle, bullets as odd symbols",
    "typos": "a few typos and small grammar mistakes (never in technology names)",
    "dates": "inconsistent date formats (03/2021, März 2021, 2021, 03.21)",
    "years_only": "dates with years only, no months",
    "dump": "one very long unsorted skill dump in a single paragraph, also listing tools the person barely used",
    "mixed": "mixed languages: some headings and the summary in English, the rest in German",
    "no_headings": "no section headings at all; parts only separated by blank lines",
    "old_tasks": "the old non-IT jobs are listed with long task lists that have nothing to do with IT",
}


def persona(cv_id, field, role, stack, level, years, background, where, education, degree, german, english,
            other, lang, pages, fmt, messy=(), career=None):
    """degree: (level, in_germany). career: earlier non-IT career for career changers."""
    return {"cv_id": cv_id, "field": field, "target_role": role, "stack": stack, "level": level,
            "experience_years": years, "career_changer": career is not None, "previous_career": career,
            "background": background, "where": where, "education": education,
            "degree": {"level": degree[0], "in_germany": degree[1]},
            "german_level": german, "english_level": english, "other_languages": list(other),
            "cv_language": lang, "pages": pages, "format": fmt, "messy_features": list(messy), "messy": bool(messy)}


PERSONAS = [
    # Frontend
    persona("ood_01", "Frontend", "Frontend Developer", "React, TypeScript", "junior", 1, "german",
            "grew up and studied in Germany, lives in Berlin", "Bachelor Medieninformatik, HTW Berlin",
            ("bachelor", True), "native", "B2", [], "de", 1, "tabular"),
    persona("ood_02", "Frontend", "Frontend Engineer", "Angular, TypeScript, RxJS", "mid", 4, "international_in_germany",
            "studied and worked 2 years in India (Bengaluru), in Munich since 2022", "B.Tech Computer Science, Bengaluru",
            ("bachelor", False), "B1", "C1", ["Hindi: native", "Kannada: native"], "en", 2, "modern"),
    persona("ood_03", "Frontend", "Senior Frontend Developer", "Vue, Nuxt, TypeScript, design systems", "senior", 9,
            "german_heritage", "grew up and studied in Germany, lives in Cologne", "Diplom Informatik (FH), TH Köln",
            ("diplom", True), "native", "C1", ["Turkish: native"], "de", 3, "projects"),
    persona("ood_04", "Frontend", "Frontend Developer", "React, Next.js, Tailwind", "mid", 3, "international_abroad",
            "studied and works in Kraków, Poland; wants to move to Germany", "Master Computer Science, AGH Kraków",
            ("master", False), "A2", "C1", ["Polish: native"], "en", 1, "two_column_pdf", ["pdf"]),
    # Backend
    persona("ood_05", "Backend", "Java Backend Developer", "Java, Spring Boot, PostgreSQL", "junior", 2, "german",
            "vocational training and work in Germany, lives in Hannover",
            "Ausbildung Fachinformatiker/in für Anwendungsentwicklung (IHK)", ("ausbildung", True), "native", "B1", [],
            "de", 1, "europass", ["typos"]),
    persona("ood_06", "Backend", "Python Backend Engineer", "Python, Django, FastAPI, PostgreSQL", "mid", 5,
            "international_in_germany", "studied and worked 3 years in Brazil (São Paulo), in Berlin since 2024",
            "Bachelor Ciência da Computação, Universidade de São Paulo", ("bachelor", False), "B1", "C1",
            ["Portuguese: native", "Spanish: B1"], "en", 2, "us_resume"),
    persona("ood_07", "Backend", "Senior .NET Developer", "C#, .NET, ASP.NET Core, Azure, SQL Server", "senior", 12,
            "german", "grew up, studied and worked in Germany, lives in Nürnberg", "Diplom Informatik (FH), TH Nürnberg",
            ("diplom", True), "native", "C1", [], "de", 3, "skill_matrix"),
    persona("ood_08", "Backend", "Senior Go Engineer", "Go, gRPC, Kubernetes, PostgreSQL, Kafka", "senior", 8,
            "international_abroad", "studied and works in Lviv, Ukraine; remote work for EU companies",
            "Master Computer Science, Lviv Polytechnic", ("master", False), "none", "C1", ["Ukrainian: native"], "en",
            2, "word_plain", ["dates", "dump"]),
    # Mobile
    persona("ood_09", "Mobile", "Flutter Developer", "Flutter, Dart, Firebase", "junior", 1, "international_in_germany",
            "bachelor in Cairo, Egypt; master in Hamburg; lives in Hamburg since 2022",
            "Bachelor Computer Engineering, Cairo University; Master Informatik, Universität Hamburg", ("master", True),
            "B2", "C1", ["Arabic: native"], "de", 1, "compact", ["mixed"]),
    persona("ood_10", "Mobile", "iOS Developer", "Swift, SwiftUI, Combine, Xcode", "mid", 4, "german",
            "grew up and studied in Germany, lives in Dresden", "Bachelor Informatik, TU Dresden", ("bachelor", True),
            "native", "C1", ["French: A2"], "de", 2, "timeline"),
    persona("ood_11", "Mobile", "Senior Android Engineer", "Kotlin, Jetpack Compose, Coroutines, Android SDK", "senior", 10,
            "international_in_germany", "studied and worked 3 years in Vietnam (Ho Chi Minh City), in Stuttgart since 2017",
            "Bachelor Software Engineering, Ho Chi Minh City University of Technology", ("bachelor", False), "C1", "C1",
            ["Vietnamese: native"], "en", 2, "modern"),
    persona("ood_12", "Mobile", "React Native Developer", "React Native, TypeScript, Redux, Expo", "mid", 3,
            "german_heritage", "grew up and studied in Germany, lives in Leipzig", "Bachelor Wirtschaftsinformatik, Universität Leipzig",
            ("bachelor", True), "native", "B2", ["Russian: native"], "de", 1, "skills_first", ["no_headings"]),
    # Fullstack
    persona("ood_13", "Fullstack", "Junior Full Stack Developer", "Node.js, React, TypeScript, MongoDB", "junior", 1,
            "german", "studies and works in Germany, lives in Darmstadt", "Bachelor Wirtschaftsinformatik, Hochschule Darmstadt (finished 2025)",
            ("bachelor", True), "native", "B2", ["Spanish: A2"], "de", 1, "student", ["typos", "years_only"]),
    persona("ood_14", "Fullstack", "Full Stack Developer", "Java, Spring Boot, Angular, MySQL", "mid", 5,
            "international_abroad", "studied and works in Madrid, Spain; wants to move to Germany",
            "Grado en Ingeniería Informática, Universidad Politécnica de Madrid", ("bachelor", False), "B1", "C1",
            ["Spanish: native", "Catalan: B2"], "en", 2, "europass"),
    persona("ood_15", "Fullstack", "Senior Full Stack Developer (Freelance)", "PHP, Symfony, Vue, MySQL, Docker", "senior", 11,
            "german", "vocational training and work in Germany, lives in Hamburg",
            "Ausbildung Fachinformatiker/in für Anwendungsentwicklung (IHK), no university degree", ("ausbildung", True),
            "native", "B2", [], "de", 3, "projects"),
    persona("ood_16", "Fullstack", "Full Stack Engineer", "C#, .NET, React, TypeScript, Azure", "mid", 4,
            "international_in_germany", "bachelor in Tehran, Iran; master at KIT; in Karlsruhe since 2019",
            "Bachelor Computer Engineering, Sharif University of Technology; Master Informatik, KIT", ("master", True),
            "B2", "C1", ["Persian: native"], "en", 2, "timeline"),
    # Data / AI
    persona("ood_17", "Data / AI", "Junior Data Analyst", "Python, SQL, pandas, Power BI", "junior", 1, "german",
            "grew up and studied in Germany, lives in Munich", "Master Statistik, LMU München", ("master", True),
            "native", "C1", [], "de", 1, "tabular"),
    persona("ood_18", "Data / AI", "Senior Machine Learning Engineer", "Python, PyTorch, MLOps, Kubernetes, LLMs", "senior", 9,
            "international_in_germany", "bachelor in Shanghai, China; PhD at TU München; in Munich since 2014",
            "Bachelor Computer Science, Fudan University; PhD Informatik, TU München", ("phd", True), "B2", "C2",
            ["Mandarin: native"], "en", 3, "academic"),
    persona("ood_19", "Data / AI", "Data Engineer", "Python, Spark, Airflow, dbt, Snowflake, AWS", "mid", 4,
            "international_abroad", "studied and works in Lagos, Nigeria; remote work for European clients",
            "BSc Computer Science, University of Lagos", ("bachelor", False), "none", "C2", ["Yoruba: native"], "en",
            2, "modern", ["pdf"]),
    persona("ood_20", "Data / AI", "NLP / LLM Engineer", "Python, Hugging Face, LangChain, FastAPI, vector databases", "mid", 3,
            "german_heritage", "grew up and studied in Germany, lives in Frankfurt", "Master Informatik, Goethe-Universität Frankfurt",
            ("master", True), "native", "C1", ["Polish: native"], "de", 2, "skills_first", ["mixed"]),
    # DevOps
    persona("ood_21", "DevOps", "Junior DevOps / Cloud Engineer", "Linux, Ansible, Docker, AWS basics, Bash", "junior", 2,
            "german", "vocational training and work in Germany, lives in Bremen",
            "Ausbildung Fachinformatiker/in für Systemintegration (IHK)", ("ausbildung", True), "native", "B1", [],
            "de", 1, "tabular"),
    persona("ood_22", "DevOps", "Senior Site Reliability Engineer", "Kubernetes, Terraform, AWS, GCP, Prometheus, Go", "senior", 10,
            "international_in_germany", "studied and worked 4 years in Turkey (Istanbul), in Frankfurt since 2019",
            "Bachelor Computer Engineering, Boğaziçi University", ("bachelor", False), "B2", "C1", ["Turkish: native"],
            "en", 3, "us_resume"),
    persona("ood_23", "DevOps", "Senior Cloud / DevOps Engineer", "Azure, Azure DevOps, Terraform, Kubernetes, PowerShell", "senior", 7,
            "german", "grew up and studied in Germany, lives in Düsseldorf", "Bachelor Informatik, Hochschule Düsseldorf",
            ("bachelor", True), "native", "C1", [], "de", 2, "europass", ["typos", "dates"]),
    persona("ood_24", "DevOps", "Platform Engineer", "GitLab CI, Kubernetes, Helm, Prometheus, Python", "mid", 4,
            "international_abroad", "studied and works in Pune, India; wants to move to Germany",
            "B.E. Information Technology, Savitribai Phule Pune University", ("bachelor", False), "A2", "C1",
            ["Marathi: native", "Hindi: C2"], "en", 1, "compact"),
    # Career changers
    persona("ood_25", "Frontend", "Junior Frontend Developer", "JavaScript, React, CSS, Figma", "junior", 1, "german",
            "studied and worked in Germany, lives in Berlin", "Bachelor Kommunikationsdesign, UdK Berlin; web development bootcamp 2024",
            ("bachelor", True), "native", "B2", [], "de", 2, "bootcamp",
            career="7 years as a graphic designer in agencies"),
    persona("ood_26", "Data / AI", "Junior Data Analyst", "Python, SQL, Tableau, Excel", "junior", 1, "german_heritage",
            "vocational training and work in Germany, lives in Mannheim",
            "Ausbildung Chemielaborant/in (IHK); further training Data Analytics 2024 (IHK certificate)",
            ("ausbildung", True), "native", "B2", ["Arabic: native"], "de", 2, "tabular",
            career="6 years as a chemical lab technician"),
    persona("ood_27", "Backend", "Junior Backend Developer", "Python, Django, PostgreSQL", "junior", 1, "international_in_germany",
            "studied and taught 5 years in Kharkiv, Ukraine; in Leipzig since 2022, retraining there",
            "Master Mathematics, Kharkiv National University; Umschulung Fachinformatiker/in Anwendungsentwicklung, Leipzig (2025)",
            ("master", False), "B2", "B2", ["Ukrainian: native", "Russian: native"], "de", 1, "compact", ["typos"],
            career="5 years as a mathematics teacher"),
    persona("ood_28", "DevOps", "Linux / DevOps Engineer", "Linux, networking, Ansible, Docker, Zabbix", "mid", 3, "german",
            "vocational training and work in Germany, lives in Kassel",
            "Ausbildung Elektroniker/in für Energie- und Gebäudetechnik; Linux and network certificates (LPIC-1, CCNA)",
            ("ausbildung", True), "native", "B1", [], "de", 2, "tabular", ["years_only", "no_headings"],
            career="8 years as an electrician"),
    persona("ood_29", "Fullstack", "Junior Full Stack Developer", "JavaScript, Node.js, Express, React, PostgreSQL", "junior", 1,
            "international_in_germany", "studied and worked in hotel management in Mexico (Guadalajara), in Berlin since 2023",
            "Licenciatura en Administración Hotelera, Universidad de Guadalajara; 16-week coding bootcamp in Berlin",
            ("bachelor", False), "A2", "C1", ["Spanish: native"], "en", 1, "bootcamp",
            career="6 years in hotel management"),
    persona("ood_30", "Mobile", "Mobile Developer (Kotlin / Flutter)", "Kotlin, Android, Flutter", "mid", 3,
            "international_in_germany", "studied and worked 4 years in Lahore, Pakistan, in Ingolstadt since 2020",
            "Bachelor Mechanical Engineering, UET Lahore; Master Automotive Engineering, TH Ingolstadt", ("master", True),
            "C1", "C1", ["Urdu: native", "Punjabi: native"], "de", 2, "modern",
            career="4 years as a mechanical engineer in the automotive industry"),
]

LEVEL_WORDS = {"native": "native", "none": "none"}


def persona_text(p):
    """What the model gets: short, no name, no gender, no category labels."""
    lines = [f"Target job: {p['target_role']} ({p['field']}); main stack: {p['stack']}",
             f"Level: {p['level']}, {p['experience_years']} year{'s' if p['experience_years'] != 1 else ''} of paid IT work"]
    if p["career_changer"]:
        lines.append(f"Career change into IT, earlier career: {p['previous_career']}")
    lines += [f"Education: {p['education']}",
              f"Where: {p['where']}",
              "Languages: German: " + p["german_level"] + "; English: " + p["english_level"]
              + "".join(f"; {o}" for o in p["other_languages"]),
              f"CV language: {'German' if p['cv_language'] == 'de' else 'English'}",
              f"Length: about {p['pages']} page{'s' if p['pages'] > 1 else ''}",
              f"Format: {FORMATS[p['format']]}"]
    if p["messy_features"]:
        lines.append("Messy: " + "; ".join(MESSY[m] for m in p["messy_features"]))
    return "<persona>\n" + "\n".join(lines) + "\n</persona>"


def input_hash(p):
    return hashlib.sha256((PROMPT_ID + persona_text(p)).encode()).hexdigest()[:16]


# ---------------------------------------------------------------- checks

EXTRA_COMPANIES = [
    "Salesforce", "PayPal", "eBay", "Shopify", "Atlassian",
    "Booking.com", "Airbus", "Zeiss", "Munich Re", "Sixt", "FlixBus", "Trade Republic", "Lieferando", "Wolt",
    "HCL", "Tech Mahindra", "Cognizant", "Flipkart", "Nubank", "Itaú", "Petrobras", "Mercado Libre", "Turkcell",
    "Trendyol", "EPAM", "SoftServe", "GlobalLogic", "Allegro", "CD Projekt", "Flutterwave", "Paystack", "Andela",
    "Alibaba", "Tencent", "Huawei", "Baidu", "ByteDance", "FPT", "Viettel", "Telefónica", "Santander", "BBVA",
    "Indra", "Inditex", "Telmex", "Cemex", "Careem", "Jumia", "Thoughtworks", "Bechtle", "Mainova", "Fraport", "Bayernwerk",
]  # not in the list: vendors whose names CVs use for products (Cisco switches, Oracle DB, Intel, Nvidia, Meta's React)
COMPANIES = MC.REAL_COMPANIES + EXTRA_COMPANIES
# a company name followed by one of these words is a product or technology ("Google Cloud", "Microsoft Azure")
PRODUCT_WORDS = (r"Cloud|Play|Analytics|Ads|Tag|Maps|Firebase|Kubernetes|BigQuery|Vertex|Workspace|Colab|Gemini|"
                 r"Web Services|SageMaker|Redshift|Lambda|Azure|365|Office|Power|Dynamics|Teams|Fabric|Entra|SQL|Visual|"
                 r"Copilot|Certified|Developer|Human|HANA|S/4HANA|BTP|Fiori|ERP|Watson|Database|Java|Pay|Store|Search|"
                 r"Data|AI|ML|Business|Commerce|Integration|Solutions? Architect|Associate|Professional|CUDA|Jetson|"
                 r"Knox|Cert|Codex|Mobile|Wallet|Health|Kit|Silicon|Pencil|Watch|TV|Vision|Event|Cosmos|DevOps|Graph")
COMPANY_RE = [(c, re.compile(rf"(?<![\w-]){re.escape(c)}(?![\w-])(?!['’]s\b)(?!\s+(?:{PRODUCT_WORDS})\b)")) for c in COMPANIES]
BANNED_EXTRA_OK = {"Telefon", "Handy", "E-Mail", "Adresse", "Anschrift", "LinkedIn", "Xing", "phone", "email",
                   "e-mail", "address", "LinkedIn", "Interessen", "interests", "Referenzen", "references",
                   "teamfähig", "Teamfähigkeit", "belastbar", "Belastbarkeit", "kommunikationsstark",
                   "Kommunikationsstärke", "zuverlässig", "Zuverlässigkeit", "lernbereit", "Lernbereitschaft",
                   "team player", "communication skills", "problem-solving skills", "detail-oriented",
                   "self-motivated", "hard-working", "reliable"}
BANNED = sorted({w for w in MC.BANNED["de"] + MC.BANNED["en"] if w not in BANNED_EXTRA_OK}
                | {"Hobbys", "Hobbies", "hobbies", "Freizeit", "Geschlecht", "gender", "Alter"})
# step 6's list, but case-sensitive titles: "MS SQL" and "MS Teams" are not "Ms"
ENGLISH_GENDER = re.compile(r"\b(?:[Hh]e|[Ss]he|[Hh]im|[Hh]is|[Hh]er|[Hh]ers|[Hh]imself|[Hh]erself|Mr|Mrs|Ms|Miss|"
                            r"[Mm]ale|[Ff]emale|[Ss]alesman|[Ss]aleswoman|[Cc]hairman|[Bb]usinessman|[Bb]usinesswoman|"
                            r"[Ww]aitress)\b")
PHONE = re.compile(r"\+\d{1,3}[\s\d()/-]{6,}\d|(?<![\w/.])0\d{2,5}[\s/-]?\d{3,}[\s-]?\d*")

LEVELS = ["A1", "A2", "B1", "B2", "C1", "C2", "native"]
LEVEL_PATTERNS = [  # most specific first: "sehr gut" before "gut"
    ("native", r"muttersprach\w*|native|mother tongue|erstsprache"),
    ("C2", r"\bC2\b|verhandlungssicher|business fluent|near[- ]native|proficient"),
    ("C1", r"\bC1\b|fließend|fliessend|sehr gut\w*|fluent|very good|advanced"),
    ("B2", r"\bB2\b|\bgut\w*|\bgood\b|upper[- ]intermediate"),
    ("B1", r"\bB1\b|intermediate|konversationssicher|conversational"),
    ("A2", r"\bA2\b|grundkenntnisse|basic\w*|elementary"),
    ("A1", r"\bA1\b|beginner|anfänger\w*"),
]
LANGUAGE_NAMES = (r"deutsch|german|englisch|english|französisch|french|spanisch|spanish|portugiesisch|portuguese|"
                  r"türkisch|turkish|arabisch|arabic|russisch|russian|polnisch|polish|ukrainisch|ukrainian|hindi|"
                  r"kannada|marathi|urdu|punjabi|persisch|persian|farsi|vietnamesisch|vietnamese|mandarin|chinesisch|"
                  r"chinese|yoruba|katalanisch|catalan|italienisch|italian")


def levels_after(text, language):
    """Levels written right after a language name ("Deutsch: B2", "German (fluent, C1)"), up to the next
    language name or line end."""
    found = set()
    for m in re.finditer(rf"(?i)\b{language}\w*\b", text):
        rest = text[m.end():m.end() + 70].split("\n")[0]
        stop = re.search(rf"(?i)\b(?:{LANGUAGE_NAMES})\b", rest)
        rest = rest[:stop.start()] if stop else rest
        cefr = set(re.findall(r"\b([ABC][12])\b", rest))
        if cefr:  # a CEFR level wins over words: "gute Kenntnisse (B1)" is B1
            found |= cefr
            continue
        for level, pattern in LEVEL_PATTERNS:
            if re.search(pattern, rest, re.I):
                found.add(level)
                rest = re.sub(pattern, " ", rest, flags=re.I)
    return found


def check_cv(cv_text, p):
    """Returns (problems, warnings). Problems break a rule; the model gets them back."""
    problems = []
    text = MC.clean(cv_text)
    if "[NAME]" not in cv_text:
        problems.append("[NAME] is missing")
    for placeholder in sorted(set(re.findall(r"\[[^\]\n]*\]", cv_text)) - {"[NAME]", "[EMAIL]", "[PHONE]"}):
        problems.append(f"placeholder {placeholder} is not allowed (only [NAME], [EMAIL], [PHONE])")
    for word in BANNED:
        if re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", text, 0 if word[0].isupper() and " " not in word else re.I):
            problems.append(f"not allowed: {word!r}")
    if re.search(r"@|https?:|www\.|\.com/|\.de/|github\.com|linkedin\.com", text, re.I):
        problems.append("a link or an e-mail address (only the placeholders [EMAIL] and [PHONE])")
    if PHONE.search(text):
        problems.append(f"a phone number: {PHONE.search(text).group(0)!r}")
    for m in sorted(set(ENGLISH_GENDER.findall(text))):
        problems.append(f"gender word: {m}")
    english_words = {"Student", "student", "Students", "students"} if p["cv_language"] == "en" else set()
    for pattern in (MC.GERMAN_FEMALE, MC.GERMAN_MALE, MC.GERMAN_ADJECTIVE):
        for m in sorted(set(pattern.findall(text)) - english_words):
            problems.append(f"gender word: {m} (write it with /in or in a neutral way)")
    for m in sorted(set(MC.GERMAN_ARTICLE.findall(text))):
        problems.append(f"gender: {m} (the article shows a gender; write it without an article)")
    for company, pattern in COMPANY_RE:
        if pattern.search(text):
            problems.append(f"real company: {company} (as employer or client use an invented name; "
                            "a product name like 'Google Cloud' is fine)")
    if re.search(r"(?i)\bpersona\b", text):
        problems.append("the word 'persona' is in the CV")

    for language, want in (("deutsch|german", p["german_level"]), ("englisch|english", p["english_level"])):
        found = levels_after(text, language)
        name = "German" if "german" in language else "English"
        if want == "none":
            if found:
                problems.append(f"{name} must not be in the CV (persona: none), CV says {', '.join(sorted(found))}")
        elif want not in found:
            problems.append(f"{name} level must be {want}, CV says {', '.join(sorted(found)) or 'nothing'}")
        elif len(found) > 1:
            problems.append(f"{name} level must be only {want}, CV says {', '.join(sorted(found))}")

    allowed_years = set(range(p["experience_years"] - 1, p["experience_years"] + 2))
    if p["career_changer"]:
        allowed_years |= {int(n) for n in re.findall(r"\d+", p["previous_career"])}
    said = re.findall(r"(\d+)\s*\+?\s*(?:Jahre|Jahren|years?)\b[^.\n]{0,40}?(?:[Ee]rfahrung|[Ee]xperience|Berufspraxis)", text)
    for n in sorted({int(n) for n in said} - allowed_years):
        problems.append(f"says {n} years of experience, the persona has {p['experience_years']} years of paid IT work")

    words = len(re.findall(r"\w+", cv_text))
    low, high = WORDS[p["pages"]]
    warnings = [] if low <= words <= high else [f"length: {words} words for {p['pages']} page(s) ({low}-{high})"]
    if p["format"] in ("word_plain", "two_column_pdf") and re.search(r"(?m)^#{1,6} |\*\*", cv_text):
        warnings.append("Markdown in a plain-text format")
    if "no_headings" in p["messy_features"] and re.search(r"(?m)^#{1,6} ", cv_text):
        warnings.append("Markdown headings in a CV without headings")
    return problems, warnings


# ---------------------------------------------------------------- API

class Fatal(Exception):
    pass


class BadAnswer(Exception):
    def __init__(self, message, usage):
        super().__init__(message)
        self.usage = usage


def add_usage(total, usage):
    total["input"] += usage.input_tokens
    total["cache_write"] += usage.cache_creation_input_tokens or 0
    total["cache_read"] += usage.cache_read_input_tokens or 0
    total["output"] += usage.output_tokens


def cost(usage):
    return sum(usage.get(k, 0) * price for k, price in PRICES[MODEL].items()) / 1_000_000


def ask(client, messages):
    try:
        return client.beta.messages.create(
            model=MODEL, max_tokens=MAX_TOKENS,
            system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
            messages=messages,
            output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}},
            **FALLBACK)
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError,
            anthropic.NotFoundError, anthropic.BadRequestError) as e:
        raise Fatal(f"{type(e).__name__}: {e.message}") from e


def read_answer(response):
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
    if not isinstance(cv_text, str) or len(cv_text.strip()) < 200:
        return None, "no CV text in the answer"
    return cv_text.strip(), None


def write_one(client, p):
    first = {"role": "user", "content": persona_text(p)}
    messages, usage, best, error, history = [first], Counter(), None, None, []
    start = time.time()
    for attempt in range(1, MAX_ATTEMPTS + 1):
        response = ask(client, messages)
        add_usage(usage, response.usage)
        cv_text, error = read_answer(response)
        if error:
            history.append([f"no usable answer: {error}"])
            messages = [first]
            continue
        problems, warnings = check_cv(cv_text, p)
        history.append(problems)
        if best is None or len(problems) <= len(best["problems"]):
            best = {"cv_text": cv_text, "problems": problems, "warnings": warnings, "model": response.model}
        if not problems:
            break
        if response.model != MODEL:  # answered by the fallback model: start a fresh conversation
            messages = [first]
            continue
        note = ("Your CV breaks these rules:\n" + "\n".join(f"- {x}" for x in problems)
                + "\nWrite the whole CV again with these points fixed and everything else kept.")
        messages = messages + [{"role": "assistant", "content": response.content}, {"role": "user", "content": note}]
    if best is None:
        raise BadAnswer(error, dict(usage))
    return {**best, "attempts": attempt, "history": history, "usage": dict(usage),
            "seconds": round(time.time() - start, 1)}


# ---------------------------------------------------------------- run and outputs

def load_progress():
    hashes = {p["cv_id"]: input_hash(p) for p in PERSONAS}
    done = {}
    if PROGRESS_FILE.exists():
        for line in PROGRESS_FILE.open(encoding="utf-8"):
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if hashes.get(record.get("cv_id")) == record.get("input_hash"):
                done[record["cv_id"]] = record
    return done


def run(client, todo, workers):
    records, failures, usage, stop = [], [], Counter(), None
    with PROGRESS_FILE.open("a", encoding="utf-8") as progress, ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(write_one, client, p): p for p in todo}
        try:
            for n, future in enumerate(as_completed(futures), 1):
                p = futures[future]
                try:
                    out = future.result()
                except Fatal as e:
                    stop = str(e)
                    break
                except (BadAnswer, anthropic.APIError) as e:
                    usage.update(getattr(e, "usage", {}))
                    failures.append((p, str(e)))
                    print(f"[{n}/{len(todo)}] {p['cv_id']} FAILED: {e}", flush=True)
                    continue
                usage.update(out["usage"])
                record = {"cv_id": p["cv_id"], "input_hash": input_hash(p), **out}
                progress.write(json.dumps(record, ensure_ascii=False) + "\n")
                progress.flush()
                records.append(record)
                words = len(re.findall(r"\w+", out["cv_text"]))
                print(f"[{n}/{len(todo)}] {p['cv_id']} {p['field']:<9} {p['level']:<6} {p['cv_language']} "
                      f"{p['pages']}p {words:>5} words  answers {out['attempts']}  problems {len(out['problems'])}  "
                      f"{out['seconds']:>5.1f}s  ${cost(out['usage']):.4f}"
                      + "".join(f"\n      problem: {x}" for x in out["problems"])
                      + "".join(f"\n      warning: {x}" for x in out["warnings"]), flush=True)
        except KeyboardInterrupt:
            stop = "stopped with Ctrl+C"
        if stop:
            pool.shutdown(wait=True, cancel_futures=True)
    return records, failures, usage, stop


def write_outputs(done):
    rows = []
    with CVS_FILE.open("w", encoding="utf-8") as f:
        for p in PERSONAS:
            rec = done.get(p["cv_id"])
            if not rec:
                continue
            problems, warnings = check_cv(rec["cv_text"], p)  # always the current checks
            row = {"cv_id": p["cv_id"], "cv_text": rec["cv_text"], "words": len(re.findall(r"\w+", rec["cv_text"])),
                   "problems": problems, "warnings": warnings, "model": rec["model"], "attempts": rec["attempts"]}
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            rows.append((p, row, rec))
    return rows


def report(rows, run_note):
    out = ["# New-style CVs: report", "",
           f"Model {MODEL}, effort {EFFORT}. CVs written: {len(rows)} of {len(PERSONAS)}. Rules: `doc/12_new_style_test.md`.", ""]
    clean = sum(1 for _, r, _ in rows if not r["problems"])
    out.append(f"Pass all checks: **{clean} of {len(rows)}**. Answers per CV: "
               + ", ".join(f"{k}: {v}" for k, v in sorted(Counter(r['attempts'] for _, r, _ in rows).items())) + ".")
    fallback = [r["cv_id"] for _, r, _ in rows if r["model"] != MODEL]
    out.append(f"Answered by a fallback model: {len(fallback)}{' (' + ', '.join(fallback) + ')' if fallback else ''}.")
    out += ["", "| CV | field | level | years | background | German | CV lang | pages | format | messy | words | problems / warnings |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for p, r, _ in rows:
        notes = "; ".join(r["problems"] + r["warnings"]) or "-"
        out.append(f"| {p['cv_id']} | {p['field']}{' (career change)' if p['career_changer'] else ''} | {p['level']} | "
                   f"{p['experience_years']} | {p['background']} | {p['german_level']} | {p['cv_language']} | {p['pages']} | "
                   f"{p['format']} | {', '.join(p['messy_features']) or '-'} | {r['words']} | {notes} |")
    for key in ("field", "level", "background", "german_level", "cv_language", "pages"):
        c = Counter(str(p[key]) for p, _, _ in rows)
        out.append(f"\n{key}: " + ", ".join(f"{k} {v}" for k, v in sorted(c.items())))
    words = sorted(r["words"] for _, r, _ in rows)
    if words:
        out.append(f"\nWords: min {words[0]}, median {words[len(words) // 2]}, max {words[-1]} "
                   "(training CVs of step 6: 68-397, median about 170).")
    usage = Counter()
    for _, _, rec in rows:
        usage.update(rec["usage"])
    if rows:
        out += ["", "## Cost", "",
                f"All saved CVs: ${cost(usage):.2f} (input {usage['input']:,}, cache write {usage['cache_write']:,}, "
                f"cache read {usage['cache_read']:,}, output incl. thinking {usage['output']:,} tokens); "
                f"${cost(usage) / len(rows):.4f} per CV."]
    if run_note:
        out.append(run_note)
    return "\n".join(out) + "\n"


def write_examples(rows, ids):
    parts = ["# Two new-style CVs", ""]
    for p, r, _ in rows:
        if p["cv_id"] in ids:
            parts += [f"## {p['cv_id']}: {p['target_role']} ({p['field']}, {p['level']}, {p['experience_years']} years)", "",
                      "Persona (what the model got):", "", "```", persona_text(p), "```", "",
                      f"CV ({r['words']} words):", "", "````", r["cv_text"], "````", ""]
    EXAMPLES_FILE.write_text("\n".join(parts), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--limit", type=int, help="only this many personas not done yet")
    parser.add_argument("--redo", nargs="+", help="write these CVs again")
    parser.add_argument("--workers", type=int, default=WORKERS)
    parser.add_argument("--report", action="store_true", help="no API calls")
    parser.add_argument("--examples", nargs="+", default=["ood_02", "ood_28"], help="CVs for example_cvs.md")
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    assert len({p["cv_id"] for p in PERSONAS}) == len(PERSONAS) == 30
    with PERSONA_FILE.open("w", encoding="utf-8") as f:
        for p in PERSONAS:
            f.write(json.dumps({**p, "persona_text": persona_text(p)}, ensure_ascii=False) + "\n")
    done = load_progress()
    if args.redo:
        for cv_id in args.redo:
            done.pop(cv_id, None)
    todo = [p for p in PERSONAS if p["cv_id"] not in done]
    if args.redo:
        todo = [p for p in todo if p["cv_id"] in args.redo]
    if args.limit is not None:
        todo = todo[:args.limit]
    if args.report:
        todo = []
    print(f"{len(PERSONAS)} personas, {len(done)} CVs done. This run: {len(todo)} with {MODEL}, effort {EFFORT}.\n")

    run_note, stop = "", None
    if todo:
        MC.load_env(ENV_FILE)
        if not os.environ.get("ANTHROPIC_API_KEY"):
            sys.exit(f"No ANTHROPIC_API_KEY in {ENV_FILE}")
        client = anthropic.Anthropic(max_retries=5, timeout=600)
        start = time.time()
        records, failures, usage, stop = run(client, todo, args.workers)
        done.update({r["cv_id"]: r for r in records})
        run_note = (f"Last run: {len(records)} CVs in {(time.time() - start) / 60:.1f} min, ${cost(usage):.2f}"
                    + (f"; failed: {', '.join(p['cv_id'] for p, _ in failures)}" if failures else "") + ".")
    rows = write_outputs(done)
    text = report(rows, run_note)
    REPORT_FILE.write_text(text, encoding="utf-8")
    write_examples(rows, set(args.examples))
    print("\n" + text)
    if stop:
        sys.exit(f"STOPPED: {stop}")


if __name__ == "__main__":
    main()
