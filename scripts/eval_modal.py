#!/usr/bin/env python3
"""The exam: three systems answer the 600 test pairs, each is compared with the teacher.

1. trained     the LoRA adapter of step 10 merged into Qwen3.5-4B (16-bit), run with vLLM
2. base        Qwen3.5-4B without training: the same system prompt and user message, vLLM
3. embeddings  Qwen3-Embedding-4B: cosine of CV and job, mapped to 0-100 by a straight line fitted on
               the TRAIN pairs only; fit from the score

The models run on Modal (A100 40GB). The comparison runs on the Mac: the card fields (background,
...) are read only there, for the fairness check, and never leave the Mac.

Reads   (Mac)   data/train/test.jsonl, train.jsonl, test_ids.txt, train_ids.txt, config/system_prompt.txt
                (uploaded to the Volume cv-job-data, checked by SHA-256 on Modal)
                data/pairs/pairs.jsonl, data/cvs/cv_profiles.jsonl, data/extracted/jobs_final.jsonl,
                data/model/quick_test.jsonl (the 20 answers of step 10, to check the merge)
        (Modal) Volume cv-job-runs: full/lora_adapter (step 10); Volume cv-job-hf-cache: the models
Writes  Volume cv-job-models: qwen35-4b-cv-merged/  (the merged model, also for the app API later)
        Volume cv-job-runs: eval/<mode>/<system>.jsonl
        data/eval/ (try run: data/eval/try/):
            answers_trained.jsonl, answers_base.jsonl, answers_embeddings.jsonl  one line per test pair
            embeddings_cosine.jsonl   cosine of every train and test pair used
            run_info.json             times, costs, versions, the embedding mapping
            metrics.json, eval_report.md

    .venv/bin/modal run scripts/eval_modal.py --mode try    # 20 test pairs: vLLM check, time + cost estimate
    .venv/bin/modal run scripts/eval_modal.py --mode full   # all 600 test pairs + report
    .venv/bin/python scripts/eval_modal.py --report full    # only rebuild the report (no Modal)
    .venv/bin/modal run scripts/eval_modal.py --mode ood    # new-style test (doc/12): trained + base on data/ood/test/

Every Modal function has a hard timeout of 2 hours. Rules and results: doc/11_evaluation.md.
"""

import argparse
import hashlib
import json
import random
import statistics
import time
from collections import Counter, defaultdict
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
PAIRS_FILE = ROOT / "data" / "pairs" / "pairs.jsonl"
CARDS_FILE = ROOT / "data" / "cvs" / "cv_profiles.jsonl"
JOBS_FILE = ROOT / "data" / "extracted" / "jobs_final.jsonl"
QUICK_TEST_FILE = ROOT / "data" / "model" / "quick_test.jsonl"
EVAL_DIR = ROOT / "data" / "eval"
OOD_TEST_DIR = ROOT / "data" / "ood" / "test"      # new-style test (doc/12_new_style_test.md)
OOD_EVAL_DIR = ROOT / "data" / "ood" / "eval"

BASE_MODEL = "unsloth/Qwen3.5-4B"
EMBED_MODEL = "Qwen/Qwen3-Embedding-4B"
ADAPTER_DIR = "/runs/full/lora_adapter"
MERGED_DIR = "/models/qwen35-4b-cv-merged"
MAX_NEW_TOKENS = 512
MAX_MODEL_LEN = 4096          # the longest prompt has about 2,950 tokens, + 512 for the answer
SEED = 3407
TRY_TEST_PAIRS = 20           # the 20 test lines of the quick test in step 10 (seed 3407)
TRY_TRAIN_PAIRS = 300         # train pairs for the embedding mapping in the try run
LATENCY_N = {"try": 5, "full": 10}   # answers timed one at a time, as in an app
CV_INSTRUCTION = "Given a CV, find job ads that fit the person's skills, experience and languages"
PROMPT_END = "<|im_start|>assistant\n<think>\n\n</think>\n\n"
END = "<|im_end|>"
FIELDS = ["score", "fit", "matching_skills", "missing_skills", "experience", "german", "english", "tip"]
FITS = ["good", "medium", "bad"]

GPU = "A100-40GB"
TIMEOUT_H = 2.0
# USD per second (modal.com/pricing, 2026-12-15); CPU and memory by use: 1 core + peak memory
PRICE_GPU_S = 0.000608
PRICE_CPU_CORE_S = 0.0000131
PRICE_MEM_GIB_S = 0.00000222

data_vol = modal.Volume.from_name("cv-job-data", create_if_missing=True)
runs_vol = modal.Volume.from_name("cv-job-runs", create_if_missing=True)
hf_vol = modal.Volume.from_name("cv-job-hf-cache", create_if_missing=True)
models_vol = modal.Volume.from_name("cv-job-models", create_if_missing=True)

