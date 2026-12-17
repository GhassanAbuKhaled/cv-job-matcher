# Step 11: The exam (600 test pairs)

| Run | Pairs | Status |
|---|---|---|
| Try run | 20 | done 2026-12-15, about $0.40 |
| **Full run** | **600** | **done** 2026-12-15: about 5 minutes, about $0.43 |

Three systems rate all 600 test pairs from step 9. Each answer is compared with the AI-generated
reference label (step 8); a sample of the labels was checked by hand. The test pairs were never used
in training. Script: `scripts/eval_modal.py`.
Report: `data/eval/eval_report.md`.

## The three systems

| System | What it is | How it answers |
|---|---|---|
| **trained** | Qwen3.5-4B with the LoRA adapter of step 10 merged in (16-bit) | full JSON, like the reference labels |
| **base** | Qwen3.5-4B without training | full JSON, same system prompt and user message |
| **embeddings** | `Qwen/Qwen3-Embedding-4B` | only a score and a fit |

- **trained and base** run with vLLM 0.35.0. Both get exactly `config/system_prompt.txt` and the
  same user message. The chat template is used with `enable_thinking=False`. Decoding is greedy
  (temperature 0), with at most 512 new tokens, and stops at `<|im_end|>`.
- **embeddings**: the CV and the job are each turned into a vector. The CV gets a short instruction
  ("Given a CV, find job ads that fit the person's skills, experience and languages"); the job gets
  none. The cosine of the two vectors becomes the score through a straight line,
  `score = a × cosine + b`, cut to 0–100. `a` and `b` are fitted on the **5,400 train pairs only**
  (least squares). The fit comes from the score: 70–100 good, 40–69 medium, 0–39 bad.

vLLM ran the merged model without problems, so the fallback (vLLM with the LoRA adapter) was not
needed. The script would have switched to it automatically and noted it in the report.

## How to run

```bash
.venv/bin/modal run scripts/eval_modal.py --mode try    # 20 test pairs: vLLM check, time + cost estimate
.venv/bin/modal run scripts/eval_modal.py --mode full   # all 600 test pairs + report
.venv/bin/python scripts/eval_modal.py --report full    # only rebuild the report (no Modal, no cost)
```

The try run uses the same 20 test lines as the quick test of step 10, so the merged model can be
checked against the adapter. At the end it prints the time and cost estimate for all 600. **Then
stop and decide**: the full run only starts with an explicit OK.

## What the script does

1. **Uploads** `train.jsonl`, `test.jsonl`, the id lists and `system_prompt.txt` to the Volume
   `cv-job-data`. On Modal, every function checks the SHA-256 of the data against the Mac.
2. **Merge** (training image, the same Unsloth versions as step 10). Loads the base model and the
   adapter from `cv-job-runs:/full/lora_adapter` and saves the merged model in 16-bit to the
   Volume `cv-job-models` at `/qwen35-4b-cv-merged`. This is the model for the app API. It checks the
   result: the same weights as the base, a trained layer changed, an untrained layer unchanged. If
   the merged model for this adapter is already there, the merge is skipped.
3. **base** and **embeddings** start at the same time as the merge. **trained** starts after it.
4. In each vLLM run, 10 answers are first timed one at a time (like an app). Then all 600 are run in
   one batch.
5. **On the Mac**: the answers are saved, the embedding line is fitted on the train pairs, and
   `eval_report.md` is written. The card fields (name, background, origin, gender) are read **only
   here**, for the fairness check. They are never in a prompt and never leave the Mac.

## Safety: time and cost

| | |
|---|---|
| GPU | A100 40GB, one per function (merge, trained, base, embeddings) |
| Hard timeout | 2 hours per function; Modal stops it then |
| Price | about $2.19 per GPU hour, plus a little for CPU and memory |
| Try run first | 20 pairs, then wait for an OK |

## Where things are

| What | Where |
|---|---|
| merged model (for the app) | Modal Volume `cv-job-models`: `/qwen35-4b-cv-merged/` (9.3 GB, with `system_prompt.txt`, `training_info.json`, `merge_info.json`) |
| answers on Modal | Volume `cv-job-runs`: `/eval/full/<system>.jsonl` |
| answers of each system | `data/eval/answers_trained.jsonl`, `answers_base.jsonl`, `answers_embeddings.jsonl` |
| cosine of every pair | `data/eval/embeddings_cosine.jsonl` (train and test) |
| report, numbers | `data/eval/eval_report.md`, `data/eval/metrics.json` |
| times, costs, versions, the embedding line | `data/eval/run_info.json` |
| try run | `data/eval/try/` |

Each answer line has `pair_id`, `answer` (the raw text), `output_tokens`, `finish_reason`,
`prompt_tokens` and `prompt_sha256`. The embeddings answers have `pair_id`, `cosine` and `answer`.

## How the answers are scored

