# Step 5: Make CV profile cards

Script: `scripts/make_cv_profiles.py`
Lists: `scripts/cv_profile_lists.py` (names, fake companies, skill stacks, task templates; edit by hand)
Input: `data/extracted/jobs_final.jsonl` (read only, never changed)
Output: `data/cvs/cv_profiles.jsonl` (1,200 cards in two batches of 600), `data/cvs/example_cards.md` (6 cards to read)

A card is the plan for one fake CV: who the person is, what they can do, and every job and study
with dates, company, city and tasks. It is not the CV text yet. The cards are made so that a later
step can write CVs that match the job ads: every skill on a card is a skill name from the ads.

## How to run

```bash
python3 scripts/make_cv_profiles.py                          # make, check and count the cards
python3 scripts/make_cv_profiles.py --show cv_0007 cv_0123   # print cards from the file
```

Only the standard library is used, and there are no API calls. The random seeds are fixed (42 and
2027), so every run writes the same file, byte for byte. The script runs in about a second.

## Two batches

| Batch | Cards | Seed | Messy cards |
|---|---|---|---|
| 1 | cv_0001 – cv_0600 | 42 | 0 |
| 2 | cv_0601 – cv_1200 | 2027 | 200 |

- **Same mix, other people.** Each batch has the full mix below (fields, levels, German levels,
  career changers) and its own seed. No name and no profile is in both batches.
- **Batch 1 is made exactly as before.** It uses the same random numbers in the same order. Its
  cards changed in two ways only: every card got the fields `messy` (false) and `messy_features`
  ([]), and 90 cards lost a "Junior" in a job title (see "Work history").
- **More names for batch 2.** The name lists of step 5 have, for example, 8 first names × 10 last
  names for India: 80 per gender, too few for 1,200 cards. `MORE_NAMES` in the lists adds 6 first
  names per gender and 6 last names for each of the 16 countries. Only batch 2 uses them, so the
  names of batch 1 stay the same. None of the new names is also a common German or English word
  (step 6 looks for parts of the real name in the CV text).
- **200 messy cards** in batch 2 (see "Messy cards").

## The mix

Per batch (all 1,200 cards: twice these numbers):

| Field | junior | mid | senior | total |
|---|---|---|---|---|
| Frontend | 38 | 35 | 27 | 100 |
| Backend | 38 | 35 | 27 | 100 |
| Mobile | 35 | 32 | 23 | 90 |
| Fullstack | 35 | 32 | 23 | 90 |
| Data / AI | 35 | 32 | 23 | 90 |
| DevOps | 35 | 32 | 23 | 90 |
| Career changer | 24 | 12 | 4 | 40 |
| **total** | **240 (40%)** | **210 (35%)** | **150 (25%)** | **600** |

- **Level** is set by years of paid IT work: junior 0–2 years, mid 3–4, senior 5+. Most career
  changers are juniors; the other fields fill up the rest, so the totals are exactly 40 / 35 / 25%.
- **Career changers** also get an IT field (Frontend 10, Fullstack 9, Data / AI 8, Backend 6,
  DevOps 5, Mobile 2), so a later step can match them to ads.
- **German**: exactly half B1 / B2 / C1 (75 / 105 / 120) and half C2 / native (70 / 230). Some
  cards name a certificate (Goethe, telc, TestDaF, DSH).
- **English**: B2, C1 or C2, more often higher for people from countries where English is used at
  work or university (India, Nigeria).
- **Degree**: from Germany, from abroad, or none. "None" means studies not finished, or learned on
  their own or at work.
- **Background**: German, German with family from abroad, international living in Germany, or
  international still living abroad. 16 countries of origin, with names, universities and cities
  from that country.
- **CV language**: mostly German. English is more likely when the person's German is low.
- **Style**: short or long, and one of six formats (classic table, modern profile, compact one
  page, skills first, Europass, project list).
- **Extras**: sometimes methods (Agile, Scrum, Kanban), projects, certificates and short gaps.

## Messy cards

