#!/usr/bin/env python3
"""Fine-tune Qwen3.5-4B with LoRA on Modal (A100 40GB, bf16, 16-bit LoRA): the Modal version of
notebooks/train_kaggle.ipynb, with the same LoRA, epochs, learning rate and checks.

Reads   data/train/train.jsonl, test.jsonl, train_ids.txt, test_ids.txt   (step 9)
        config/system_prompt.txt
        → uploaded to the Modal Volume "cv-job-data" at the start of every run
Writes  Modal Volume "cv-job-runs":  try/ (try run, cleared at each try run) and full/ (full run):
            checkpoints/  lora_adapter/  lora_adapter.zip  quick_test.jsonl  status.json
        Modal Volume "cv-job-hf-cache": the downloaded model, so the next run does not load it again
        data/model/  (on the Mac): lora_adapter.zip, quick_test.jsonl, status.json (--mode download)
        data/model/modal_try.json, modal_full.json: the summary that a run returns

    .venv/bin/modal run scripts/train_modal.py --mode try             # 20 steps + 3 test answers
    .venv/bin/modal run --detach scripts/train_modal.py --mode full   # 2 epochs + 20 test answers
    .venv/bin/modal run scripts/train_modal.py --mode download        # full/ results to data/model/
    .venv/bin/modal run scripts/train_modal.py --mode status          # status.json of the full run

Safety: every run has a hard timeout of 5 hours (A100 40GB: about $11). Training saves and stops
by itself after 4.5 hours (the try run after 40 minutes), so the adapter, the test and the zip still
fit. A full run that stops early continues from its last checkpoint with the next --mode full.
Rules and results: doc/10_training.md.
"""

import hashlib
import json
import time
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parent.parent
LOCAL_FILES = {
    "train.jsonl": ROOT / "data" / "train" / "train.jsonl",
    "test.jsonl": ROOT / "data" / "train" / "test.jsonl",
    "train_ids.txt": ROOT / "data" / "train" / "train_ids.txt",
    "test_ids.txt": ROOT / "data" / "train" / "test_ids.txt",
    "system_prompt.txt": ROOT / "config" / "system_prompt.txt",
}
CHECKED_FILES = ("train.jsonl", "test.jsonl", "system_prompt.txt")
MODEL_DIR = ROOT / "data" / "model"
DOWNLOADS = ("lora_adapter.zip", "quick_test.jsonl", "status.json")

# ---------------------------------------------------------------- settings (as in the notebook)
MODEL_NAME = "unsloth/Qwen3.5-4B"
MAX_SEQ_LENGTH = 4096       # the longest example has 3,114 tokens (doc/09)
LORA_R = 16
LORA_ALPHA = 16
EPOCHS = 2
BATCH_SIZE = 1              # examples on the GPU at once
GRAD_ACCUM = 8              # 8 examples per update ("step"): 675 steps per epoch
LEARNING_RATE = 2e-4
WARMUP_SHARE = 0.05
SEED = 3407
TRY_STEPS = 20
TEST_EXAMPLES = {"try": 3, "full": 20}
MAX_NEW_TOKENS = 512        # the longest teacher answer has 328 tokens
CHECKPOINT_EVERY_MIN = 30
END = "<|im_end|>"

# ---------------------------------------------------------------- Modal, time and cost
GPU = "A100-40GB"
TIMEOUT_H = 5.0                               # hard limit of a run: Modal stops it
STOP_TRAINING_AFTER_H = {"try": 40 / 60, "full": 4.5}   # then save and stop by itself
# USD per second (modal.com/pricing, 2026-12-15). CPU and memory are billed by use on top of the
# GPU; the estimate counts 1 core and the peak memory of the training process.
PRICE_GPU_S = 0.000608
PRICE_CPU_CORE_S = 0.0000131
PRICE_MEM_GIB_S = 0.00000222

data_vol = modal.Volume.from_name("cv-job-data", create_if_missing=True)
runs_vol = modal.Volume.from_name("cv-job-runs", create_if_missing=True)
hf_vol = modal.Volume.from_name("cv-job-hf-cache", create_if_missing=True)