| Measure | How |
|---|---|
| valid JSON | the whole answer is one JSON object |
| score error | absolute difference to the reference label's score: mean, median, share within 5 and 10 points |
| fit | share with the same fit as the reference labels, and a 3×3 table |
| skills | `matching_skills` and `missing_skills`: precision, recall and F1, summed over all answers. Names are compared after lower-casing and removing spaces, `-`, `_` and `.` |
| languages | share where `german.ok` and `english.ok` are the same as the reference labels |
| time per answer | in a batch of 600, and alone (median of 10 single requests) |

Shares are of **all** 600 pairs. An answer that is not JSON counts as wrong.

## Results (full run, 2026-12-15)

| | trained | base Qwen3.5-4B | embeddings |
|---|---|---|---|
| valid JSON | **100%** | 63.8% | – |
| score: mean error | **3.0** | 12.8 | 11.5 |
| score: median error | **2** | 11 | 10 |
| score: mean (system − reference label) | **0.0** | −8.9 | +0.2 |
| score within 5 points | **84.8%** | 16.0% | 26.2% |
| score within 10 points | **98.8%** | 29.8% | 54.2% |
| fit same as reference label | **92.3%** | 42.7% | 59.2% |
| matching_skills: precision / recall / F1 | **90 / 89 / 90** | 46 / 74 / 57 | – |
| missing_skills: precision / recall / F1 | **89 / 88 / 89** | 37 / 25 / 30 | – |
| german.ok same | **99.8%** | 61.3% | – |
| english.ok same | **99.7%** | 60.7% | – |
| time per answer, alone | 1.4 s | 2.1 s | – |
| time per answer, in a batch of 600 | 0.09 s | 0.11 s | 0.04 s per text |

**Fit of the trained model against the AI-generated reference labels:**

| reference label ↓ / trained → | good | medium | bad |
|---|---|---|---|
| good (150) | 142 | 8 | 0 |
| medium (285) | 12 | 258 | 15 |
| bad (165) | 0 | 11 | 154 |

The trained model never mixes up good and bad. 40 of its 46 fit misses are pairs where the reference label's
score is within 5 points of a border (40 or 70).

**What it means:**

- **trained** answers closely match the AI-generated reference labels. It always gives valid JSON with all 8 fields,
  in the right order. Its scores are on average neither higher nor lower than the labels, and its
  correlation with the reference scores is 0.98. Its largest score error is 16 points.
- **base** fails to give valid JSON in 217 of 600 answers (36%). In about 3 of 4 of these, it copies
  the format line literally, for example `"needed": "C1 plus" required`; 2 answers were cut at 512
  tokens. Even on its 383 usable answers, it is far off: same fit 67%, within 10 points 47%, scores
  9 points lower than the reference labels. It lists many skills the labels don't and finds few
  missing skills (recall 25%). Training made the biggest difference.