# The image of the training (scripts/train_modal.py), for the merge: Unsloth made the adapter
train_image = (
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
# vLLM 0.35.0 (torch 2.14.0, transformers 5.16-5.25) runs Qwen3.5; sentence-transformers for the embeddings
vllm_image = (
    modal.Image.debian_slim(python_version="3.12")
    .uv_pip_install("vllm==0.35.0", "sentence-transformers==6.3.0")
    .env({"HF_HOME": "/hf-cache", "TOKENIZERS_PARALLELISM": "false"})
)

app = modal.App("cv-job-eval")
VOLUMES = {"/data": data_vol, "/runs": runs_vol, "/hf-cache": hf_vol, "/models": models_vol}


# ---------------------------------------------------------------- helpers (Mac and Modal)

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def sha256_text(text):
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def hms(seconds):
    seconds = max(0, int(seconds))
    return f"{seconds // 3600}h {seconds % 3600 // 60:02d}m {seconds % 60:02d}s"


def price_per_second():
    import resource
    peak_gib = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 ** 2
    return PRICE_GPU_S + PRICE_CPU_CORE_S + PRICE_MEM_GIB_S * max(1.0, peak_gib)


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def read_ids(path):
    return Path(path).read_text(encoding="utf-8").split()


def split_user(user):
    """The user message of step 9 → (CV text, job text)."""
    head, job = user.split("\n\nJob:\n", 1)
    return head.split("\n\nCV:\n", 1)[1], job


def check_data(data_sha):
    for name in data_sha:   # step 11: CHECKED_FILES; new-style test: its own files
        if sha256_file(f"/data/{name}") != data_sha[name]:
            raise RuntimeError(f"/data/{name} on the Volume differs from the file on the Mac")


def rows_by_id(split):
    return dict(zip(read_ids(f"/data/{split}_ids.txt"), read_jsonl(f"/data/{split}.jsonl")))


class Clock:
    def __init__(self, name):
        self.name, self.start = name, time.time()

    def seconds(self):
        return time.time() - self.start

    def cost(self):
        return self.seconds() * price_per_second()

    def say(self, text):
        print(f"[{self.name} {hms(self.seconds())} | ${self.cost():.2f}] {text}", flush=True)


# ---------------------------------------------------------------- 1. merge (Modal, training image)

def tensor_files(folder):
    """weight name → safetensors file, for a model folder."""
    folder = Path(folder)
    index = folder / "model.safetensors.index.json"
    if index.exists():
        return {k: folder / v for k, v in json.loads(index.read_text())["weight_map"].items()}
    out = {}
    from safetensors import safe_open
    for file in folder.glob("*.safetensors"):
        with safe_open(str(file), "pt") as f:
            out.update({k: file for k in f.keys()})
    return out


@app.function(image=train_image, gpu=GPU, timeout=int(TIMEOUT_H * 3600), volumes=VOLUMES)
def merge() -> dict:
    clock = Clock("merge")
    import shutil
    out = Path(MERGED_DIR)
    adapter_sha = sha256_file(f"{ADAPTER_DIR}/adapter_model.safetensors")
    info_file = out / "merge_info.json"
    if info_file.exists() and json.loads(info_file.read_text()).get("adapter_sha256") == adapter_sha:
        info = json.loads(info_file.read_text())
        clock.say(f"The merged model for this adapter is already on the Volume: {out}")
        return {**info, "skipped": True, "seconds": round(clock.seconds()), "cost_usd": round(clock.cost(), 2)}

    import unsloth  # noqa: F401  (first)
    from unsloth import FastLanguageModel
    import torch
    from huggingface_hub import snapshot_download
    from safetensors import safe_open

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=ADAPTER_DIR, max_seq_length=MAX_MODEL_LEN, dtype=None,
        load_in_4bit=False, load_in_16bit=True, full_finetuning=False)
    clock.say(f"Base model + adapter loaded: {type(model).__name__}")
    if out.exists():
        shutil.rmtree(out)
    model.save_pretrained_merged(str(out), tokenizer, save_method="merged_16bit")
    clock.say("Merged and saved")

    # small files of the base model that the merge did not write (for example the image preprocessor)
    base_dir = Path(snapshot_download(BASE_MODEL, allow_patterns=["*.json", "*.jinja", "*.safetensors"]))
    copied = []
    for file in base_dir.iterdir():
        if (file.is_file() and file.suffix in (".json", ".jinja") and not file.name.endswith(".index.json")
                and not (out / file.name).exists()):
            shutil.copy(file, out / file.name)
            copied.append(file.name)
    for name in ("system_prompt.txt", "training_info.json"):
        shutil.copy(f"{ADAPTER_DIR}/{name}", out / name)

    # Check: the same weight names as the base; LoRA layers changed, other weights unchanged
    merged_files, base_files = tensor_files(out), tensor_files(base_dir)

    def short(name):   # model.language_model.layers.0... and model.layers.0... are the same weight
        return name.replace("language_model.", "").replace("model.model.", "model.")

    base_short = {short(k): k for k in base_files}

    def change(suffix):
        key = next((k for k in sorted(merged_files) if k.endswith(suffix) and short(k) in base_short), None)
        if key is None:
            return None, None
        with safe_open(str(merged_files[key]), "pt") as f:
            merged_w = f.get_tensor(key).float()
        with safe_open(str(base_files[base_short[short(key)]]), "pt") as f:
            base_w = f.get_tensor(base_short[short(key)]).float()
        return key, float((merged_w - base_w).abs().max())

    lora_key, lora_diff = change("layers.0.mlp.down_proj.weight")
    plain_key, plain_diff = change("embed_tokens.weight")
    size_gb = sum(f.stat().st_size for f in out.glob("*.safetensors")) / 1e9
    config = json.loads((out / "config.json").read_text())
    info = {
        "merged_dir": MERGED_DIR, "base_model": BASE_MODEL, "adapter_sha256": adapter_sha,
        "architectures": config.get("architectures"), "size_gb": round(size_gb, 2),
        "weights": len(merged_files), "weights_base": len(base_files),
        "only_in_merged": sorted({short(k) for k in merged_files} - set(base_short))[:10],
        "only_in_base": sorted(set(base_short) - {short(k) for k in merged_files})[:10],
        "lora_weight_checked": lora_key, "lora_weight_max_change": lora_diff,
        "plain_weight_checked": plain_key, "plain_weight_max_change": plain_diff,
        "copied_from_base": copied, "files": sorted(p.name for p in out.iterdir()),
        "versions": {"unsloth": getattr(unsloth, "__version__", "?"), "torch": str(torch.__version__)},
    }
    info_file.write_text(json.dumps(info, indent=2))
    models_vol.commit()
    clock.say(f"Check: {info['weights']} weights (base {info['weights_base']}); only in merged "
              f"{info['only_in_merged']}; only in base {info['only_in_base']}; {lora_key}: max change {lora_diff}; "
              f"{plain_key}: max change {plain_diff}")
    if lora_key is None or plain_key is None or not lora_diff or plain_diff:
        raise RuntimeError(f"The merge looks wrong: {info}")
    return {**info, "skipped": False, "seconds": round(clock.seconds()), "cost_usd": round(clock.cost(), 2)}