# Versions: the newest Unsloth and the newest transformers / trl it allows. flash-linear-attention
# gives the fast kernels for the 24 linear-attention layers of Qwen3.5 (without it transformers
# uses a much slower PyTorch version); it needs transformers >= 5.6.2. `unsloth install-kernels`
# is not used: for torch 2.14.1 + CUDA 13.0 it found no prebuilt causal-conv1d / flash-attn wheels
# and only replaced xformers 0.0.36 with 0.0.35 (first build, 2026-12-15). Without causal-conv1d,
# the short convolution of the linear-attention layers runs as a normal PyTorch conv.
image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("git")
    .uv_pip_install(
        "unsloth==2026.12.9",
        "unsloth_zoo==2026.12.7",
        "transformers==5.18.0",
        "trl==1.19.0",
        "flash-linear-attention==0.6.1",
    )
    .env({"HF_HOME": "/hf-cache", "TOKENIZERS_PARALLELISM": "false"})
)

app = modal.App("cv-job-train", image=image)


# ---------------------------------------------------------------- helpers (Mac and Modal)

def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def hms(seconds):
    seconds = max(0, int(seconds))
    return f"{seconds // 3600}h {seconds % 3600 // 60:02d}m"


def peak_memory_gib():
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 ** 2   # Linux: KiB


def price_per_second():
    return PRICE_GPU_S + PRICE_CPU_CORE_S + PRICE_MEM_GIB_S * max(1.0, peak_memory_gib())


# ---------------------------------------------------------------- training (runs on Modal)

@app.function(gpu=GPU, timeout=int(TIMEOUT_H * 3600),
              volumes={"/data": data_vol, "/runs": runs_vol, "/hf-cache": hf_vol})
def train(mode: str, data_sha: dict) -> dict:
    # plain JSON types only: torch.__version__ is a torch type, which the Mac (no torch) cannot unpickle
    return json.loads(json.dumps(run_training(mode, data_sha), default=str))