Many real CVs are less tidy than the others. 200 cards of batch 2 are marked `"messy": true`, with
the list of what is messy in `messy_features`. A messy card gets 1, 2 or 3 of these six items
(35 / 40 / 25%), each as one of its variants:

| Item | Feature(s) | What the CV will have |
|---|---|---|
| typos | `typos` | 2–4 small typos in normal words, never in skill names, titles or dates |
| dates | `year_only_dates` or `mixed_date_formats` | "2019 – 2021", or formats mixed: "03/2021", "März 2021", "2021" |
| sections | `unusual_section_order` or `no_section_titles` | sections in an odd order, or no section titles at all |
| skills | `long_skill_list` | the skills one per line, unsorted, methods mixed in: a list that looks long |
| languages | `mixed_languages` | German and English in one CV |
| tasks | `short_tasks` or `no_old_job_tasks` | tasks of 2–5 words, or an old job with no tasks |

- The card only names the features; step 6 (`doc/06_make_cvs.md`) carries them out. Nothing else on
  a messy card is different: a long skill list has the normal number of skills for the level.
- Which cards are messy and which features they get is drawn with its own random numbers
  (seeded with the batch seed), so it does not change the people.
- Two rules: a Europass CV gets no `no_section_titles` (the Europass layout is its headings), and
  `no_old_job_tasks` needs at least two experience entries, so that the old one is not the only one.
  Otherwise the other variant of the item is used.

## Card fields

| Field | What it holds |
|---|---|
| `cv_id`, `group`, `field`, `stack` | `cv_0001` …; group as in the table; field (for changers: the IT field); stack, e.g. "React" or "Data Engineer" |
| `career_changer`, `level` | true / false; junior, mid or senior |
| `experience_years`, `experience_months` | paid IT work only (see below); years are full years |
| `target_role` | the job the person applies for, e.g. "Senior Android Developer" |
| `name`, `city`, `country`, `background`, `origin` | fake name; where the person lives; where they are from |
| `german_level`, `german_certificate`, `english_level`, `other_languages` | languages |
| `degree` | highest finished degree: level, title, country, in Germany yes/no, IT subject yes/no |
| `education[]` | studies, Ausbildung, retraining: title, school, city, country, from, to, finished |
| `experience[]` | jobs, internships, Werkstudent jobs, old non-IT jobs: role, company, industry, city, from, to, months, tasks, tech |
| `gaps[]` | from, to, months, reason |
| `currently_employed` | true if the last job runs until "present" |
| `skills`, `methods` | skill names from the job ads; Agile / Scrum / Kanban |
| `projects[]`, `certificates[]` | name, year, and for projects a short description and tech |
| `cv_language`, `cv_length`, `cv_format` | how the CV should be written |
| `messy`, `messy_features` | true / false; the messy features (empty for normal cards) |

Dates are `YYYY-MM`. "present" means December 2026. An end month counts as a full month, so
`2024-01` to `2024-12` is 12 months. Text on the card (roles, tasks, titles) is already in the CV
language.

## How a card is made

1. **Group, level and German level** are dealt out from fixed counts per batch, so the mix is
   exact. Everything else is drawn at random with set weights.
2. **Person**: background, origin, fake name, city, languages.
3. **Skills**: each field has stacks (e.g. Backend: Java, Python, .NET, Node.js, Go, PHP). A stack
   has core skills that always come first and a pool of other skills. Skills from the pool are
   drawn with a weight that grows with the number of ads that name them, so common skills are
   common on the cards too. Juniors get 5–9 skills, mids 8–13, seniors 11–17.
4. **Path**: how the person got here, e.g. bachelor in Germany, bachelor + master, Ausbildung as
   Fachinformatiker, degree abroad and then a move to Germany, studies not finished, self-taught.
5. **Work history** (see below), then tasks, projects and certificates.
6. **Messy features** for the messy cards of batch 2.
7. **Checks** on every card and on the whole set.

## Work history

The years for the level are planned first, then split into jobs. The timeline is laid out
backwards from today: last job, earlier jobs, studies.