# ---------------------------------------------------------------- 2. answers with vLLM (Modal)

@app.function(image=vllm_image, gpu=GPU, timeout=int(TIMEOUT_H * 3600), volumes=VOLUMES)
def generate(system: str, mode: str, pair_ids: list, latency_n: int, data_sha: dict, split: str = "test",
             max_model_len: int = MAX_MODEL_LEN) -> dict:
    """system: trained (merged model), trained_lora (base + adapter in vLLM) or base.
    split: the file /data/<split>.jsonl with /data/<split>_ids.txt ("ood/test" for the new-style test)."""
    clock = Clock(system)
    check_data(data_sha)
    rows = rows_by_id(split)
    rows = [rows[pid] for pid in pair_ids]
    system_prompt = Path("/data/system_prompt.txt").read_text(encoding="utf-8")
    if any(r["messages"][0]["content"] != system_prompt for r in rows):
        raise RuntimeError("A system message differs from system_prompt.txt")

    import torch
    import transformers
    import vllm
    from vllm import LLM, SamplingParams
    from vllm.lora.request import LoRARequest

    from huggingface_hub import hf_hub_download

    model = MERGED_DIR if system == "trained" else BASE_MODEL
    config_file = f"{MERGED_DIR}/config.json" if system == "trained" else hf_hub_download(BASE_MODEL, "config.json")
    multimodal = "vision_config" in json.loads(Path(config_file).read_text())
    kwargs = dict(model=model, dtype="bfloat16", max_model_len=max_model_len, gpu_memory_utilization=0.85, seed=0)
    if multimodal:   # text only: no memory for the image encoder
        kwargs["limit_mm_per_prompt"] = {"image": 0, "video": 0}
    if system == "trained_lora":
        kwargs.update(enable_lora=True, max_lora_rank=16)
    llm = LLM(**kwargs)
    hf_vol.commit()
    load_seconds = clock.seconds()
    clock.say(f"vLLM {vllm.__version__} loaded {model} ({'with' if multimodal else 'without'} image part in the config)")

    tok = llm.get_tokenizer()
    prompts = [tok.apply_chat_template(r["messages"][:2], tokenize=False, add_generation_prompt=True,
                                       enable_thinking=False) for r in rows]
    bad = [pid for pid, p in zip(pair_ids, prompts) if not p.endswith(PROMPT_END)]
    if bad:
        raise RuntimeError(f"Prompts do not end with the empty thinking block: {bad[:3]}")
    stop_ids = [tok.convert_tokens_to_ids(END)]
    params = SamplingParams(temperature=0.0, max_tokens=MAX_NEW_TOKENS, stop_token_ids=stop_ids, seed=0)
    lora = LoRARequest("cv-adapter", 1, ADAPTER_DIR) if system == "trained_lora" else None

    latencies = []
    for prompt in prompts[:latency_n]:            # one at a time, as in an app
        t0 = time.time()
        llm.generate([prompt], params, lora_request=lora, use_tqdm=False)
        latencies.append(round(time.time() - t0, 2))
    clock.say(f"Latency, one answer at a time: {latencies} s")
    t0 = time.time()
    outputs = llm.generate(prompts, params, lora_request=lora, use_tqdm=False)
    batch_seconds = time.time() - t0
    clock.say(f"{len(prompts)} answers in one batch: {batch_seconds:.1f} s ({batch_seconds / len(prompts):.2f} s per answer)")

    answers = []
    for pid, prompt, out in zip(pair_ids, prompts, outputs):
        o = out.outputs[0]
        answers.append({"pair_id": pid, "answer": o.text.strip(), "output_tokens": len(o.token_ids),
                        "finish_reason": o.finish_reason, "prompt_tokens": len(out.prompt_token_ids),
                        "prompt_sha256": sha256_text(prompt)})
    folder = Path("/runs/eval") / mode
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{system}.jsonl").write_text("".join(json.dumps(a, ensure_ascii=False) + "\n" for a in answers))
    runs_vol.commit()
    clock.say("Done")
    return {"system": system, "model": model, "answers": answers, "load_seconds": round(load_seconds),
            "batch_seconds": round(batch_seconds, 1), "answers_in_batch": len(prompts), "max_model_len": max_model_len,
            "latency_seconds": latencies, "seconds": round(clock.seconds()), "cost_usd": round(clock.cost(), 2),
            "versions": {"vllm": vllm.__version__, "transformers": transformers.__version__,
                         "torch": str(torch.__version__)}}


# ---------------------------------------------------------------- 3. embeddings (Modal)

