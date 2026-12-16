# Step 4: Merge skill names

Script: `scripts/merge_skills.py`
Input: `data/extracted/jobs_extracted.jsonl` (read only, never changed)
Mapping: `config/skill_aliases.txt` (edit by hand)
Output: `data/extracted/jobs_final.jsonl`

The model does not always write a skill the same way: "VS Code" and "Visual Studio Code",
"NodeJS" and "Node.js", "REST APIs" and "REST". This step gives each skill one name, so the
counts are right.

## How to run

```bash
python3 scripts/merge_skills.py
```

Only the standard library is used, and there are no API calls. The script runs in under a
second, so it can be run after every change to the mapping.

## The mapping file

`config/skill_aliases.txt` has one line per skill:

```
Visual Studio Code: VS Code, VSCode
JavaScript: JS, ECMAScript, ES6
Kubernetes: K8s
```

- The name before `:` is the name in the output; every alias after it is replaced by that name.
- Capital letters and extra spaces don't matter: `vscode` matches `VSCode`.
- Names that differ only in capital letters (`git` / `Git`) are merged without a line in the
  file: the spelling used most often wins.
- `#` starts a comment line.
- If an alias appears twice for two different names, the script stops and names the line.

The file is outside `data/`, so it is kept in git.

## What the script does

1. Every name in `must_have_skills`, `nice_to_have_skills` and `methods` is replaced by its name
   from the mapping (or its most common spelling). Skills and methods share one mapping file.
2. In each ad, a skill is kept only once. A skill in both lists stays in `must_have_skills`.
   Methods are checked for duplicates on their own.
3. All other fields stay as they are. `jobs_final.jsonl` has the same ads in the same order as
   `jobs_extracted.jsonl`.

## Output on screen

- how many different names there were before and after, and every replacement with its count
- the top 50 skills: in how many ads, how often must-have and nice-to-have
- the top 10 methods: in how many ads
- **names that still look alike**: names that are equal when versions, punctuation, `.js` and
  `API` are ignored (`Angular 17` / `Angular`, `Vue` / `Vue.js`). They are only suggestions: add
  them to the mapping if they are the same skill.

## Results (run of 2026-12-15)

839 IT ads. 1,560 different names before merging, 1,452 after; 522 names replaced (109 different
replacements). The mapping was extended once after the full run with the variants found in the
data (`# ---- added after the full run`).

Name decisions: "Spring" is merged into **Spring Boot** (an ad that asks for Spring Boot also
means Spring; 140 ads together, 13 of them named both) and "GitLab CI" into **GitLab** (100 ads).
"REST" stays "REST", not "REST APIs". Spring Security, Spring AI, Spring Cloud stay separate
skills. The look-alike check now finds only 4 groups, all
different skills (Angular / AngularJS, C / C4, X.509 / x86, ARC / arc42).

Top 10 skills: Python 308 ads (37%), CI/CD 303, Java 279, Docker 221, Kubernetes 213,
TypeScript 188, REST 172, Git 167, React 161, AWS 161. The full top 50 is printed by the script.

Methods: 324 of 839 IT ads name at least one. Agile 276 (33%), Scrum 101 (12%), Kanban 32,
ITIL 25, SAFe 19. Every other method appears in one ad only; a few of those are skills the model
put into `methods` by mistake (DevOps, CI/CD, GitOps, one ad each).
