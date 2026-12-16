# Step 2: Clean the data

Script: `scripts/clean_jobs.py`
Input: `data/raw/jobs_raw.jsonl` (read only, never changed)

```bash
python3 scripts/clean_jobs.py
```

| Output | Content |
|---|---|
| `data/clean/jobs_clean.jsonl` | the cleaned ads, one JSON object per line |
| `data/clean/jobs_clean.csv` | the same as CSV (UTF-8, descriptions with line breaks are quoted) |
| `data/clean/removed_ads.jsonl` | every removed ad: step, reason, and for duplicates the ad that was kept |
| `data/clean/examples_before_after.md` | 3 ads in full, before and after, to check the result by eye |

The fields are the same as in the raw file, plus `age_days`:
`refnr, title, employer, city, category, search_keyword, published_date, age_days, url, full_description`

The script runs in a few seconds and always starts again from the raw file, so it can be run
as often as needed.

## Steps and results (run of 2026-12-15)

| Step | What it does | Removed |
|---|---|---|
| 1. Text | HTML tags and entities, extra spaces, empty lines | 0 (984 descriptions changed) |
| 2. Short ads | description under 300 characters | **5** |
| 3. Missing title | title from the first line of the description | 0 (1 title filled) |
| 4. Near-duplicates | same title + employer + city, or almost the same text | **77** |
| 5. City names | uniform names | 0 (203 ads changed) |
| 6. Personal data | emails, phone numbers, contact names → `[REMOVED]` | 0 (323 ads changed) |
| 7. Age | adds `age_days`, removes nothing | 0 |

**1,000 → 918 ads.**

| Category | Raw | Clean |
|---|---|---|
| Frontend | 200 | 189 |
| Backend | 200 | 186 |
| Mobile | 150 | 130 |
| Fullstack | 150 | 140 |
| Data / AI | 150 | 133 |
| DevOps | 150 | 140 |

### 1. Text

- All line break kinds (`\r\n`, `\r`, U+2028, U+2029) become `\n`.
  U+2028 is not escaped in JSON and breaks tools that split lines on it.
- HTML entities are decoded (`&amp;` → `&`, `&nbsp;` → space), twice if a text was escaped twice.
- `<br>`, `</p>`, `</li>` … become line breaks, other tags are removed.
  Only tags are removed: text like `<5 years` stays.
- All kinds of spaces (non-breaking, tabs, zero-width) become one normal space.
  Each line is trimmed.
- Empty lines are removed, and so are lines without any letter or digit (`-`, `**`, `---`).
- **Markdown is kept** (`**bold**`, `## headings`, `[links](...)`, in 409 ads). It is not HTML,
  and it can be removed in a later step if needed.

### 2. Short ads

Ads whose cleaned description has fewer than 300 characters are removed (5 ads, 279–293
characters). The limit is measured after step 1.

### 3. Missing title

One ad had no title (`10000-1207544109-S`). Its first line became the title:
"Frontend-Entwickler gesucht: Werde Teil des dxm Teams". A first line only counts as a title if
it is 5–150 characters long and contains letters. Otherwise the ad would be removed (this
happened 0 times).

### 4. Near-duplicates

The ads are sorted newest first, so from each group of duplicates **the newest ad is kept**.
An ad is removed if:

1. **Same title + employer + city** (14 ads). Compared in lower case, without the gender tag,
   so `(m/w/d)` and `(w/m/d)` count as the same.
2. **Almost the same description** (63 ads). Both texts are split into 5-word sequences.
   The share they have in common (Jaccard similarity) must be:
   - at least **0.90** if the titles are the same. Mostly this is the same job posted for
     several cities, e.g. "Data Scientist Karten & Payment" in Münster and Hannover.
   - at least **0.98** if the titles are different.