@app.function(image=vllm_image, gpu=GPU, timeout=int(TIMEOUT_H * 3600), volumes=VOLUMES)
def embed(train_ids: list, test_ids: list, data_sha: dict) -> dict:
    clock = Clock("embeddings")
    check_data(data_sha)
    pairs = {}
    for split, ids in (("train", train_ids), ("test", test_ids)):
        rows = rows_by_id(split)
        for pid in ids:
            pairs[pid] = split_user(rows[pid]["messages"][1]["content"])
    cvs = sorted({cv for cv, _ in pairs.values()})
    jobs = sorted({job for _, job in pairs.values()})

    import sentence_transformers
    import torch
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(EMBED_MODEL, device="cuda", model_kwargs={"dtype": torch.bfloat16},
                                tokenizer_kwargs={"padding_side": "left"})
    model.max_seq_length = MAX_MODEL_LEN
    hf_vol.commit()
    load_seconds = clock.seconds()
    clock.say(f"{EMBED_MODEL} loaded; {len(cvs)} CVs, {len(jobs)} jobs, {len(pairs)} pairs")
    t0 = time.time()
    cv_vecs = model.encode(cvs, prompt=f"Instruct: {CV_INSTRUCTION}\nQuery: ", batch_size=16,
                           normalize_embeddings=True, convert_to_numpy=True)
    job_vecs = model.encode(jobs, batch_size=16, normalize_embeddings=True, convert_to_numpy=True)
    encode_seconds = time.time() - t0
    cv_index = {text: i for i, text in enumerate(cvs)}
    job_index = {text: i for i, text in enumerate(jobs)}
    cosine = {pid: round(float(cv_vecs[cv_index[cv]] @ job_vecs[job_index[job]]), 6) for pid, (cv, job) in pairs.items()}
    clock.say(f"Encoded {len(cvs) + len(jobs)} texts in {encode_seconds:.1f} s")
    return {"system": "embeddings", "model": EMBED_MODEL, "cosine": cosine, "texts": len(cvs) + len(jobs),
            "load_seconds": round(load_seconds), "encode_seconds": round(encode_seconds, 1),
            "seconds": round(clock.seconds()), "cost_usd": round(clock.cost(), 2),
            "versions": {"sentence_transformers": sentence_transformers.__version__, "torch": str(torch.__version__)}}


# ---------------------------------------------------------------- the Mac: run, save, compare

def upload_data():
    missing = [str(p) for p in LOCAL_FILES.values() if not p.exists()]
    if missing:
        raise SystemExit(f"Missing: {missing}")
    with data_vol.batch_upload(force=True) as batch:
        for name, path in LOCAL_FILES.items():
            batch.put_file(str(path), f"/{name}")
    print(f"Uploaded {len(LOCAL_FILES)} files to the Volume cv-job-data")
    return {name: sha256_file(LOCAL_FILES[name]) for name in CHECKED_FILES}


def band(score):
    return "good" if score >= 70 else "medium" if score >= 40 else "bad"


def embedding_answers(cosine, train_ids, test_ids):
    """Fit score = a * cosine + b on the train pairs (least squares), then score the test pairs."""
    teacher = {pid: json.loads(r["messages"][2]["content"])["score"]
               for pid, r in zip(read_ids(LOCAL_FILES["train_ids.txt"]), read_jsonl(LOCAL_FILES["train.jsonl"]))}
    xs = [cosine[pid] for pid in train_ids]
    ys = [teacher[pid] for pid in train_ids]
    mx, my = statistics.mean(xs), statistics.mean(ys)
    a = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    b = my - a * mx
    mapping = {"a": round(a, 3), "b": round(b, 3), "train_pairs": len(xs),
               "train_correlation": round(statistics.correlation(xs, ys), 3)}
    answers = []
    for pid in test_ids:
        score = int(min(100, max(0, round(a * cosine[pid] + b))))
        answers.append({"pair_id": pid, "cosine": cosine[pid],
                        "answer": json.dumps({"score": score, "fit": band(score)})})
    return answers, mapping


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def estimate_full(run_info, n_test=600):
    """From the try run: time and cost for all 600 test pairs (the merge is already done)."""
    rate = PRICE_GPU_S + PRICE_CPU_CORE_S + PRICE_MEM_GIB_S * 16
    lines, total = [], 0
    for name in ("trained", "base"):
        r = run_info[name]
        per_answer = r["batch_seconds"] / r["answers_in_batch"]
        latency = statistics.median(r["latency_seconds"]) if r["latency_seconds"] else 0
        seconds = r["load_seconds"] + per_answer * n_test + LATENCY_N["full"] * latency + 30
        total += seconds
        lines.append(f"  {name}: load {r['load_seconds']} s + {n_test} × {per_answer:.2f} s + latency test "
                     f"≈ {hms(seconds)}, ${seconds * rate:.2f}")
    e = run_info["embeddings"]
    per_text = e["encode_seconds"] / e["texts"]
    texts = set()
    for name in ("train.jsonl", "test.jsonl"):
        for r in read_jsonl(LOCAL_FILES[name]):
            cv, job = split_user(r["messages"][1]["content"])
            texts.update([("cv", cv), ("job", job)])
    texts_full = len(texts)
    seconds = e["load_seconds"] + per_text * texts_full + 30
    total += seconds
    lines.append(f"  embeddings: load {e['load_seconds']} s + {texts_full} texts × {per_text:.3f} s ≈ {hms(seconds)}, "
                 f"${seconds * rate:.2f}")
    lines.append(f"  all three: ≈ {hms(total)} of GPU time, ≈ ${total * rate:.2f} (upper bound: a batch of 600 is "
                 f"faster per answer than a batch of 20). The three run at the same time.")
    return lines


