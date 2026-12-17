# Step 10: Train the small model (Modal or Kaggle)

| Way | File | GPU | Status |
|---|---|---|---|
| **Modal** (used) | `scripts/train_modal.py` | A100 40GB, bf16, 16-bit LoRA | **done** 2026-12-15: 2 epochs in 1 h 6 min, about $2.60 |
| Kaggle (kept as a fallback) | `notebooks/train_kaggle.ipynb` | T4, 4-bit | written, not run |

Both fine-tune `unsloth/Qwen3.5-4B` on the 5,400 training lines from step 9. The model learns to
answer in the same format as the AI-generated reference labels: JSON with score, fit, skills, languages and tip. At the end they
save the LoRA adapter (the small set of trained weights) and test it on 20 test lines. Both use the
same LoRA, epochs, learning rate, chat template and checks. The sections "Train only on the
answer", "LoRA on all linear layers", "Quick test" and "For the app" below apply to both.

## Modal (A100)

Modal runs the script on a rented A100 40GB GPU. The Mac only uploads the data, starts the run,
shows its log and downloads the result. A run is paid by the second.

### Once: set up Modal

1. Make an account at modal.com.
2. On the Mac, in the project folder: `.venv/bin/pip install -r requirements.txt` (installs
   `modal`).
3. Log in: `.venv/bin/modal setup`. A browser window opens; confirm there. This saves a token in
   `~/.modal.toml`.

### The runs

```bash
.venv/bin/modal run scripts/train_modal.py --mode try             # 1. try run: 20 steps + 3 test answers
.venv/bin/modal run --detach scripts/train_modal.py --mode full   # 2. full run: 2 epochs + 20 test answers
.venv/bin/modal run scripts/train_modal.py --mode download        # 3. results to data/model/
.venv/bin/modal run scripts/train_modal.py --mode status          #    status of the full run, at any time
```

1. **Try run** (about 10–15 minutes, well under $1). It checks everything end to end: install,
   data, model, masking, checkpoint saving, adapter, test. It measures the real time per step.
   At the end it prints `Full run estimate: ... steps × ... s = ..., about $...`. **Then stop and
   decide**: the full run only starts with an explicit OK.
2. **Full run.** `--detach` keeps it running if the Mac sleeps or the terminal closes. The log
   is on modal.com (Apps → `cv-job-train`) and in the terminal while it is open. When the run
   ends and the terminal is still connected, it downloads the results itself.
3. **Download** if the terminal was closed: `--mode download` copies `lora_adapter.zip`,
   `quick_test.jsonl` and `status.json` of the full run to `data/model/`.

The very first run builds the software image (about a minute, once).

**Modal needs a payment method for A100 functions** (modal.com → Settings → Billing), also within
the free credits. Without it the run stops at once with "Please add a payment method to use
A100-40GB GPU functions."

### Safety: time and cost

| Rule | Value |
|---|---|
| Hard timeout of a run | **5 hours**: Modal stops the run, whatever happens |
| Training stops itself | after **4.5 hours** (try run: 40 minutes), saves a checkpoint, then still saves the adapter, tests and zips |
| Price (modal.com/pricing, 2026-12-15) | A100 40GB $0.000608/s = **$2.19/hour**; CPU and memory on top, by use: about $0.05/hour per core, $0.008/hour per GiB |
| Most a run can cost | 5 h × $2.19 = **$10.94 for the GPU**, plus about $0.50–1 for CPU and memory |
| Shown while it runs | every progress line starts with the time used and the cost so far: `[1h 12m \| $2.80] step 520/1350 ...`, and ends with the estimated total |

The cost in the log is an estimate: the GPU price plus 1 CPU core and the peak memory of the
training process. The exact amount is on modal.com under Usage.

If the full run needs more than 4.5 hours, it stops in time and saves a checkpoint. The next
`--mode full` continues from it (`Continuing from .../checkpoint-...`), again with its own 5-hour
limit. Do not change any setting in between: the script refuses a checkpoint of other settings.

