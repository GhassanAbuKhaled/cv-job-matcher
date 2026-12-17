# CV Match: does your CV fit the job?

A small AI model reads a CV and a German IT job ad and answers in seconds: a score from 0 to 100, the
fit, matching and missing skills, German and English, and a tip. Built end to end by one developer,
from the raw data to a deployed API and a web page.

**Try it:** https://ghassanabukhaled.github.io/cv-job-matcher/

## How it was built

| Step | What happened | Key numbers |
|---|---|---|
| **Data** | German IT job ads from the Bundesagentur für Arbeit, cleaned and turned into facts with an AI model; made-up CVs written to match | 1,000 ads → 839 IT ads; 1,200 CVs (200 deliberately messy); 6,000 CV and job pairs |
| **AI labels + review** | I labeled the 6,000 CV–job pairs with a large AI model and checked a sample by hand | 6,000 AI-generated labels |
| **Training** | Qwen3.5-4B fine-tuned with LoRA (rank 16) on the AI-generated labels | 5,400 pairs, 2 epochs, 66 minutes on one A100, about $2.60 |
| **Exam** | 600 pairs the model never saw, compared with the AI-generated labels | off by 3.0 points on average (untrained: 12.8); same fit in 92.3% (untrained: 42.7%); skills F1 0.90; new kinds of CVs and jobs: 3.5 points, 88% |
| **API** | vLLM on one L4 GPU at Modal, behind a Supabase Edge Function | about 7 s per answer, about 80 s from sleep; 5 checks per visitor and 50 per day |

**Fairness:** German and international candidates with the same skills get almost the same scores.
The trained model's gap (+1.8 points, same skill band) is not larger than the AI-label
reference gap (+2.0). Names
are never part of the input: they become `[NAME]` in training and on the page. The test set has 120
CVs, so gaps like these move by a few points.

## Responsible by design

- The browser removes the name and contact details before anything is sent, and shows exactly what
  would be sent.
- No text is sent without consent. At launch, only the example can be run; checking your own CV comes
  after a privacy review.
- No CV, job ad or answer is stored. The logs hold only lengths and times.
- Daily limits cap the cost. The model's key stays on the server; the page only knows a public key.

## The docs

| Doc | What it covers |
|---|---|
| [01](doc/01_get_data.md) | Get the job ads from the Bundesagentur für Arbeit |
| [02](doc/02_clean_data.md) | Clean the ads: text, short ads, near-duplicates |
| [03](doc/03_extract_data.md) | Extract the facts with an AI model and keep the IT ads |
| [04](doc/04_merge_skills.md) | Merge the skill names |
| [05](doc/05_cv_profiles.md) | Make CV profile cards |
| [06](doc/06_make_cvs.md) | Write the CV texts with an AI model |
| [07](doc/07_make_pairs.md) | Pair CVs with jobs |
| [08](doc/08_teacher_labels.md) | Generate labels with a large AI model and check a sample by hand |
| [09](doc/09_training_data.md) | Make the training data and the test split |
| [10](doc/10_training.md) | Train the small model with LoRA |
| [11](doc/11_evaluation.md) | The exam on 600 test pairs, with the fairness check |
| [12](doc/12_new_style_test.md) | A second test with new kinds of CVs and new jobs |
| [13](doc/13_api.md) | The API: the trained model on Modal |
| [14](doc/14_backend.md) | The backend: a Supabase Edge Function in front of the API |
| [15](doc/15_web_app.md) | The web page on GitHub Pages |

The Edge Function `cv-match` lives in a separate project (bewerber-cockpit); doc 14 describes it.

## Run the web page

```bash
cd web
npm install
VITE_MOCK=on npm run dev     # a fake backend, no keys needed; try ?mock=cold or ?mock=limit
npm test
npm run build
```

For a real backend, copy `web/.env.example` to `web/.env.local` and fill in the two values (doc 15).

## License

MIT, see [LICENSE](LICENSE).