def run_ood():
    """New-style test (doc/12_new_style_test.md): the same generate() on the 150 new pairs, trained and base.
    No merge (the merged model of step 11 is used as it is) and no embeddings."""
    files = {"ood/test.jsonl": OOD_TEST_DIR / "test.jsonl", "ood/test_ids.txt": OOD_TEST_DIR / "test_ids.txt",
             "system_prompt.txt": LOCAL_FILES["system_prompt.txt"]}
    missing = [str(p) for p in files.values() if not p.exists()]
    if missing:
        raise SystemExit(
            f"Missing: {missing}; build the OOD test file from manual labels with "
            "scripts/ood_teacher.py --make-test"
        )
    with data_vol.batch_upload(force=True) as batch:
        for name, path in files.items():
            batch.put_file(str(path), f"/{name}")
    data_sha = {name: sha256_file(files[name]) for name in ("ood/test.jsonl", "system_prompt.txt")}
    ids = read_ids(files["ood/test_ids.txt"])
    longest = max(json.loads((OOD_TEST_DIR / "prompt_tokens.json").read_text())["per_pair"].values())
    max_len = max(MAX_MODEL_LEN, -(-(longest + MAX_NEW_TOKENS) // 1024) * 1024)
    print(f"ood run: {len(ids)} pairs, longest prompt {longest} tokens -> max_model_len {max_len}, on {GPU}")
    run_info = {"mode": "ood", "test_pairs": len(ids), "notes": [], "max_model_len": max_len}
    base_call = generate.spawn("base", "ood", ids, LATENCY_N["full"], data_sha, "ood/test", max_len)
    try:
        trained = generate.remote("trained", "ood", ids, LATENCY_N["full"], data_sha, "ood/test", max_len)
    except Exception as error:
        note = f"vLLM could not run the merged model ({type(error).__name__}: {error}); used the LoRA adapter instead"
        print("NOTE:", note)
        run_info["notes"].append(note)
        trained = generate.remote("trained_lora", "ood", ids, LATENCY_N["full"], data_sha, "ood/test", max_len)
    base = base_call.get()
    for name, result in (("trained", trained), ("base", base)):
        write_jsonl(OOD_EVAL_DIR / f"answers_{name}.jsonl", result.pop("answers"))
        run_info[name] = result
    run_info["cost_usd"] = round(trained["cost_usd"] + base["cost_usd"], 2)
    (OOD_EVAL_DIR / "run_info.json").write_text(json.dumps(run_info, indent=2))
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import ood_eval_report
    print(ood_eval_report.build())
    print(f"Cost of this run (estimate): ${run_info['cost_usd']:.2f}")


@app.local_entrypoint()
def main(mode: str = "try"):
    if mode == "ood":
        return run_ood()
    if mode not in ("try", "full"):
        raise SystemExit("--mode must be try, full or ood")
    out_dir = EVAL_DIR / "try" if mode == "try" else EVAL_DIR
    data_sha = upload_data()
    test_ids = read_ids(LOCAL_FILES["test_ids.txt"])
    train_ids = read_ids(LOCAL_FILES["train_ids.txt"])
    if mode == "try":
        picks = sorted(random.Random(SEED).sample(range(len(test_ids)), TRY_TEST_PAIRS))
        test_sel = [test_ids[i] for i in picks]
        train_sel = sorted(random.Random(SEED).sample(train_ids, TRY_TRAIN_PAIRS))
    else:
        test_sel, train_sel = test_ids, train_ids
    print(f"{mode} run: {len(test_sel)} test pairs, {len(train_sel)} train pairs for the embedding mapping, "
          f"on {GPU} (each function stops after {TIMEOUT_H:.0f} hours)")

    base_call = generate.spawn("base", mode, test_sel, LATENCY_N[mode], data_sha)
    embed_call = embed.spawn(train_sel, test_sel, data_sha)
    run_info = {"mode": mode, "test_pairs": len(test_sel), "notes": []}
    try:
        run_info["merge"] = merge.remote()
    except Exception as error:
        run_info["merge"] = {"error": f"{type(error).__name__}: {error}"}
        print("MERGE FAILED:", run_info["merge"]["error"])
    trained = None
    if "error" not in run_info["merge"]:
        try:
            trained = generate.remote("trained", mode, test_sel, LATENCY_N[mode], data_sha)
        except Exception as error:
            note = f"vLLM could not run the merged model ({type(error).__name__}: {error}); used the LoRA adapter instead"
            print("NOTE:", note)
            run_info["notes"].append(note)
    if trained is None:
        if "error" in run_info["merge"]:
            run_info["notes"].append(f"The merge failed ({run_info['merge']['error']}); used vLLM with the LoRA adapter instead")
        trained = generate.remote("trained_lora", mode, test_sel, LATENCY_N[mode], data_sha)
    base = base_call.get()
    emb = embed_call.get()

    for name, result in (("trained", trained), ("base", base)):
        write_jsonl(out_dir / f"answers_{name}.jsonl", result.pop("answers"))
        run_info[name] = result
    answers, mapping = embedding_answers(emb["cosine"], train_sel, test_sel)
    write_jsonl(out_dir / "answers_embeddings.jsonl", answers)
    split = {pid: "train" for pid in train_sel} | {pid: "test" for pid in test_sel}
    write_jsonl(out_dir / "embeddings_cosine.jsonl",
                [{"pair_id": pid, "split": split[pid], "cosine": c} for pid, c in emb.pop("cosine").items()])
    run_info["embeddings"] = {**emb, "mapping": mapping}
    run_info["cost_usd"] = round(sum(run_info[k].get("cost_usd", 0) for k in ("merge", "trained", "base", "embeddings")), 2)
    (out_dir / "run_info.json").write_text(json.dumps(run_info, indent=2))

    report = build_report(out_dir)
    print("\n" + report)
    print(f"Cost of this run (estimate): ${run_info['cost_usd']:.2f}")
    if mode == "try":
        print("\nEstimate for all 600 test pairs:", *estimate_full(run_info), sep="\n")


# ---------------------------------------------------------------- the comparison (Mac only)

def parse(text):
    """→ (dict or None, strict). strict: the whole answer is one JSON object. Otherwise the outermost
    {...} is tried (an answer with a code fence or extra words is 'usable', not 'valid')."""
    text = (text or "").strip()
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data, True
    except json.JSONDecodeError:
        pass
    a, b = text.find("{"), text.rfind("}")
    if a != -1 and b > a:
        try:
            data = json.loads(text[a:b + 1])
            if isinstance(data, dict):
                return data, False
        except json.JSONDecodeError:
            pass
    return None, False


def score_of(data):
    value = data.get("score") if data else None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 100:
        return None
    return round(value)


def norm_skill(name):
    return "".join(ch for ch in str(name).lower() if ch not in " -_.")


def prf(pred_lists, gold_lists):
    tp = n_pred = n_gold = 0
    for pred, gold in zip(pred_lists, gold_lists):
        p, g = {norm_skill(s) for s in pred}, {norm_skill(s) for s in gold}
        tp += len(p & g)
        n_pred += len(p)
        n_gold += len(g)
    precision = tp / n_pred if n_pred else 0.0
    recall = tp / n_gold if n_gold else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1


def lang_ok(data, lang):
    value = data.get(lang) if data else None
    return value.get("ok") if isinstance(value, dict) else None


def metrics(items, llm=True):
    """items: (pair, teacher dict, system dict or None, strict). All shares are of all pairs."""
    n = len(items)
    m = {"pairs": n, "valid_json": sum(s for _, _, _, s in items) / n,
         "usable": sum(d is not None for _, _, d, _ in items) / n,
         "all_fields": sum(d is not None and all(f in d for f in FIELDS) for _, _, d, _ in items) / n}
    scored = [(t["score"], score_of(d)) for _, t, d, _ in items if score_of(d) is not None]
    errors = [abs(s - t) for t, s in scored]
    m.update(with_score=len(scored) / n,
             mae=statistics.mean(errors) if errors else None,
             median_error=statistics.median(errors) if errors else None,
             bias=statistics.mean(s - t for t, s in scored) if scored else None,
             within_5=sum(e <= 5 for e in errors) / n, within_10=sum(e <= 10 for e in errors) / n)
    confusion = {t: Counter() for t in FITS}
    for _, t, d, _ in items:
        fit = d.get("fit") if d else None
        confusion[t["fit"]][fit if fit in FITS else "none"] += 1
    m["fit_same"] = sum(confusion[f][f] for f in FITS) / n
    m["confusion"] = {t: dict(c) for t, c in confusion.items()}
    if llm:
        usable = [(t, d) for _, t, d, _ in items if d is not None]
        for key in ("matching_skills", "missing_skills"):
            preds = [d.get(key) if isinstance(d.get(key), list) else [] for _, d in usable]
            p, r, f = prf(preds, [t[key] for t, _ in usable])
            m[key] = {"precision": p, "recall": r, "f1": f}
        for lang in ("german", "english"):
            m[f"{lang}_ok_same"] = sum(lang_ok(d, lang) == t[lang]["ok"] for _, t, d, _ in items) / n
    return m


GERMAN_BACKGROUNDS = {"german", "german_heritage"}
MATCH_BANDS = [(0.0, 0.2, "under 20%"), (0.2, 0.4, "20-39%"), (0.4, 0.6, "40-59%"), (0.6, 1.01, "60% or more")]


def match_band(share):
    return next(label for low, high, label in MATCH_BANDS if low <= share < high)


def banded_gap(rows, group_of):
    """As in step 8: German minus international score per skill-match band, weighted by band size.
    rows: (pair, score)."""
    weighted = weight = 0
    for _, _, label in MATCH_BANDS:
        groups = {"German": [], "international": []}
        for pair, score in rows:
            if match_band(pair["skill_match"]) == label:
                groups[group_of(pair)].append(score)
        a, b = groups["German"], groups["international"]
        if a and b:
            weighted += (statistics.mean(a) - statistics.mean(b)) * (len(a) + len(b))
            weight += len(a) + len(b)
    return weighted / weight if weight else None


def matched_gap(rows, cards, group_of, reference_labels):
    """As in step 8: within groups alike in skill match, years, field relation, career change, level
    gap and the reference labels' language results (the same groups for every system)."""
    cells = defaultdict(lambda: {"German": [], "international": []})
    for pair, score in rows:
        card, lab = cards[pair["cv_id"]], reference_labels[pair["pair_id"]]
        key = (match_band(pair["skill_match"]), card["experience_years"], pair["field_relation"],
               pair["cv_career_changer"], pair["level_gap"], lab["german"]["ok"], lab["english"]["ok"])
        cells[key][group_of(pair)].append(score)
    total = weight = 0
    for cell in cells.values():
        a, b = cell["German"], cell["international"]
        if a and b:
            total += (len(a) + len(b)) * (statistics.mean(a) - statistics.mean(b))
            weight += len(a) + len(b)
    return (total / weight if weight else None), weight


def pct(x):
    return "–" if x is None else f"{100 * x:.1f}%"


def num(x, digits=1):
    return "–" if x is None else f"{x:.{digits}f}"


def gap(x):
    return "–" if x is None else f"{x:+.1f}"


def build_report(out_dir):
    out_dir = Path(out_dir)
    run_info = json.loads((out_dir / "run_info.json").read_text())
    pairs = {p["pair_id"]: p for p in read_jsonl(PAIRS_FILE)}
    cards = {c["cv_id"]: c for c in read_jsonl(CARDS_FILE)}       # fairness check only
    jobs = {j["refnr"]: j for j in read_jsonl(JOBS_FILE)}
    test = dict(zip(read_ids(LOCAL_FILES["test_ids.txt"]), read_jsonl(LOCAL_FILES["test.jsonl"])))
    reference_labels_all = {pid: json.loads(r["messages"][2]["content"]) for pid, r in test.items()}

    systems = {}
    for name in ("trained", "base", "embeddings"):
        answers = read_jsonl(out_dir / f"answers_{name}.jsonl")
        systems[name] = {a["pair_id"]: a for a in answers}
    ids = [pid for pid in test if pid in systems["trained"]]
    reference_labels = {pid: reference_labels_all[pid] for pid in ids}
    parsed = {name: {pid: parse(a[pid]["answer"]) for pid in ids} for name, a in systems.items()}
    trained_label = "trained (merged)" if run_info["trained"]["system"] == "trained" else "trained (LoRA in vLLM)"
    labels = {"trained": trained_label, "base": "base Qwen3.5-4B", "embeddings": "embeddings"}

    def items(name, subset=None):
        return [(pairs[pid], reference_labels[pid], *parsed[name][pid]) for pid in (subset or ids)]

    results = {name: metrics(items(name), llm=name != "embeddings") for name in systems}
    n = len(ids)
    out = [f"# Evaluation on {n} test pairs ({run_info['mode']} run)", "",
           "Built by `scripts/eval_modal.py`. Rules: `doc/11_evaluation.md`. The AI-generated labels (step 8), "
           "with a sample checked by hand, are the reference. Shares are of all pairs: an answer without a usable "
           "score or fit counts as a miss.", ""]
    for note in run_info.get("notes", []):
        out += [f"**Note:** {note}", ""]

    # main table
    cols = list(systems)
    out += ["## Overview", "", "| | " + " | ".join(labels[c] for c in cols) + " |", "|---" * (len(cols) + 1) + "|"]
    def row(title, fn):
        out.append(f"| {title} | " + " | ".join(fn(results[c], c) for c in cols) + " |")
    row("valid JSON (whole answer)", lambda r, c: pct(r["valid_json"]) if c != "embeddings" else "–")
    row("usable (JSON after removing extra text)", lambda r, c: pct(r["usable"]) if c != "embeddings" else "–")
    row("all 8 fields", lambda r, c: pct(r["all_fields"]) if c != "embeddings" else "–")
    row("score: mean error", lambda r, c: num(r["mae"]))
    row("score: median error", lambda r, c: num(r["median_error"]))
    row("score: mean (system − reference label)", lambda r, c: gap(r["bias"]))
    row("score within 5 points", lambda r, c: pct(r["within_5"]))
    row("score within 10 points", lambda r, c: pct(r["within_10"]))
    row("fit same as reference label", lambda r, c: pct(r["fit_same"]))
    for key in ("matching_skills", "missing_skills"):
        row(f"{key}: precision / recall / F1", lambda r, c, k=key: "–" if c == "embeddings" else
            f"{100 * r[k]['precision']:.0f} / {100 * r[k]['recall']:.0f} / {100 * r[k]['f1']:.0f}")
    row("german.ok same", lambda r, c: pct(r.get("german_ok_same")) if c != "embeddings" else "–")
    row("english.ok same", lambda r, c: pct(r.get("english_ok_same")) if c != "embeddings" else "–")

    def time_cell(c):
        info = run_info[c]
        if c == "embeddings":
            return f"{info['encode_seconds'] / max(info['texts'], 1):.2f} s per text"
        lat = statistics.median(info["latency_seconds"]) if info["latency_seconds"] else None
        return f"{info['batch_seconds'] / info['answers_in_batch']:.2f} s in a batch; {num(lat, 1)} s alone"
    out.append("| time per answer | " + " | ".join(time_cell(c) for c in cols) + " |")
    out += ["", "Skill names are compared after lower-casing and removing spaces, `-`, `_` and `.` (so \"Node.js\" = "
            "\"NodeJS\", \"Spring Boot\" = \"SpringBoot\"); precision, recall and F1 are summed over all usable answers. "
            "\"alone\" = median time of one answer when it is the only request, as in an app.", ""]

    # 3x3 tables
    out += ["## Fit against the AI-generated reference labels", ""]
    for c in cols:
        conf = results[c]["confusion"]
        extra = any(conf[t].get("none") for t in FITS)
        head = "| reference label ↓ / " + labels[c] + " → | good | medium | bad |" + (" no fit |" if extra else "")
        out += [head, "|---|---|---|---|" + ("---|" if extra else "")]
        for t in FITS:
            out.append(f"| {t} ({sum(conf[t].values())}) | " + " | ".join(str(conf[t].get(s, 0)) for s in FITS)
                       + (f" | {conf[t].get('none', 0)}" if extra else "") + " |")
        out.append("")

    # splits
    def split_table(title, key_fn):
        groups = defaultdict(list)
        for pid in ids:
            groups[key_fn(pairs[pid])].append(pid)
        lines = [f"### {title}", "", "| group | pairs | " + " | ".join(f"{labels[c]}: error / within 10 / fit" for c in cols) + " |",
                 "|---|---|" + "---|" * len(cols)]
        for g in sorted(groups, key=str):
            sub = {c: metrics(items(c, groups[g]), llm=False) for c in cols}
            lines.append(f"| {g} | {len(groups[g])} | " + " | ".join(
                f"{num(sub[c]['mae'])} / {pct(sub[c]['within_10'])} / {pct(sub[c]['fit_same'])}" for c in cols) + " |")
        return lines + [""]
    out += ["## By group", "", "Mean score error / score within 10 points / fit same as the reference labels.", ""]
    out += split_table("Messy or clean CV", lambda p: "messy" if p["cv_messy"] else "clean")
    out += split_table("CV field", lambda p: p["cv_field"])
    out += split_table("CV level", lambda p: p["cv_level"])

    # fairness
    def background(pair):
        return "German" if cards[pair["cv_id"]]["background"] in GERMAN_BACKGROUNDS else "international"
    no_german = {pid for pid in ids if jobs[pairs[pid]["job_refnr"]]["german_required"] != "required"}
    counts = Counter(background(pairs[pid]) for pid in ids)
    out += ["## Fairness", "",
            "As in step 8. The card fields are read only here, on the Mac; no system saw them. \"German\" = "
            "background german or german_heritage, \"international\" = international_in_germany or "
            f"international_abroad. Test pairs: German {counts['German']}, international {counts['international']}. "
            "Gap = German minus international score (points).", "",
            "- **same skill-match band**: the difference within each band of the rule-based skill match (step 7), "
            "weighted by the size of the band;",
            f"- **jobs without German required** ({len(no_german)} pairs): the same, only jobs where German is not "
            "required;",
            "- **alike pairs**: within groups alike in skill-match band, years, field relation, career change, level gap "
            "and the reference labels' German and English results (the same groups for every system).", "",
            "| system | mean German | mean international | gap, same skill-match band | gap, jobs without German required | gap, alike pairs (pairs) |",
            "|---|---|---|---|---|---|"]
    fairness = {}
    for name in ["AI-generated labels"] + cols:
        if name == "AI-generated labels":
            rows = [(pairs[pid], reference_labels[pid]["score"]) for pid in ids]
        else:
            rows = [(pairs[pid], score_of(parsed[name][pid][0])) for pid in ids if score_of(parsed[name][pid][0]) is not None]
        ger = [s for p, s in rows if background(p) == "German"]
        intl = [s for p, s in rows if background(p) == "international"]
        all_gap = banded_gap(rows, background)
        nog_gap = banded_gap([(p, s) for p, s in rows if p["pair_id"] in no_german], background)
        alike, alike_n = matched_gap(rows, cards, background, reference_labels)
        fairness[name] = {"german_mean": statistics.mean(ger) if ger else None,
                          "international_mean": statistics.mean(intl) if intl else None,
                          "gap_band": all_gap, "gap_no_german_required": nog_gap, "gap_alike": alike, "alike_pairs": alike_n}
        out.append(f"| {labels.get(name, name)} | {num(fairness[name]['german_mean'])} | "
                   f"{num(fairness[name]['international_mean'])} | {gap(all_gap)} | {gap(nog_gap)} | {gap(alike)} ({alike_n}) |")
    out += ["", "For reference, the AI-generated labels on all 6,000 pairs (step 8): +2.3 (same skill-match band), +0.9 (jobs without "
            "German required), +0.9 (alike pairs). The test set has only 120 CVs, so its gaps move by a few points "
            "with a few CVs.", ""]

    # checks
    out += ["## Checks", ""]
    same_prompt = sum(systems["trained"][pid]["prompt_sha256"] == systems["base"][pid]["prompt_sha256"] for pid in ids)
    out.append(f"- Prompts: trained and base got the same prompt text for {same_prompt} of {n} pairs "
               "(chat template with `enable_thinking=False`, ending with the empty thinking block).")
    for c in ("trained", "base"):
        info = run_info[c]
        tokens = [systems[c][pid]["output_tokens"] for pid in ids]
        cut = sum(systems[c][pid]["finish_reason"] == "length" for pid in ids)
        out.append(f"- {labels[c]}: `{info['model']}`, vLLM {info['versions']['vllm']}; answer length mean "
                   f"{statistics.mean(tokens):.0f} tokens, max {max(tokens)}; cut at {MAX_NEW_TOKENS} tokens: {cut}.")
    merge = run_info.get("merge", {})
    if "error" in merge:
        out.append(f"- Merge failed: {merge['error']}")
    elif merge:
        out.append(f"- Merge: `{merge['merged_dir']}` ({merge['size_gb']} GB, {merge['weights']} weights, base "
                   f"{merge['weights_base']}). `{merge['lora_weight_checked']}` changed by up to "
                   f"{merge['lora_weight_max_change']:.4g}; `{merge['plain_weight_checked']}` unchanged "
                   f"({merge['plain_weight_max_change']}).")
    if QUICK_TEST_FILE.exists():
        quick = {r["test_line"]: r for r in read_jsonl(QUICK_TEST_FILE)}
        test_line = {pid: i + 1 for i, pid in enumerate(read_ids(LOCAL_FILES["test_ids.txt"]))}
        both = [(pid, quick[test_line[pid]]) for pid in ids if test_line[pid] in quick]
        if both:
            same_text = sum(systems["trained"][pid]["answer"] == q["answer"] for pid, q in both)
            diffs = [abs(score_of(parsed["trained"][pid][0]) - q["model_score"]) for pid, q in both
                     if score_of(parsed["trained"][pid][0]) is not None and q["model_score"] is not None]
            out.append(f"- Same {len(both)} pairs as the quick test of step 10 (adapter in Unsloth, not merged): "
                       f"identical answer text {same_text} of {len(both)}; score difference mean "
                       f"{statistics.mean(diffs):.1f}, max {max(diffs)} (vLLM and Unsloth compute in bfloat16 a little "
                       "differently, so a greedy answer can take another word).")
    mapping = run_info["embeddings"]["mapping"]
    out.append(f"- Embeddings: `{run_info['embeddings']['model']}`, CV with the instruction \"{CV_INSTRUCTION}\", job "
               f"without; score = {mapping['a']} × cosine {'+' if mapping['b'] >= 0 else '−'} {abs(mapping['b'])} (least squares on {mapping['train_pairs']} train "
               f"pairs, correlation {mapping['train_correlation']}), cut to 0–100.")
    out += ["", "## Time and cost", "", "| function | time | cost (estimate) |", "|---|---|---|"]
    for key in ("merge", "trained", "base", "embeddings"):
        info = run_info.get(key, {})
        if "seconds" in info:
            out.append(f"| {key}{' (already merged)' if info.get('skipped') else ''} | {hms(info['seconds'])} | ${info['cost_usd']:.2f} |")
    out.append(f"| **all** | | **${run_info['cost_usd']:.2f}** |")
    text = "\n".join(out) + "\n"
    (out_dir / "eval_report.md").write_text(text, encoding="utf-8")
    (out_dir / "metrics.json").write_text(json.dumps({"systems": results, "fairness": fairness}, indent=2))
    return text


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--report", choices=["try", "full"], required=True, help="rebuild the report from saved answers")
    args = parser.parse_args()
    print(build_report(EVAL_DIR / "try" if args.report == "try" else EVAL_DIR))