def run_training(mode, data_sha):
    start = time.time()
    try_run = mode == "try"
    run_dir = Path("/runs") / mode
    stop_after_s = STOP_TRAINING_AFTER_H[mode] * 3600

    import importlib.util
    import logging
    import os
    import random
    import shutil
    import statistics
    import traceback

    def elapsed():
        return time.time() - start

    def cost(seconds=None):
        return (elapsed() if seconds is None else seconds) * price_per_second()

    if try_run and run_dir.exists():
        shutil.rmtree(run_dir)                  # a try run always starts from zero
    run_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_dir = run_dir / "checkpoints"
    adapter_dir = run_dir / "lora_adapter"

    # The uploaded data must be the data on the Mac
    for name in CHECKED_FILES:
        if sha256(f"/data/{name}") != data_sha[name]:
            raise RuntimeError(f"/data/{name} on the Volume differs from the file on the Mac")

    # Count the "falling back to its reference PyTorch implementation" warnings (slow kernels)
    fallbacks = []

    class FallbackLog(logging.Handler):
        def emit(self, record):
            message = record.getMessage()
            if "falling back" in message and message not in fallbacks:
                fallbacks.append(message)

    logging.getLogger("transformers").addHandler(FallbackLog())

    import unsloth                      # first: Unsloth changes transformers and trl when it is imported
    from unsloth import FastLanguageModel, is_bfloat16_supported
    from unsloth.chat_templates import train_on_responses_only

    import peft
    import torch
    import transformers
    import trl
    from datasets import Dataset
    from transformers.trainer_callback import PrinterCallback, TrainerCallback
    from trl import SFTConfig, SFTTrainer

    versions = {"unsloth": getattr(unsloth, "__version__", "?"), "transformers": transformers.__version__,
                "trl": trl.__version__, "peft": peft.__version__, "torch": torch.__version__}
    kernels = {name: importlib.util.find_spec(name) is not None
               for name in ("fla", "causal_conv1d", "flash_attn", "xformers")}
    gpu_name = torch.cuda.get_device_name(0)
    print(f"Mode: {mode} | GPU: {gpu_name}, bfloat16: {is_bfloat16_supported()}")
    print("Versions:", versions)
    print("Kernels installed:", kernels)
    if not is_bfloat16_supported():
        raise RuntimeError("This GPU has no bfloat16")

    # ------------------------------------------------------------ data
    def read_jsonl(path):
        with open(path, encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    system_prompt = Path("/data/system_prompt.txt").read_text(encoding="utf-8")
    train_rows = read_jsonl("/data/train.jsonl")
    test_rows = read_jsonl("/data/test.jsonl")
    for name, rows, expected in (("train", train_rows, 5400), ("test", test_rows, 600)):
        if len(rows) != expected:
            raise RuntimeError(f"{name}.jsonl has {len(rows)} lines, expected {expected}")
        for n, row in enumerate(rows, 1):
            roles = [m["role"] for m in row["messages"]]
            if roles != ["system", "user", "assistant"] or row["messages"][0]["content"] != system_prompt:
                raise RuntimeError(f"{name}.jsonl line {n}: not system + user + assistant with the system prompt")
    print(f"Data: {len(train_rows):,} train lines, {len(test_rows):,} test lines")

    # ------------------------------------------------------------ model: 16-bit, LoRA on all linear layers
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=MODEL_NAME,
        max_seq_length=MAX_SEQ_LENGTH,
        dtype=None,                 # bfloat16 on an A100
        load_in_4bit=False,
        load_in_16bit=True,
        full_finetuning=False,
    )
    hf_vol.commit()                 # keep the downloaded model for the next run
    text_tokenizer = getattr(tokenizer, "tokenizer", tokenizer)   # a processor holds the text tokenizer
    print(f"Model loaded after {hms(elapsed())}: {type(model).__name__}, GPU memory "
          f"{torch.cuda.memory_reserved() / 1e9:.1f} GB")

    lora_names, left_out = set(), set()
    for name, module in model.named_modules():
        if isinstance(module, torch.nn.Linear):
            leaf = name.rsplit(".", 1)[-1]
            if any(part in name for part in ("visual", "vision", "mtp", "lm_head")):
                left_out.add(leaf)
            else:
                lora_names.add(leaf)
    target_modules = sorted(lora_names)
    print("LoRA on:", target_modules)
    print("Not on (image part, mtp, lm_head):", sorted(left_out - lora_names) or "-")
    if not {"gate_proj", "up_proj", "down_proj"} <= lora_names:
        print("WARNING: the usual layer names were not found. Check the list above.")

    model = FastLanguageModel.get_peft_model(
        model, r=LORA_R, target_modules=target_modules, lora_alpha=LORA_ALPHA, lora_dropout=0,
        bias="none", use_gradient_checkpointing="unsloth", random_state=SEED, use_rslora=False,
        loftq_config=None, max_seq_length=MAX_SEQ_LENGTH,
    )
    model.print_trainable_parameters()

    # ------------------------------------------------------------ chat template, thinking off
    def prompt_text(messages):
        """System + user as the app sends them: chat template, thinking off, ready for the answer."""
        return text_tokenizer.apply_chat_template(messages[:2], tokenize=False, add_generation_prompt=True,
                                                  enable_thinking=False)

    def train_text(messages):
        return prompt_text(messages) + messages[2]["content"] + END

    prompt = prompt_text(train_rows[0]["messages"])
    if "<|im_start|>assistant\n" not in prompt:
        raise RuntimeError("The chat template does not look like Qwen's: " + repr(prompt[-200:]))
    response_part = prompt[prompt.rindex("<|im_start|>assistant\n"):]
    print("The prompt ends with:", repr(prompt[-80:]))
    train_texts = [train_text(row["messages"]) for row in train_rows]
    train_ds = Dataset.from_dict({"text": train_texts})

    # ------------------------------------------------------------ progress, checkpoints, time limit
    steps_per_epoch = -(-len(train_ds) // (BATCH_SIZE * GRAD_ACCUM))
    full_steps = steps_per_epoch * EPOCHS
    total_steps = TRY_STEPS if try_run else full_steps
    warmup_steps = max(1, round(total_steps * WARMUP_SHARE))
    print(f"{steps_per_epoch} steps per epoch, {total_steps} steps in this run, warmup {warmup_steps} steps")

    class SessionCallback(TrainerCallback):
        def __init__(self):
            self.last_save = time.time()
            self.speed_from = None          # (time, step) after the first step
            self.stop_reason = None         # None, "time" or "nan"
            self.train_start = None
            self.per_step = None

        def on_train_begin(self, args, state, control, **kwargs):
            self.last_save = self.train_start = time.time()
            print(f"Training starts at step {state.global_step} of {state.max_steps} after {hms(elapsed())} "
                  f"(${cost():.2f} so far).", flush=True)

        def on_step_end(self, args, state, control, **kwargs):
            now = time.time()
            if self.speed_from is None:     # the first step compiles kernels: measure after it
                self.speed_from = (now, state.global_step)
            elif state.global_step > self.speed_from[1]:
                self.per_step = (now - self.speed_from[0]) / (state.global_step - self.speed_from[1])
            if elapsed() >= stop_after_s and state.global_step < state.max_steps:
                self.stop_reason = "time"
                control.should_save = True
                control.should_training_stop = True
                print(f"{hms(elapsed())} used: saving a checkpoint and stopping (limit of this run).", flush=True)
            elif (now - self.last_save >= CHECKPOINT_EVERY_MIN * 60 or state.global_step >= state.max_steps
                  or (try_run and state.global_step == 10)):
                control.should_save = True
            return control

        def on_save(self, args, state, control, **kwargs):
            runs_vol.commit()
            self.last_save = time.time()
            print(f"Checkpoint saved: step {state.global_step} of {state.max_steps}.", flush=True)

        def on_log(self, args, state, control, logs=None, **kwargs):
            if not logs or "loss" not in logs:
                return
            loss = float(logs["loss"])
            if loss != loss or loss in (float("inf"), float("-inf")):
                self.stop_reason = "nan"
                control.should_training_stop = True
                control.should_save = False
                print(f"Step {state.global_step}: the loss is {loss}. Training stopped.", flush=True)
                return control
            line = (f"[{hms(elapsed())} | ${cost():.2f}] step {state.global_step}/{state.max_steps} "
                    f"({100 * state.global_step / state.max_steps:.1f}%) | epoch {state.epoch:.2f} | "
                    f"loss {loss:.4f} | lr {logs.get('learning_rate', 0):.1e}")
            if self.per_step:
                left = (state.max_steps - state.global_step) * self.per_step
                line += f" | {self.per_step:.1f} s/step | training left {hms(left)}"
                if try_run:
                    line += f" | full run ≈ {hms(full_steps * self.per_step)}, ${cost(full_steps * self.per_step):.2f}"
                else:
                    line += f" | est. total ${cost(elapsed() + left):.2f}"
                    if elapsed() + left > stop_after_s:
                        line += f" | this run stops near step {state.global_step + int((stop_after_s - elapsed()) / self.per_step)}"
            print(line, flush=True)

    session = SessionCallback()

    # ------------------------------------------------------------ trainer: train only on the answer
    def make_trainer(part):
        trainer = SFTTrainer(
            model=model,
            processing_class=text_tokenizer,
            train_dataset=train_ds,
            eval_dataset=None,
            args=SFTConfig(
                output_dir=str(checkpoint_dir),
                dataset_text_field="text",
                max_length=MAX_SEQ_LENGTH,
                packing=False,
                dataset_num_proc=1,
                per_device_train_batch_size=BATCH_SIZE,
                gradient_accumulation_steps=GRAD_ACCUM,
                max_steps=total_steps,          # = 2 epochs; fixed, so a later run continues the same plan
                learning_rate=LEARNING_RATE,
                warmup_steps=warmup_steps,
                lr_scheduler_type="linear",
                optim="adamw_8bit",
                weight_decay=0.01,
                bf16=True,
                fp16=False,
                logging_steps=2 if try_run else 10,
                save_strategy="steps",
                save_steps=total_steps,         # the step rule saves at the end; SessionCallback every 30 min
                save_total_limit=2,
                seed=SEED,
                report_to="none",
                disable_tqdm=True,
            ),
        )
        trainer.remove_callback(PrinterCallback)
        trainer.add_callback(session)
        return train_on_responses_only(trainer, instruction_part="<|im_start|>user\n", response_part=part)

    def trained_part(trainer, i):
        item = trainer.train_dataset[i]
        return text_tokenizer.decode([t for t, label in zip(item["input_ids"], item["labels"]) if label != -100])

    def mask_problems(trainer):
        """The trained tokens must be exactly the answer and the end of the turn."""
        problems = []
        for i in sorted({0, len(train_rows) // 2, len(train_rows) - 1}):
            trained = trained_part(trainer, i)
            if trained.startswith("<think>"):
                trained = trained.split("</think>", 1)[-1].lstrip("\n")
            answer = train_rows[i]["messages"][2]["content"]
            rest = trained[len(answer):] if trained.startswith(answer) else None
            if rest is None or END not in rest or rest.replace(END, "").replace(text_tokenizer.eos_token or END, "").strip():
                problems.append(f"line {i + 1}: trained part {trained[:100]!r} ... {trained[-60:]!r}")
        return problems

    for part in dict.fromkeys([response_part, "<|im_start|>assistant\n"]):
        trainer = make_trainer(part)
        problems = mask_problems(trainer)
        if not problems:
            break
        print(f"Masking after {part!r} did not work:", *problems, sep="\n  ")
    else:
        raise RuntimeError("Could not hide the question from the loss: the model would learn the CVs and ads too.")
    response_part = part
    print(f"Masking OK (answer starts after {response_part!r}). Trained part of the first example:")
    print(trained_part(trainer, 0))

    lengths = [len(ids) for ids in trainer.train_dataset["input_ids"]]
    expected = [len(ids) for ids in text_tokenizer(train_texts, add_special_tokens=False)["input_ids"]]
    cut = sum(n < e for n, e in zip(lengths, expected))
    print(f"Tokens per example: median {statistics.median(lengths):.0f}, max {max(lengths)} (limit {MAX_SEQ_LENGTH})")
    if len(lengths) != len(expected) or cut:
        raise RuntimeError(f"{cut} examples were cut or lost: check MAX_SEQ_LENGTH")

    # ------------------------------------------------------------ continue from a checkpoint?
    resume_from, found = None, []
    for path in checkpoint_dir.glob("checkpoint-*"):
        try:
            state = json.loads((path / "trainer_state.json").read_text())
        except (OSError, ValueError):
            continue
        if list(path.glob("adapter_model.*")):
            found.append((state.get("global_step", 0), path, state))
    if found:
        step, path, state = max(found, key=lambda item: item[0])
        if state.get("max_steps") != total_steps:
            raise RuntimeError(f"{path} belongs to a run of {state.get('max_steps')} steps, this run has "
                               f"{total_steps}. Continue only with the same settings.")
        resume_from = str(path)
        print(f"Continuing from {path}: step {step} of {total_steps} done.")
    else:
        print("No checkpoint: training starts at step 0.")

    # ------------------------------------------------------------ train
    setup_seconds = elapsed()
    train_error = None
    try:
        trainer.train(resume_from_checkpoint=resume_from)
    except Exception as error:      # e.g. out of memory: keep what is saved and report it
        train_error = f"{type(error).__name__}: {error}"
        traceback.print_exc()
    train_seconds = time.time() - session.train_start if session.train_start else 0
    step, max_steps = trainer.state.global_step, trainer.state.max_steps
    if train_error:
        status = "error"
    elif session.stop_reason == "nan":
        status = "nan"
    elif max_steps and step >= max_steps:
        status = "try run finished" if try_run else "finished"
    else:
        status = "stopped for time"
    print(f"\nStatus: {status} | step {step} of {max_steps} | {hms(elapsed())} | ${cost():.2f}")
    if fallbacks:
        print("Slow kernels used (PyTorch fallback):", *fallbacks, sep="\n  ")

    def info(quick_test=None):
        return {
            "status": status, "mode": mode, "step": step, "total_steps": max_steps,
            "epoch": trainer.state.epoch, "error": train_error,
            "hours": round(elapsed() / 3600, 3), "cost_estimate_usd": round(cost(), 2),
            "setup_seconds": round(setup_seconds), "train_seconds": round(train_seconds),
            "seconds_per_step": round(session.per_step, 2) if session.per_step else None,
            "full_steps": full_steps, "model": MODEL_NAME, "load_in_16bit": True, "dtype": "bfloat16",
            "max_seq_length": MAX_SEQ_LENGTH, "lora_r": LORA_R, "lora_alpha": LORA_ALPHA,
            "target_modules": target_modules, "epochs": EPOCHS, "batch_size": BATCH_SIZE,
            "grad_accum": GRAD_ACCUM, "learning_rate": LEARNING_RATE, "warmup_steps": warmup_steps,
            "seed": SEED, "response_part": response_part,
            "chat_template": "apply_chat_template(system + user, add_generation_prompt=True, enable_thinking=False)",
            "versions": versions, "kernels": kernels, "kernel_fallbacks": fallbacks, "gpu": gpu_name,
            "peak_gpu_memory_gb": round(torch.cuda.max_memory_reserved() / 1e9, 1),
            "peak_ram_gib": round(peak_memory_gib(), 1), "data_sha256": data_sha, "quick_test": quick_test,
        }

    # ------------------------------------------------------------ save the adapter
    adapter_saved = False
    if status == "nan":
        print("The loss became NaN: the adapter is not saved. Do not continue from these checkpoints.")
    else:
        if adapter_dir.exists():
            shutil.rmtree(adapter_dir)
        model.save_pretrained(str(adapter_dir))
        text_tokenizer.save_pretrained(str(adapter_dir))
        shutil.copy("/data/system_prompt.txt", adapter_dir)
        (adapter_dir / "log_history.json").write_text(json.dumps(trainer.state.log_history, indent=1))
        (adapter_dir / "training_info.json").write_text(json.dumps(info(), indent=2))
        runs_vol.commit()
        adapter_saved = True
        print(f"Adapter saved to {adapter_dir}")

    # ------------------------------------------------------------ quick test
    results, quick_test = [], None
    if adapter_saved:
        try:
            FastLanguageModel.for_inference(model)
            stop_ids = list(dict.fromkeys(i for i in (text_tokenizer.convert_tokens_to_ids(END),
                                                      text_tokenizer.eos_token_id) if i is not None))
            pad_id = text_tokenizer.pad_token_id if text_tokenizer.pad_token_id is not None else stop_ids[0]
            picks = sorted(random.Random(SEED).sample(range(len(test_rows)), TEST_EXAMPLES[mode]))
            for n, i in enumerate(picks, 1):
                if elapsed() > (TIMEOUT_H - 0.25) * 3600:
                    print("Too close to the time limit: the test stops here.")
                    break
                messages = test_rows[i]["messages"]
                teacher = json.loads(messages[2]["content"])
                inputs = text_tokenizer(prompt_text(messages), return_tensors="pt", add_special_tokens=False).to("cuda")
                t0 = time.time()
                with torch.inference_mode():
                    output = model.generate(**inputs, max_new_tokens=MAX_NEW_TOKENS, do_sample=False,
                                            use_cache=True, eos_token_id=stop_ids, pad_token_id=pad_id)
                answer = text_tokenizer.decode(output[0, inputs["input_ids"].shape[1]:], skip_special_tokens=True).strip()
                try:
                    data = json.loads(answer)
                except json.JSONDecodeError:
                    data = None
                valid = isinstance(data, dict)
                score = data.get("score") if valid else None
                has_score = isinstance(score, int) and not isinstance(score, bool)
                row = {"test_line": i + 1, "valid_json": valid, "keys_in_order": valid and list(data) == list(teacher),
                       "teacher_score": teacher["score"], "model_score": score if has_score else None,
                       "score_diff": abs(score - teacher["score"]) if has_score else None,
                       "teacher_fit": teacher["fit"], "model_fit": data.get("fit") if valid else None,
                       "seconds": round(time.time() - t0, 1), "answer": answer}
                results.append(row)
                print(f"{n:2d}. test line {i + 1:3d} | JSON {'ok ' if valid else 'BAD'} | teacher {teacher['score']:3d} "
                      f"{teacher['fit']:6s} | model {str(row['model_score']):>4s} {str(row['model_fit']):6s} | "
                      f"diff {row['score_diff']} | {row['seconds']:.0f} s", flush=True)
        except Exception:
            traceback.print_exc()
            print("The quick test failed; the adapter is saved anyway.")
    if results:
        diffs = [r["score_diff"] for r in results if r["score_diff"] is not None]
        quick_test = {
            "examples": len(results),
            "valid_json": sum(r["valid_json"] for r in results),
            "keys_in_order": sum(r["keys_in_order"] for r in results),
            "same_fit": sum(r["model_fit"] == r["teacher_fit"] for r in results),
            "score_diff_mean": round(statistics.mean(diffs), 1) if diffs else None,
            "score_diff_median": statistics.median(diffs) if diffs else None,
            "score_diff_max": max(diffs) if diffs else None,
            "within_5": sum(d <= 5 for d in diffs),
            "within_10": sum(d <= 10 for d in diffs),
            "seconds_per_answer": round(statistics.mean(r["seconds"] for r in results), 1),
        }
        print(f"\nQuick test: {quick_test}")
        print("The first answer in full:\n" + results[0]["answer"])
        lines = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results)
        (run_dir / "quick_test.jsonl").write_text(lines, encoding="utf-8")
        (adapter_dir / "quick_test.jsonl").write_text(lines, encoding="utf-8")

    # ------------------------------------------------------------ zip and summary
    summary = info(quick_test)
    (run_dir / "status.json").write_text(json.dumps(summary, indent=2))
    if adapter_saved:
        (adapter_dir / "training_info.json").write_text(json.dumps(summary, indent=2))
        shutil.make_archive(str(run_dir / "lora_adapter"), "zip", adapter_dir)
    runs_vol.commit()
    print(f"\nDone: {status} | {hms(elapsed())} | about ${cost():.2f}")
    return summary


# ---------------------------------------------------------------- the Mac side

def upload_data():
    """Upload the training data to the Volume; return the SHA-256 of the files the run checks."""
    missing = [str(p) for p in LOCAL_FILES.values() if not p.exists()]
    if missing:
        raise SystemExit(f"Missing: {missing}. Run scripts/make_train_data.py first.")
    with data_vol.batch_upload(force=True) as batch:
        for name, path in LOCAL_FILES.items():
            batch.put_file(str(path), f"/{name}")
    print(f"Uploaded {len(LOCAL_FILES)} files to the Volume cv-job-data")
    return {name: sha256(LOCAL_FILES[name]) for name in CHECKED_FILES}


def download(mode="full"):
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    for name in DOWNLOADS:
        target = MODEL_DIR / name
        try:
            with target.open("wb") as f:
                for chunk in runs_vol.read_file(f"{mode}/{name}"):
                    f.write(chunk)
        except Exception as error:      # not there (yet)
            target.unlink(missing_ok=True)
            print(f"{mode}/{name}: not downloaded ({type(error).__name__})")
            continue
        print(f"{target.relative_to(ROOT)}: {target.stat().st_size / 1e6:.1f} MB")


def print_summary(summary):
    print("\n==================== summary ====================")
    keys = ("status", "step", "total_steps", "hours", "cost_estimate_usd", "setup_seconds", "train_seconds",
            "seconds_per_step", "peak_gpu_memory_gb", "peak_ram_gib", "kernels", "kernel_fallbacks",
            "versions", "quick_test", "error")
    for key in keys:
        print(f"{key}: {summary.get(key)}")
    if summary.get("seconds_per_step"):
        per_second = summary["cost_estimate_usd"] / max(summary["hours"] * 3600, 1)
        train_s = summary["full_steps"] * summary["seconds_per_step"]
        test_s = 20 * ((summary.get("quick_test") or {}).get("seconds_per_answer") or 10)
        total_s = summary["setup_seconds"] + train_s + test_s + 120
        print(f"\nFull run estimate: {summary['full_steps']} steps × {summary['seconds_per_step']} s = "
              f"{hms(train_s)} of training, about {hms(total_s)} in all, about ${total_s * per_second:.2f} "
              f"(at ${per_second * 3600:.2f} per hour)")
        if total_s > STOP_TRAINING_AFTER_H["full"] * 3600:
            print(f"That is more than {STOP_TRAINING_AFTER_H['full']} hours: the full run would need "
                  f"{-(-total_s // (STOP_TRAINING_AFTER_H['full'] * 3600)):.0f} runs (it continues from its checkpoint).")


@app.local_entrypoint()
def main(mode: str = "try"):
    if mode in ("try", "full"):
        data_sha = upload_data()
        print(f"Starting the {mode} run on {GPU} (hard limit {TIMEOUT_H:.0f} hours, about "
              f"${TIMEOUT_H * 3600 * PRICE_GPU_S:.0f} of GPU time) ...")
        summary = train.remote(mode, data_sha)
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        (MODEL_DIR / f"modal_{mode}.json").write_text(json.dumps(summary, indent=2))
        print_summary(summary)
        if mode == "full":
            download("full")
    elif mode == "download":
        download("full")
    elif mode == "status":
        try:
            print(b"".join(runs_vol.read_file("full/status.json")).decode())
        except Exception as error:
            print(f"No status yet ({type(error).__name__})")
    else:
        raise SystemExit("--mode must be try, full, download or status")