**Why the second limit:** some employers use one template for different jobs. "Senior C#
Entwickler" and "Senior Python Entwickler" (BCM Solutions) share 96% of their text, and so do
"SI Engineer" and "AI Engineer" (Tesla). These are different jobs, and the 4% that differs is
exactly the tech stack, so both are kept. Ads with different titles but practically identical
text (≥ 98%) are still removed, e.g. one Bechtle text used for two job titles.

`removed_ads.jsonl` lists every removed duplicate with `duplicate_of`, so each decision can be
checked.

### 5. City names

Rules, in this order:

| Rule | Example |
|---|---|
| cut at the first comma | `Nürnberg, Mittelfranken` → `Nürnberg` |
| cut at `/` | `Glienicke/Nordbahn` → `Glienicke` |
| remove brackets | `Langenfeld (Rheinland)` → `Langenfeld` |
| remove `am / an der / im / in der / bei / vor der / ob der / auf der …` | `Frankfurt am Main` → `Frankfurt`, `Garching bei München` → `Garching` |

`Frankfurt (Oder)` is kept as it is, so it does not become `Frankfurt`.
Suburbs keep their own name (`Garching` is not changed to `München`).

### 6. Personal data

Everything found is replaced with `[REMOVED]`.

- **Emails** (254): normal addresses, `mailto:` links, Markdown links like `[a@b.de](mailto:a@b.de)`,
  and `name (at) firma (dot) de`. Also in `title` and `employer`: one ad had an email address
  as its employer name, so its employer is now `[REMOVED]`.
- **Phone numbers** (207): `+49 …`, `0049 …`, `0…` with spaces, `/`, `-`, brackets, at least
  7 digits. Not dates, times or postal codes. Not reference numbers like `041226-1-MÜN`.
- **Contact names** (233). German capitalizes every noun, so "two capitalized words" is not
  enough to find a name. A name is only replaced in places where only a person fits:
  - after `Frau / Herr / Herrn / Mr. / Ms.`, with titles like `Dr.` or `PD Dr.`
  - right before removed contact data: "Tina Dawn unter [REMOVED]", "Doris Böhner: [REMOVED]"
  - in typical sentences: "steht dir … zur Verfügung", "Sie erreichen …", "… hilft Ihnen",
    "Hi, ich bin …", "please reach out to …", "The contact person … is …"
  - with a role in brackets: "an Melissa (HR)", "bei Aylin Semerci (Personalreferentin)"
  - on its own line, after a heading like "Ihre Ansprechpartnerin" or "Noch Fragen?", or up to
    3 lines above contact data (name, role, address, phone)
  - a full name found once is removed everywhere in that ad

  Never replaced: list items (`* Unbefristeter Arbeitsvertrag`), and words from a stoplist
  (role words, pronouns, common nouns such as "Recruiting", "Kontakt", "Gehaltsvorstellung").
  Stopwords at the edge of a match are cut off: "Personalreferentin Hanna Hlawatsch" →
  "Hanna Hlawatsch".

### 7. Age

`age_days` = days between `published_date` and the day the script runs. It changes every day.
No ad is removed.

- **73** ads are older than 1 year (> 365 days)
- **15** ads are older than 2 years (> 730 days)
- the oldest is 1,936 days old (published 2021-08)

## Known limits

- **Names are found by rules, not by a language model.** The rules were tuned on all 1,000 ads:
  about 135 different names are replaced, including the ~40 names that a manual check found
  missing in earlier versions. A few non-names are removed too: the care home name "Feierabendhaus Volksdorf", the place
  "Groß Borstel", the heading "Preferred Qualifications". A name in a sentence form that no
  rule knows can still be missed.
- In a few ads the API returns the whole text as one line, with words glued together
  (`KontaktMeike Bodemann, HR Manager…`). Names glued to other words like this cannot be
  found reliably.
- What is left of a removed link can stay, e.g. `[REMOVED]?subject=Meine%20Bewerbung`.
- Ads that are not IT jobs (search noise) are not removed in this step.