- **Juniors**: internships and Werkstudent jobs during their studies, then a first job or no job
  yet (57 of 480 cards). Some have own projects instead of jobs.
- **Mid**: 1–2 IT jobs.
- **Seniors**: 2–4 IT jobs. Some have a lead role as the last job (team lead, tech lead). A few work
  as freelancers.
- **Career changers**: an old non-IT job (40 different ones: nurse, hotel clerk, warehouse
  worker, teacher, …), then retraining (an IHK Umschulung of 24 months with a long internship, or a
  bootcamp / course of 3–9 months), then a first IT job.
- **Gaps** of 2–6 months, with a reason that fits the place in the timeline: moving to Germany,
  a German course, job search, parental leave, care for a family member, self-study.
- Between two jobs there can be up to one month without a gap entry; after studies up to three.
- Study start months are the usual ones: October or April in Germany, August or September for an
  Ausbildung, the country's own terms abroad.
- **"Junior" only up to 3 years.** The first IT job often has "Junior" in its title. A job with
  "Junior" in the title lasts at most 36 months; a longer first job gets the title without
  "Junior". (Before this rule, 90 cards of batch 1 had a "Junior" job of 37 to 118 months; the rule
  only takes the word away, so nothing else on these cards changed.)

**What counts as experience.** Only paid IT jobs and freelance IT work count towards the years
and the level. Internships, Werkstudent jobs, the IT internship inside an Umschulung and old
non-IT jobs are on the card but do not count. This is how most job ads mean "3 years of
experience".

**Tasks.** Each entry has 2–4 tasks from templates. A template is used only if the person has the
skills it names, so a task never mentions a skill that is not on the card. `tech` lists the skills
used in that job. Some tasks are only for people with 2+ years of work (onboarding colleagues,
splitting a monolith), some only for one stack (forecasts for data analysts, model evaluation for
ML engineers). A task is not repeated on a card unless no new one fits.

**Time.** Skills and titles are not used before they existed: no RAG in 2015, no "GenAI Engineer"
before 2023, no "B.Sc. Data Science" before 2014. Older jobs get the older title ("Data Scientist"
instead of "AI Engineer", "Web Developer" instead of "React Developer").

**Places.** The current job is in the city where the person lives. Student jobs are often near
the university. People who studied abroad worked there first, then moved to Germany.

## Names, companies, schools

- People's names are made up from common first and last names of the country of origin. No two
  of the 1,200 cards have the same name. Batch 2 also uses the extra names (see "Two batches").
- Companies are made up (e.g. "Funkenflug Solar GmbH", "Codexa Digital Pvt. Ltd.") from word
  lists per industry and country. Training providers (bootcamps, Umschulung centres) are made up
  too.
- Universities and certificates are real (TU München, Savitribai Phule Pune University, AWS
  Certified Developer – Associate), because a CV with a fake university looks wrong. Certificates
  only appear after the year they were first offered.

## Checks

The script stops with a list of problems if any check fails. Checks on every card:

- dates are valid, between 1990 and today, and the months match the dates
- no overlaps between jobs or between studies; student jobs lie inside the study
- every hole in the timeline is a listed gap (or at most 1 month between jobs, 3 after studies)
- every listed gap matches a hole and is 2–6 months long
- paid IT months add up to `experience_months`, and the years fit the level
- number of IT jobs fits the level; lead roles only for seniors
- no job title with "Junior" for a job of more than 36 months
- career changers: old job, then retraining, then IT job, in this order
- every skill exists in the job ads, no skill twice; skill count fits the level
- 2–4 tasks per entry, no unfilled placeholder, `tech` only lists skills from the card
- no skill, title or subject before its time
- the person's age makes sense (18–62)
- the current job is in the city where the person lives
- messy: `messy` is true exactly when there are features; 1–3 features, known names, at most one
  variant per item; no `no_section_titles` in a Europass CV; `no_old_job_tasks` only with 2+ entries

Checks on the whole set: 1,200 cards with the ids in order; per batch the exact counts per group
and level, the exact German split and the number of messy cards (0 and 200); unique names over
both batches. `check_lists` also stops the script if a skill in the lists is not in the job ads.