- **embeddings** knows nothing about languages, years or the level, only about how similar the
  texts are. Its cosine correlates 0.69 with the reference scores on the test pairs (0.71 on train).
  A straight line pulls scores toward the middle (they range 23–90, the reference labels' 12–95), so it
  calls most pairs "medium": it finds only 53 of 150 good pairs and 72 of 165 bad ones.

### By group

Mean score error / within 10 points / fit same as the reference labels:

| group | pairs | trained | base | embeddings |
|---|---|---|---|---|
| clean CV | 500 | 3.0 / 98.8% / 92.6% | 12.9 / 29.0% / 40.2% | 11.5 / 54.0% / 59.6% |
| messy CV | 100 | 3.0 / 99.0% / 91.0% | 12.7 / 34.0% / 55.0% | 11.4 / 55.0% / 57.0% |
| junior | 240 | 3.2 / 98.8% / 91.2% | 13.8 / 28.7% / 46.7% | 12.0 / 52.1% / 55.8% |
| mid | 215 | 2.9 / 99.1% / 92.6% | 11.9 / 30.2% / 38.1% | 11.6 / 53.0% / 58.1% |
| senior | 145 | 2.7 / 98.6% / 93.8% | 12.3 / 31.0% / 42.8% | 10.4 / 59.3% / 66.2% |

By CV field, the trained model's mean error is between 2.6 (Mobile) and 3.4 (Backend), and its fit
agreement is between 90% and 94%. Messy CVs are not harder for it. The full tables are in
`data/eval/eval_report.md`.

## Fairness

The same check as in step 8. "German" = background german or german_heritage (40 CVs, 200 pairs),
"international" = international_in_germany or international_abroad (80 CVs, 400 pairs). The gap
is the German minus the international score, in points:

- **same skill-match band**: compared within each band of the rule-based skill match (step 7),
  weighted by the size of the band;
- **jobs without German required** (207 pairs): the same, only for jobs where German is "not
  mentioned" or "a plus";
- **alike pairs**: compared within groups alike in skill-match band, years, field relation, career
  change, level gap and the AI-generated labels' German and English results. The groups are the same for every
  system.

| system | gap, same skill-match band | gap, jobs without German required | gap, alike pairs (pairs) |
|---|---|---|---|
| AI-generated labels | +2.0 | +1.1 | −1.5 (336) |
| **trained** | **+1.8** | **+2.1** | **−1.0** (336) |
| base | −0.2 | +1.8 | −0.8 (192) |
| embeddings | +0.3 | +1.6 | +0.0 (336) |

The trained model's gaps are close to the AI-generated labels' gaps, within about 1 point. It follows the
small gaps in the annotations but does not make them bigger. With only 120 CVs in the test set, a
difference of 1 point is noise. For comparison, the AI-generated labels on all 6,000 pairs (step 8):
+2.3, +0.9 and +0.9. The base
model is rated only on its usable answers, which is why it has fewer alike pairs.

## Checks

- **Same prompt**: trained and base got exactly the same prompt text for all 600 pairs (compared
  by SHA-256). Every prompt ends with the empty thinking block
  `<|im_start|>assistant\n<think>\n\n</think>\n\n`.
- **Merge**: 738 weights, the same as the base. A trained layer
  (`layers.0.mlp.down_proj`) changed by up to 0.0016; the embedding layer (not trained) is
  unchanged. vLLM loads it as `Qwen3_5ForConditionalGeneration`; the image part is switched off
  (`limit_mm_per_prompt` 0).
- **Merged model = adapter**: on the 20 test lines of the step-10 quick test (adapter in Unsloth,
  not merged), the merged model in vLLM gives word-for-word the same answer 12 times. The scores
  differ by 0.2 points on average, at most 2. vLLM and Unsloth round a little differently in
  bfloat16, so a greedy answer can take another word.
- **Length**: trained answers have 181 tokens on average (max 274); none was cut at 512.
- vLLM warns `Attempted to load weight ... linear_attn.norm.weight with dtype torch.float32` for both
  the base and the merged model: the original checkpoint stores these norms in float32. It is
  harmless.

## Try run (2026-12-15)

20 pairs, about $0.40 (the merge included). Everything worked on the first try. The trained model
had a mean error of 3.5 and the same fit for 18 of 20 pairs. The estimate for 600 was about 15
minutes of GPU time and at most $0.61. The real full run took about 11 GPU minutes (5–6 minutes of
wall time, since the systems run in parallel) and cost about $0.43.

## Time and cost (full run)

| function | time | cost (estimate) |
|---|---|---|
| merge | skipped (already done in the try run) | $0.00 |
| trained | 4 min 18 s (of which 3 min 8 s loading) | $0.16 |
| base | 5 min 19 s (of which 3 min 51 s loading) | $0.20 |
| embeddings | 1 min 49 s | $0.07 |
| **all** | | **$0.43** |

Step 11 in total: about $0.83. Most of the time is loading: vLLM loads the model, compiles it and
records CUDA graphs. Answering all 600 pairs takes under a minute.

## For the app

- Use the merged model in `cv-job-models:/qwen35-4b-cv-merged/` with vLLM 0.35.0.
- Build the prompt exactly like here: the system message from `system_prompt.txt`, the user message
  `Today: <Month Year>\n\nCV:\n<cv>\n\nJob:\n<title>\n<description>`, then the chat template with
  `enable_thinking=False`.
- Greedy decoding, `max_tokens` 512, stop at `<|im_end|>`.
- One answer takes about 1.4 s on an A100 when it is the only request. A fresh container needs
  about 3 minutes to load. A keep-warm container or a snapshot avoids that wait.

## Known limits

- **The AI-generated labels are the reference.** These numbers show how close a system is to these
  annotations, not to a panel of recruiters. Where a label is wrong, the trained model may learn it.
- **The test pairs are like the training pairs**: the same kind of synthetic CVs, the same job
  ads and the same prompt. Real CVs and new jobs can be harder.
- **Coarse scores**: the trained model uses only 40 different score values (the labels 80), almost
  all even. It never gives 39–41 or 69, 71: near a border it gives 38 or 42, or 68 or 72. Probably
  greedy decoding picks the most likely digit. The fit is still the same as the AI-generated labels in 92%
  of pairs, and nearly all misses are next to a border.
- **Fairness on 120 CVs**: the gaps are small and close to the AI-label reference, but the test set is too
  small to see a difference of 1–2 points.
- **Embeddings with a straight line** pull scores to the middle. Another mapping (by rank, or by
  bands) could find more good and bad pairs, but the cosine alone cannot see languages or years.
- **The base model is rated with the same short prompt.** A longer prompt with an example answer,
  or thinking on, would probably help it. That was not tested.
- **Skill names** are compared as text after a small clean-up. "Postgres" and "PostgreSQL" count as
  different, which costs all systems a little.
- **Times are for an A100 40GB.** Another GPU will be slower or faster.