### Where things are

| Place | Content |
|---|---|
| Volume `cv-job-data` | the data: `train.jsonl`, `test.jsonl`, `train_ids.txt`, `test_ids.txt`, `system_prompt.txt`. Uploaded again at the start of every run; the run checks that the files on the Volume are byte for byte the files on the Mac (SHA-256) |
| Volume `cv-job-runs` | `try/` (cleared at each try run) and `full/`: `checkpoints/` (last 2, every 30 minutes), `lora_adapter/`, `lora_adapter.zip`, `quick_test.jsonl`, `status.json` |
| Volume `cv-job-hf-cache` | the downloaded model (about 9 GB), so later runs do not load it again |
| `data/model/` (Mac) | `lora_adapter.zip`, `quick_test.jsonl`, `status.json` of the full run; `modal_try.json` / `modal_full.json`: the summary each run returns |

Volumes cost $0.09 per GiB per month after the first free TiB, so nothing here.

### Differences to the Kaggle notebook

| | Kaggle notebook | Modal script |
|---|---|---|
| GPU | T4 (16 GB, no bfloat16) | A100 40GB |
| Model | 4-bit (QLoRA) | **16-bit LoRA, bfloat16**, as Unsloth recommends for Qwen3.5 |
| Versions | transformers 5.2.0, trl 0.22.2 (Unsloth's Kaggle pins) | unsloth 2026.12.9, transformers 5.18.0, trl 1.19.0 (the newest that Unsloth allows) |
| Fast kernels | not installed | `flash-linear-attention` 0.6.1 (see below) |
| Time limit | 11 of 12 hours | 4.5 of 5 hours |
| Same | LoRA r=16 / alpha 16 on all linear layers, 2 epochs, 1 × 8 examples per step, learning rate 2e-4, warmup 5%, seed 3407, max length 4,096, chat template with thinking off, the checks (data, masking, no cut examples, NaN stop), checkpoints every 30 minutes, the quick test | |

**Fast kernels.** 24 of the 32 layers of Qwen3.5-4B are linear-attention layers (Gated DeltaNet).
Without the package `flash-linear-attention`, transformers runs them with a reference PyTorch
version that it calls "correct but much slower". The image installs it. It needs transformers 5.6.2
or newer, which is why the Modal script uses newer versions than the notebook. `unsloth
install-kernels` is not used: in the first build it found no prebuilt `causal-conv1d`, `flash-attn`
or `mamba-ssm` for torch 2.14.1 + CUDA 13.0, and only swapped xformers 0.0.36 for 0.0.35. Without
`causal-conv1d`, the short convolution in the linear-attention layers runs as a normal PyTorch
convolution. The run prints which kernels are installed. If transformers still falls back to a
slow kernel, it lists the warnings in the summary (`kernel_fallbacks`).

**Batch.** One example at a time with 8 added up per step, as in the notebook. The A100 has room for
more, but larger batches pad the shorter examples and need more memory for the long ones. If the
try run is slow, raising `BATCH_SIZE` (and lowering `GRAD_ACCUM`, so 8 per step stays) is the first
thing to test.

### Try run (2026-12-15)

`--mode try`: 20 steps (160 examples) and 3 test answers. **11 minutes, about $0.43**, plus a few
cents for building the image. Summary: `data/model/modal_try.json`.

| | Result |
|---|---|
| Versions | unsloth 2026.12.9, transformers 5.18.0, trl 1.19.0, peft 0.22.0, torch 2.14.1 + CUDA 13.0 |
| Kernels | `flash-linear-attention`: yes. `causal-conv1d`: no, PyTorch fallback (`causal_conv1d_fn` in training, `causal_conv1d_update` in the test). flash-attn: no. xformers: yes |
| LoRA | on 12 layer types: `q_proj`, `k_proj`, `v_proj`, `o_proj`, `gate_proj`, `up_proj`, `down_proj` and the linear-attention parts `in_proj_qkv`, `in_proj_z`, `in_proj_a`, `in_proj_b`, `out_proj`. 32,464,896 trainable parameters (0.71% of 4.57 B). Left out: the image part (`qkv`, `proj`, `linear_fc1`, `linear_fc2`) and `lm_head` |
| Masking | OK: the trained part starts after `<\|im_start\|>assistant\n<think>\n\n</think>\n\n` and is exactly the answer + `<\|im_end\|>` |
| Length | median 1,601 tokens, max 3,113 (limit 4,096): nothing cut |
| Setup | 5 minutes: model download + load (about 1 minute, 9.1 GB GPU memory), texts, tokenizing, masking |
| First step | about 4 minutes (Unsloth compiles each layer and the kernels once) |
| **Speed** | **2.19 s per step** (8 examples) after the first step |
| Memory | GPU at most 23.1 of 40 GB; RAM at most 13.6 GiB. Unsloth kept the activations of 31 of 32 layers instead of recomputing them (19.4 GB budget), which makes it faster |
| Loss | 1.50 (step 2) → 0.75 (step 20) |
| Checkpoints | at step 10 and 20, on the Volume |
| Quick test | 3 of 3 valid JSON, keys in order; same fit 2 of 3; score difference 3, 19, 20. After 160 examples this only shows that the format works. 15 s per answer on average (the first 34 s, then 8 and 3) |

Unsloth turned on "padding-free" batching by itself. With 1 example per step this changes nothing.

**Bug found and fixed:** the run itself finished, but the Mac could not read the summary that it
returned. `torch.__version__` is a torch type, and the Mac has no torch. `train()` now returns
plain JSON. The summary was read from the Volume (`try/status.json`) instead.

**Estimate for the full run:** 1,350 steps × 2.19 s = 49 minutes of training. With the setup (5
minutes), the first step (4 minutes), the 20 test answers and saving, about **1 hour 5 minutes and
$2.50–2.70**. One run, far below the 4.5-hour stop and the $11 limit.

### Full run (2026-12-15)

`--mode full`, started with `--detach` at 20:28, finished at 21:35. **1 hour 6 minutes, about
$2.60** (estimate; the exact amount is on modal.com under Usage). Summary:
`data/model/modal_full.json`.

| | Result |
|---|---|
| Steps | 1,350 of 1,350 (2 epochs), status `finished`, no error, no NaN |
| Time | setup 6 minutes, training 58 minutes (2.29 s per step after the first), test + save + zip 2 minutes |
| Checkpoints | at step 602 (30 minutes) and 1,350, on the Volume (`full/checkpoints/`) |
| Memory | GPU at most 25.3 of 40 GB, RAM at most 13.5 GiB |
| Kernels | as in the try run: `flash-linear-attention` yes, `causal-conv1d` PyTorch fallback |

**Loss** (mean of the logged values, every 10 steps):

| Steps | Loss |
|---|---|
| 10–100 (start) | 0.78 |
| 576–675 (end of epoch 1) | 0.43 |
| 1,251–1,350 (end of epoch 2) | 0.32 |

The loss per 10 steps is in `log_history.json` in the zip.

**Quick test** (20 test lines, the same 20 as the notebook would pick: seed 3407, greedy):

| | Result |
|---|---|
| Valid JSON | **20 of 20**, all keys in the reference-label order |
| Same fit as the reference label | **18 of 20**. The 2 others: label 42 (medium), model 38 (bad), both 4 points apart, close to the line at 40 |
| Score difference to the reference label | mean **3.4**, median 3, max 11; within 5 points: 17 of 20, within 10: 19 of 20 |
| Time per answer | about 3 s (the first 47 s: compiling) |

A first look only: 20 lines are too few to judge the model. The full test on all 600 test lines,
with the fairness check, is the next step.

**Downloaded to `data/model/`:** `lora_adapter.zip` (124 MB), `quick_test.jsonl`, `status.json`.
The zip holds `adapter_model.safetensors` (130 MB, LoRA r=16 / alpha 16 on the 12 layer types of
the language model), `adapter_config.json` (base model `unsloth/Qwen3.5-4B`), the tokenizer with
its chat template, `system_prompt.txt`, `training_info.json` (settings, versions, results),
`log_history.json` and `quick_test.jsonl`. The adapter, the checkpoints and the zip also stay on the
Volume `cv-job-runs` under `full/`.

Nothing was uploaded to Hugging Face.

## Kaggle (T4)

The Kaggle notebook is kept as a fallback. It was not run.

**Status: written, not run yet.** Nothing was run on the Mac. The first run on Kaggle is the test.
Start with the short try run (step 4 of the guide).

## Guide: run it on Kaggle

### Once: your account

1. Sign in at kaggle.com.
2. Verify your phone number (your profile picture → **Settings** → **Phone verification**). Kaggle
   gives GPUs and internet only to verified accounts.

### 1. Upload the data

1. On kaggle.com click **Create** (the **+** at the top left) → **New Dataset**.
2. Drag `data/train/kaggle_training_data.zip` into the window. Kaggle unpacks it.
3. Give it a title, for example `cv-job-training-data`.
4. Leave it **Private**. Click **Create**.
5. Wait until the page shows `train.jsonl`, `test.jsonl` and `system_prompt.txt`.

### 2. Open the notebook

1. Click **Create** → **New Notebook**.
2. In the notebook menu: **File** → **Import Notebook** → choose `notebooks/train_kaggle.ipynb` →
   **Import**.

### 3. Settings

In the panel on the right (open it with the small arrow at the right edge if it is closed):

1. **Input** → **+ Add Input** → **Your Work** → **Datasets** → click the **+** next to your
   dataset.
2. **Session options** → **Accelerator** → **GPU T4 x2**. Not P100: Unsloth does not work on it.
3. **Session options** → **Internet** → **On**.

### 4. First: a short try run (about 30 minutes)

This checks that everything works and measures the speed, before a long run.

1. In the first code cell change `TRY_RUN = False` to `TRY_RUN = True`.
2. Click **Run All** at the top. Keep the browser tab open.
3. Wait until the last cell prints `The try run worked.` The install takes 5–10 minutes.
4. Look at the progress lines: one says `a full run would take ...`. Note that time.
5. If a cell shows a red error instead: copy the error and send it to an AI assistant.
6. Set `TRY_RUN = False` again. Click **Stop session** (the square button at the top) to save
   GPU time.

### 5. The full run: "Save Version"

1. Click **Save Version** (top right).
2. Choose **Save & Run All (Commit)**. Click **Save**.
3. You can close the browser now. The run goes on by itself for up to 11 hours.

### 6. Watch the progress (optional)

1. Open the notebook and click the version number next to **Save Version**, or **View Active
   Events** at the bottom left. Open the running version.
2. The log shows a line every 10 steps:
   `[2h 10m] step 240/1350 (17.8%) | epoch 0.36 | loss 0.4120 | lr 1.9e-04 | 31 s/step | training left 9h 34m | session left 8h 50m | this session ends near step 1265`

### 7. Download the result

1. When the run is done, open that version and go to the **Output** tab.
2. Download `lora_adapter.zip`. That is the trained adapter.
3. The end of the log says whether training is finished, and shows the quick test.

### 8. If it stopped before the end

If the log ends with `Not finished yet: step ... of 1350`, start another session:

1. Open the notebook → **Edit**.
2. **+ Add Input** → **Your Work** → **Notebooks** → click the **+** next to this notebook. This
   adds the output of its newest version, with the checkpoints.
3. Click **Save Version** → **Save & Run All (Commit)** again. The notebook finds the newest
   checkpoint and continues from there (the log says `Continuing from ...`).
4. Repeat until the log says `Training is finished.`

Do not change any settings between sessions. The notebook stops with an error if the checkpoint
belongs to other settings.

## What the notebook does

| Part | What it does |
|---|---|
| 1. Settings | all settings in one cell; checks the GPU and stops at once on a P100 or without a GPU |
| 2. Install | Unsloth with transformers 5.2.0 and trl 0.22.2 (the versions of Unsloth's own Qwen3.5 notebook), then prints the versions |
| 3. Data | finds `train.jsonl`, `test.jsonl`, `system_prompt.txt` under `/kaggle/input`; checks 5,400 + 600 lines and the same system message |
| 4. Model | `unsloth/Qwen3.5-4B` in 4-bit |
| 5. LoRA | r=16 on every linear layer of the language model |
| 6. Chat template | builds each training text, thinking off |
| 7. Progress | prints progress, saves checkpoints, stops before the time limit |
| 8. Trainer | trains only on the answer; checks this, and that no example is cut |
| 9. Continue? | looks for a checkpoint from an earlier session |
| 10. Train | 2 epochs |
| 11. Save | the LoRA adapter to `/kaggle/working/lora_adapter` |
| 12. Quick test | 20 test lines: valid JSON? score close to the AI-generated labels? |
| 13. Zip | `lora_adapter.zip` and a summary |

## Settings

| Setting | Value | Why |
|---|---|---|
| Model | `unsloth/Qwen3.5-4B`, 4-bit | the user's choice (see "4-bit" below) |
| Max length | 4,096 tokens | the longest example has 3,114 (step 9), so nothing is cut |
| LoRA | r=16, alpha=16, dropout 0, all linear layers | Unsloth's defaults for Qwen3.5 |
| Epochs | 2 | 1,350 steps |
| Batch | 1 example × 8 (gradient accumulation) = 8 per step | small: a T4 has 16 GB, and the examples are long |
| Learning rate | 2e-4, linear, 5% warmup (68 steps) | the usual LoRA rate |
| Optimizer | AdamW 8-bit, weight decay 0.01 | as in Unsloth's notebooks |
| Precision | Unsloth chooses | a T4 has no bfloat16. Unsloth's notes say Qwen3.5 gives NaN in pure float16, so on a T4 Unsloth trains it in float32 |
| Seed | 3407 | the same data order in every session |
| Checkpoint | every 30 minutes, the last 2 kept | |
| Stop | 11 hours after the first cell | the save, the test and the zip need well under 1 hour of the 12 |

### Train only on the answer

Each training text is what the app will send, followed by the corresponding AI-generated label:

```
<|im_start|>system
You compare a CV with a job ad. ...<|im_end|>
<|im_start|>user
Today: December 2026

CV:
...<|im_end|>
<|im_start|>assistant
<think>

</think>

{"score":44,"fit":"medium",...}<|im_end|>
```

The part up to and including the empty thinking block is built with
`apply_chat_template(system + user, add_generation_prompt=True, enable_thinking=False)`, exactly as
in the app. Unsloth's `train_on_responses_only` hides everything before the answer from the
loss: the model learns only the JSON and the `<|im_end|>` that ends it. Before training, the
notebook decodes the trained tokens of three examples. It stops if they are anything other than the
answer and the end marker. It also checks that no example is cut.

### LoRA on all linear layers

Qwen3.5 is not a plain transformer. Three of every four layers use linear attention (Gated DeltaNet),
and their parts have other names than `q_proj`, `k_proj`, ... Unsloth's guide lists only the
usual names. So the notebook finds every linear layer of the language model when it runs and
prints the list. It leaves out the image part, the extra prediction head (`mtp`) and the output
layer.

### Checkpoints and the 12-hour limit

- Every 30 minutes the notebook saves a checkpoint to `/kaggle/working/checkpoints`: the adapter,
  the optimizer, the learning rate schedule and the position in the data. The last 2 are kept.
- 11 hours after the first cell it saves a checkpoint and stops training. The rest of the
  notebook still runs: adapter, quick test and zip. So the version ends normally and Kaggle keeps
  its output.
- The next session (guide, step 8) finds the newest checkpoint in its inputs, copies it to
  `/kaggle/working` and continues with the same steps, data order and schedule. The number of steps
  is fixed (`max_steps` = 1,350), so a checkpoint of other settings is refused.
- If the loss becomes NaN, training stops at once and nothing more is saved.

## Output (`/kaggle/working`)

| File | Content |
|---|---|
| `lora_adapter.zip` | **the result to download**: the folder below, zipped |
| `lora_adapter/` | `adapter_model.safetensors`, `adapter_config.json`, the tokenizer, `system_prompt.txt`, `training_info.json` (settings, status, versions, quick test), `log_history.json` (loss per 10 steps), `quick_test.jsonl` |
| `checkpoints/` | the last 2 checkpoints, to continue in a new session |
| `status.json` | the same as `training_info.json`: `finished`, `stopped for time`, `try run finished`, `nan` or `error` |
| `quick_test.jsonl` | the 20 test answers with the reference label's score |

Nothing is uploaded to Hugging Face.

## Quick test

After training, the model answers 20 test lines: random, with a fixed seed, so every run picks the
same 20. It uses greedy decoding with at most 512 new tokens; the longest reference label has 328.
It prints, for each line and in total:

- **valid JSON**, and whether the keys are in the reference-label order;
- **score difference** to the AI-generated labels: mean, median, max, how many within 5 and 10 points;
- **same fit** (good / medium / bad) as the AI-generated labels.

This is a first look. The full test on all 600 lines, with the fairness check, is a later step.

## For the app

The app must build the prompt exactly as in training:
`apply_chat_template([system, user], add_generation_prompt=True, enable_thinking=False)`, with the
system message from `system_prompt.txt` (also in the adapter folder) and the user message of step 9
(the real month after "Today:"). Without `enable_thinking=False`, Qwen3.5 starts thinking first and
the answer will not match the training.

## Things to know before the full run

- **Speed is not known yet.** Unsloth's notes say a T4 is slow for Qwen3.5: no bfloat16, so Unsloth
  trains in float32. In its own Qwen3.5-4B example, 60 steps took about 2 hours on a free T4. My
  rough guess for 1,350 steps of ~1,600 tokens is 15–35 hours, so **2–3 sessions** of 11 hours. The
  try run prints the real number (`a full run would take ...`).
- **Kaggle's weekly GPU quota** (usually about 30 hours, shown in the notebook editor) may not
  cover all of it in one week. If the try run says much more than 30 hours, decide *before* the
  full run: for example `EPOCHS = 1`. A run that has started must keep its settings.
- **4-bit.** Unsloth's Qwen3.5 guide advises against 4-bit (QLoRA) training for Qwen3.5: the
  4-bit weights differ more than usual from the 16-bit ones. The notebook uses 4-bit as decided; it
  needs the least GPU memory, and the examples are long. If the quick test is poor, the first thing
  to try is `LOAD_IN_4BIT = False` (16-bit LoRA; Unsloth's own Qwen3.5 example runs that on a T4,
  but with shorter examples).
- **P100 does not work.** Unsloth needs a GPU with compute capability 7.0 or more (T4: 7.5,
  P100: 6.0). The first cell stops on a P100.
- **Versions are pinned** (transformers 5.2.0, trl 0.22.2), but `unsloth` itself is the newest. A
  new Unsloth release could need other versions. The version cell then stops, or a later cell fails.
  Send that error to an AI assistant.

## Known limits

- **Not run yet.** The code follows Unsloth's notebooks, but a few parts could not be checked
  without a Kaggle GPU: how Unsloth loads Qwen3.5 in 4-bit with `FastLanguageModel`, the
  linear-attention layer names, and the speed. The notebook checks these points as it runs and
  stops with a clear message where it can.
- **The quick test is small.** 20 lines show whether the format works and roughly how close the
  scores are, not how good the model is.
- **The adapter is trained on the 4-bit model.** It works best with the same 4-bit base model.
  Whether a 16-bit or GGUF version for the app gives the same answers is a check for a later step.