The checks were tested by breaking cards on purpose (overlap, wrong month sum, unknown skill, wrong
level, skill before its time, fake gap): each one was found. For the first 600 cards, a separate
small script with no code shared with the generator found the same result: 0 problems.

**Batch 1 was checked against the first run:** with the two new fields taken off and "Junior"
put back into the 90 titles, its 600 cards are the same as before, line for line.

## Results (run of 2026-12-15)

1,200 cards, 0 problems. Two runs (also with a different `PYTHONHASHSEED`) give the same file.

**Experience**

| Level | Years | Median | IT jobs per card |
|---|---|---|---|
| junior | 0–2 | 1 | none 57, one 423 |
| mid | 3–4 | 4 | one 183, two 237 |
| senior | 5–20 | 8 | two 105, three 120, four 75 |

97 seniors have a lead role, 17 are freelancers. 267 Werkstudent jobs and 441 internships.
440 jobs have "Junior" in the title, none of them longer than 36 months.

**Languages**

- German: B1 150, B2 210, C1 240 (600) / C2 140, native 460 (600). 408 cards name a certificate.
- English: B2 281 (23%), C1 605 (50%), C2 314 (26%).
- Background: international in Germany 651, German 373, German with family from abroad 87,
  international abroad 89. Most common origins: India 148, Turkey 63, Ukraine 61, Iran 52, Syria 50.

**Degree** (highest finished)

- Germany 664 (55%): master 375, bachelor 218, Ausbildung 66, PhD 5
- abroad 402 (34%): bachelor 260, master 142
- none 134 (11%): 68 did not finish their studies, the rest learned on their own or at work
- career changers' retraining: 38 Umschulung (IHK), 42 bootcamp / course

**CV**

- language: German 922 (77%), English 278 (23%)
- length: short 618, long 582
- format: classic table 394, modern profile 304, compact one page 171, skills first 142,
  Europass 106, project list 83

**Extras**

- methods: 579 cards (48%) name one (Agile 318, Scrum 329, Kanban 103)
- projects: 523 (44%), certificates: 271 (23%)
- gaps: 280 (23%), all 2–6 months
- currently employed: 1,072 (89%)

**Skills**

- average per card: junior 7.0, mid 10.5, senior 13.9
- 269 different skills on the cards, all from the job ads (1,439 names there)
- all of the top 50 skills of the job ads appear on at least one card
- most common: Git 976, Docker 467, TypeScript 390, CSS 385, HTML 376, CI/CD 346, REST 335,
  Python 322, JavaScript 281, Linux 262

**Messy cards** (all in batch 2)

- 200 cards: 1 feature 77, 2 features 77, 3 features 46
- typos 65, mixed languages 62, long skill list 61, short tasks 38, unusual section order 32,
  year-only dates 31, no section titles 30, mixed date formats 27, old job without tasks 23
- levels: junior 87, mid 63, senior 50 (about the 40 / 35 / 25 of the whole batch); all groups,
  12 career changers; CV language German 149, English 51

## Known limits

- **The `category` field of the ads is not used.** It is noisy (the Mobile category has ads for
  Intune and Microsoft Office). The skill stacks are written by hand instead, and every skill
  name in them is checked against the ads.
- Skills on the cards are the common skills of each stack. Rare skills from the ads (1,439 names,
  most in one ad only) do not appear.
- Tasks come from about 300 templates. Two cards of the same stack can share task lines; with
  1,200 cards this happens more often than with 600.
- A career changer who did the same old job twice (nurse at two hospitals) can have the same task
  in both jobs.
- Some combinations are possible but rare in real life, e.g. a design degree at an engineering
  university abroad.
- Messy features are drawn at random, not from the person: a senior is as likely to have a messy
  CV as a junior.
- Batch 2 has more different names than batch 1 (the extra name lists), so a name from the extra
  lists shows that a card is from batch 2.
- The year is fixed to December 2026 ("present"). Running the script later still gives the same
  cards.
