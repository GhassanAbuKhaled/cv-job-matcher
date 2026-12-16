#!/usr/bin/env python3
"""The app API: the trained model answers one CV against one job ad, on Modal.

One Modal app (cv-job-api-eu) with two parts, both in the EU (doc/16_own_cv_launch.md):

1. api    a small CPU container (FastAPI). Checks the API key and the input, builds the prompt exactly
          as in training and counts its tokens. A wrong key, a bad input or a too long prompt is
          answered here: it never starts the GPU.
2. Model  vLLM 0.35.0 on one L4 GPU with the merged model of step 11 (Volume cv-job-models,
          /qwen35-4b-cv-merged). Answers several requests at the same time (vLLM batches them).

Both parts sleep after 5 minutes without requests (no cost while asleep) and never run more than
one container each. Both run in Modal's EU region (region="eu", +15 % on the price), and requests
enter Modal in Dublin (routing_region="eu-west"), so the texts stay in the EU. A routing region can
only be set on a function's first deploy: hence the new app name (the US app was cv-job-api).

    .venv/bin/modal serve scripts/api_modal.py      # temporary URL while the command runs (tests)
    .venv/bin/modal deploy scripts/api_modal.py     # permanent URL

    POST /match   {"cv_text": ..., "job_title": ..., "job_description": ...}
                  header  Authorization: Bearer <key>
    POST /warmup  same header; starts the GPU container without waiting for it (202)
    GET  /health  no key, never starts the GPU

The key is in the Modal Secret cv-job-api-key (CV_JOB_API_KEY), never in git. The logs hold only
lengths, token counts, times and status, never a CV or a job text.
How to call it, the limits, cost and cold start: doc/13_api.md. Test: scripts/test_api.py.
Modal keeps the inputs and outputs of each call for up to 7 days (its docs, "Data retention"): doc 16.
"""

import asyncio
import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parent.parent
SYSTEM_PROMPT_FILE = ROOT / "config" / "system_prompt.txt"
MODEL_DIR = "/models/qwen35-4b-cv-merged"
MODEL_NAME = "qwen35-4b-cv-merged"

GPU = "L4"
APP_NAME = "cv-job-api-eu"
REGION = "eu"                   # containers in the EEA (Modal's broad EU region: 1.15 x the price)
ROUTING_REGION = "eu-west"      # requests enter Modal in Dublin; payloads up to 2 MiB stay there
MAX_NEW_TOKENS = 512
WARN_PROMPT_TOKENS = 4_000      # longer: answer, with a warning (training prompts: up to ~3,000)
MAX_PROMPT_TOKENS = 7_500       # longer: no answer
MAX_MODEL_LEN = 8_192           # 7,500 prompt + 512 answer tokens fit
MAX_CHARS = 100_000             # per text field: surely over 7,500 tokens, rejected without counting
MAX_BODY_BYTES = 1_000_000
REQUEST_TIMEOUT_S = 60          # model time per request, both tries together (cold start not included)
MAX_CONCURRENT = 8              # requests the GPU container answers at the same time
IDLE_S = 300                    # sleep after 5 minutes without requests
STARTUP_TIMEOUT_S = 600         # loading the model may take this long at most
RETRY_TEMPERATURE = 0.3         # greedy would repeat the same wrong answer, so the retry samples a little

FIELDS = ["score", "fit", "matching_skills", "missing_skills", "experience", "german", "english", "tip"]
LANG_FIELDS = ["needed", "cv_has", "ok"]
FITS = ("good", "medium", "bad")
INPUT_FIELDS = ("cv_text", "job_title", "job_description")
PROMPT_END = "<|im_start|>assistant\n<think>\n\n</think>\n\n"
END = "<|im_end|>"
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December"]
TOO_LONG = "Please shorten the CV or the job ad."

models_vol = modal.Volume.from_name("cv-job-models")                          # step 11 wrote the model
cache_vol = modal.Volume.from_name("cv-job-vllm-cache", create_if_missing=True)  # compile cache: faster cold starts
api_secret = modal.Secret.from_name("cv-job-api-key", required_keys=["CV_JOB_API_KEY"])

# vLLM 0.35.0 ran the merged model in step 11; transformers pinned to the version it used there
vllm_image = (
    modal.Image.debian_slim(python_version="3.12")
    .uv_pip_install("vllm==0.35.0", "transformers==5.25.1")
    .env({"TOKENIZERS_PARALLELISM": "false", "HF_HUB_OFFLINE": "1",
          "VLLM_NO_USAGE_STATS": "1", "DO_NOT_TRACK": "1",          # vLLM sends no usage data
          "VLLM_CACHE_ROOT": "/vllm-cache/vllm", "TRITON_CACHE_DIR": "/vllm-cache/triton"})
)
# the front needs only the tokenizer (same transformers) and FastAPI (versions of the vLLM image)
api_image = (
    modal.Image.debian_slim(python_version="3.12")
    .uv_pip_install("fastapi==0.136.3", "pydantic==2.14.4", "transformers==5.25.1", "tokenizers==0.23.3",
                    "jinja2==3.1.6")
    .env({"TOKENIZERS_PARALLELISM": "false", "HF_HUB_OFFLINE": "1", "TRANSFORMERS_VERBOSITY": "error"})
    .add_local_file(SYSTEM_PROMPT_FILE, "/app/system_prompt.txt")
)

app = modal.App(APP_NAME)


# ---------------------------------------------------------------- helpers (both containers)

def log(**fields):
    """One JSON line per event. Only numbers and status: never a CV, job or answer text."""
    print(json.dumps({"t": datetime.now(timezone.utc).isoformat(timespec="seconds"), **fields}), flush=True)


def where():
    """The region and cloud Modal reports inside the container (proof of where it runs; doc 16)."""
    return {"region": os.environ.get("MODAL_REGION"), "cloud": os.environ.get("MODAL_CLOUD_PROVIDER")}


def today_text(now=None):
    """'December 2026', as in training (make_train_data.TODAY). English month names, UTC."""
    now = now or datetime.now(timezone.utc)
    return f"{MONTHS[now.month - 1]} {now.year}"


def user_message(cv_text, job_title, job_description, today):
    """The user message of training (scripts/make_train_data.py: user_text)."""
    return (f"Today: {today}\n\nCV:\n{cv_text.strip()}"
            f"\n\nJob:\n{job_title.strip()}\n{job_description.strip()}")


def check_answer(text):
    """→ (answer with the keys in the training order, None) or (None, reason). The reason never holds
    answer text, so it can be logged."""
    try:
        data = json.loads(text.strip())
    except json.JSONDecodeError:
        return None, "not JSON"
    if not isinstance(data, dict):
        return None, "not a JSON object"
    if set(data) != set(FIELDS):
        return None, "wrong keys"
    score = data["score"]
    if isinstance(score, bool) or not isinstance(score, int) or not 0 <= score <= 100:
        return None, "bad score"
    if data["fit"] not in FITS:
        return None, "bad fit"
    for key in ("matching_skills", "missing_skills"):
        if not isinstance(data[key], list) or not all(isinstance(s, str) for s in data[key]):
            return None, f"bad {key}"
    for key in ("experience", "tip"):
        if not isinstance(data[key], str) or not data[key].strip():
            return None, f"bad {key}"
    for lang in ("german", "english"):
        part = data[lang]
        if not isinstance(part, dict) or set(part) != set(LANG_FIELDS) \
                or not isinstance(part["needed"], str) or not isinstance(part["cv_has"], str) \
                or not isinstance(part["ok"], bool):
            return None, f"bad {lang}"
    answer = {key: data[key] for key in FIELDS}
    for lang in ("german", "english"):
        answer[lang] = {key: data[lang][key] for key in LANG_FIELDS}
    return answer, None


# ---------------------------------------------------------------- 2. the model (L4 GPU)

@app.cls(image=vllm_image, gpu=GPU, cpu=2.0, memory=8192, region=REGION, routing_region=ROUTING_REGION,
         volumes={"/models": models_vol.read_only(), "/vllm-cache": cache_vol},
         max_containers=1, scaledown_window=IDLE_S, startup_timeout=STARTUP_TIMEOUT_S,
         timeout=REQUEST_TIMEOUT_S + 30)   # Modal's hard stop; the 60 s limit is checked below
@modal.concurrent(max_inputs=MAX_CONCURRENT)
class Model:
    @modal.enter()
    def load(self):
        start = time.time()
        import vllm
        from vllm import AsyncEngineArgs, SamplingParams
        from vllm.sampling_params import RequestOutputKind
        from vllm.v1.engine.async_llm import AsyncLLM

        multimodal = "vision_config" in json.loads(Path(MODEL_DIR, "config.json").read_text())
        # no prefix caching: with it, a repeated request reused cached prompt state and its greedy answer
        # could differ in a word from the first one (test 2026-12-16); without it, no slower (doc/13)
        kwargs = dict(model=MODEL_DIR, dtype="bfloat16", max_model_len=MAX_MODEL_LEN, gpu_memory_utilization=0.90,
                      max_num_seqs=MAX_CONCURRENT, seed=0, enable_log_requests=False, enable_prefix_caching=False)
        if multimodal:   # text only: no memory for the image encoder (as in step 11)
            kwargs["limit_mm_per_prompt"] = {"image": 0, "video": 0}
        self.engine = AsyncLLM.from_engine_args(AsyncEngineArgs(**kwargs))
        stop_ids = [self.engine.get_tokenizer().convert_tokens_to_ids(END)]
        common = dict(max_tokens=MAX_NEW_TOKENS, stop_token_ids=stop_ids, output_kind=RequestOutputKind.FINAL_ONLY)
        self.params = [SamplingParams(temperature=0.0, seed=0, **common),                         # as in step 11
                       SamplingParams(temperature=RETRY_TEMPERATURE, top_p=0.95, seed=1, **common)]  # the retry
        self.load_seconds = round(time.time() - start, 1)
        cache_vol.commit()
        log(event="model_ready", load_seconds=self.load_seconds, vllm=vllm.__version__, gpu=GPU,
            max_model_len=MAX_MODEL_LEN, max_concurrent=MAX_CONCURRENT, **where())

    async def _generate(self, prompt, params, request_id):
        final = None
        try:
            async for out in self.engine.generate(prompt, params, request_id):
                final = out
        except (asyncio.CancelledError, TimeoutError):
            aborted = self.engine.abort(request_id)   # free the GPU for the other requests
            if asyncio.iscoroutine(aborted):
                await aborted
            raise
        o = final.outputs[0]
        return {"text": o.text, "output_tokens": len(o.token_ids), "finish_reason": o.finish_reason,
                "prompt_tokens": len(final.prompt_token_ids)}

    @modal.method()
    async def answer(self, prompt: str, request_id: str) -> dict:
        """Greedy answer; if it is not valid JSON with the right keys, one retry. At most 60 s."""
        start = time.time()
        result = {"load_seconds": self.load_seconds, "attempts": 0, "output_tokens": 0}
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT_S):
                for attempt, params in enumerate(self.params, 1):
                    t0 = time.time()
                    out = await self._generate(prompt, params, f"{request_id}-{attempt}")
                    answer, problem = check_answer(out["text"])
                    result.update(attempts=attempt, prompt_tokens=out["prompt_tokens"],
                                  output_tokens=result["output_tokens"] + out["output_tokens"],
                                  finish_reason=out["finish_reason"])
                    log(event="attempt", request_id=request_id, attempt=attempt, prompt_tokens=out["prompt_tokens"],
                        output_tokens=out["output_tokens"], finish_reason=out["finish_reason"],
                        valid=answer is not None, problem=problem, seconds=round(time.time() - t0, 2))
                    if answer is not None:
                        return {**result, "status": "ok", "answer": answer, "seconds": round(time.time() - start, 2)}
            return {**result, "status": "invalid", "problem": problem, "seconds": round(time.time() - start, 2)}
        except TimeoutError:
            log(event="timeout", request_id=request_id, attempts=result["attempts"])
            return {**result, "status": "timeout", "seconds": round(time.time() - start, 2)}
        except Exception as error:   # only the type: a message could quote the input
            log(event="error", request_id=request_id, error_type=type(error).__name__)
            return {**result, "status": "error", "error_type": type(error).__name__,
                    "seconds": round(time.time() - start, 2)}

    @modal.method()
    async def ping(self) -> dict:
        """For /warmup. Does nothing: the call itself starts the container and loads the model, which then
        stays awake for IDLE_S."""
        log(event="ping", load_seconds=self.load_seconds)
        return {"load_seconds": self.load_seconds}

    @modal.exit()
    def stop(self):
        self.engine.shutdown()


# ---------------------------------------------------------------- 1. the front (CPU)

@app.function(image=api_image, cpu=0.25, memory=1024, region=REGION, routing_region=ROUTING_REGION,
              volumes={"/models": models_vol.read_only()},
              secrets=[api_secret], max_containers=1, scaledown_window=IDLE_S,
              timeout=STARTUP_TIMEOUT_S + 300)   # a request may wait for the model to load
@modal.concurrent(max_inputs=100)
@modal.asgi_app()
def api():
    import hmac
    import uuid

    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse
    from transformers import AutoTokenizer

    key = os.environ["CV_JOB_API_KEY"].strip().encode()
    if len(key) < 32:
        raise RuntimeError("CV_JOB_API_KEY must have at least 32 characters")
    system_prompt = Path("/app/system_prompt.txt").read_text(encoding="utf-8")
    if Path(MODEL_DIR, "system_prompt.txt").read_text(encoding="utf-8") != system_prompt:
        raise RuntimeError("config/system_prompt.txt differs from the copy saved with the model")
    tok = AutoTokenizer.from_pretrained(MODEL_DIR)
    special = sorted(tok.get_added_vocab(), key=len, reverse=True)   # <|im_start|>, <think>, ...
    model = Model()
    wait_s = STARTUP_TIMEOUT_S + 240   # cold start + queue + 60 s of model time

    def build(cv_text, job_title, job_description):
        """→ (prompt, prompt tokens, special-token strings removed). The prompt is built exactly as in
        training; special-token strings are removed from the input first (they cannot be in a real CV,
        and would let a text end the user message early)."""
        texts, removed = [], 0
        for text in (cv_text, job_title, job_description):
            for s in special:
                if s in text:
                    removed += text.count(s)
                    text = text.replace(s, "")
            texts.append(text)
        messages = [{"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message(*texts, today_text())}]
        prompt = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True,
                                         enable_thinking=False)
        if not prompt.endswith(PROMPT_END):
            raise RuntimeError("The prompt does not end with the empty thinking block")
        return prompt, len(tok(prompt, add_special_tokens=False)["input_ids"]), removed

    build("CV", "Job", "Text")   # fails at start if the template changed
    web = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    pings = set()   # warmup calls in flight (kept, so they are not garbage-collected)
    log(event="front_ready", **where())

    def authorized(request):
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        return scheme.lower() == "bearer" and hmac.compare_digest(token.strip().encode(), key)

    @web.get("/health")
    async def health():
        return {"status": "ok", "model": MODEL_NAME, "gpu": GPU,
                "limits": {"warn_prompt_tokens": WARN_PROMPT_TOKENS, "max_prompt_tokens": MAX_PROMPT_TOKENS,
                           "max_new_tokens": MAX_NEW_TOKENS, "timeout_seconds": REQUEST_TIMEOUT_S,
                           "max_concurrent": MAX_CONCURRENT, "sleep_after_seconds": IDLE_S}}

    def ping_done(task):
        pings.discard(task)
        if task.cancelled():
            log(event="ping_result", status="cancelled")
        elif task.exception() is not None:
            log(event="ping_result", status="error", error_type=type(task.exception()).__name__)
        else:
            log(event="ping_result", status="ok", load_seconds=task.result().get("load_seconds"))

    @web.post("/warmup")
    async def warmup(request: Request):
        """Wakes the GPU container without waiting for it: answers in under a second (plus the front's own
        cold start). The model then loads in the background (about 80 s) and stays awake for IDLE_S.
        With a routing region outside us-east, Modal allows no .spawn(): the ping is a .remote() call that
        runs on in this container after the answer."""
        start = time.time()
        if not authorized(request):
            log(event="warmup", status=401, total_seconds=round(time.time() - start, 2))
            return JSONResponse({"error": "Missing or wrong API key. Send the header: Authorization: Bearer <key>"},
                                status_code=401)
        task = asyncio.create_task(model.ping.remote.aio())
        pings.add(task)
        task.add_done_callback(ping_done)
        log(event="warmup", status=202, total_seconds=round(time.time() - start, 2))
        return JSONResponse({"status": "warming"}, status_code=202)

    @web.post("/match")
    async def match(request: Request):
        start = time.time()
        request_id = uuid.uuid4().hex[:12]
        info, headers = {"event": "match", "request_id": request_id}, {"X-Request-Id": request_id}

        def reply(status, body):
            log(**info, status=status, total_seconds=round(time.time() - start, 2))
            return JSONResponse(body, status_code=status, headers=headers)

        try:
            return await handle(request, info, headers, reply)
        except Exception as error:   # only the type: a message could quote the input
            info["error_type"] = type(error).__name__
            return reply(500, {"error": "Internal error."})

    async def handle(request, info, headers, reply):
        if not authorized(request):
            return reply(401, {"error": "Missing or wrong API key. Send the header: Authorization: Bearer <key>"})
        try:
            if int(request.headers.get("content-length") or 0) > MAX_BODY_BYTES:
                return reply(413, {"error": TOO_LONG})
        except ValueError:
            return reply(400, {"error": "Bad Content-Length header."})
        body = await request.body()
        info["body_bytes"] = len(body)
        if len(body) > MAX_BODY_BYTES:
            return reply(413, {"error": TOO_LONG})
        try:
            data = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return reply(400, {"error": "The body must be JSON: {\"cv_text\": ..., \"job_title\": ..., "
                                        "\"job_description\": ...}"})
        if not isinstance(data, dict):
            data = {}
        bad = [k for k in INPUT_FIELDS if not isinstance(data.get(k), str) or not data[k].strip()]
        if bad:
            return reply(422, {"error": f"Missing or empty text field(s): {', '.join(bad)}",
                               "required": list(INPUT_FIELDS)})
        info.update(cv_chars=len(data["cv_text"]), title_chars=len(data["job_title"]),
                    job_chars=len(data["job_description"]))
        if any(len(data[k]) > MAX_CHARS for k in INPUT_FIELDS):
            return reply(413, {"error": TOO_LONG, "max_chars_per_field": MAX_CHARS})

        prompt, n_tokens, removed = await asyncio.to_thread(
            build, data["cv_text"], data["job_title"], data["job_description"])
        info.update(prompt_tokens=n_tokens, special_removed=removed)
        headers.update({"X-Prompt-Tokens": str(n_tokens),
                        "X-Prompt-SHA256": hashlib.sha256(prompt.encode()).hexdigest()[:16]})
        if n_tokens > MAX_PROMPT_TOKENS:
            return reply(413, {"error": TOO_LONG, "prompt_tokens": n_tokens, "max_prompt_tokens": MAX_PROMPT_TOKENS})

        try:
            result = await asyncio.wait_for(model.answer.remote.aio(prompt, info["request_id"]), timeout=wait_s)
        except asyncio.TimeoutError:
            info["problem"] = "no model container in time"
            return reply(504, {"error": "The model did not start in time. Please try again later."})
        except Exception as error:
            info["error_type"] = type(error).__name__
            return reply(503, {"error": "The model is not available right now. Please try again later."})

        info.update(attempts=result["attempts"], output_tokens=result["output_tokens"],
                    model_seconds=result["seconds"], model_status=result["status"])
        headers.update({"X-Attempts": str(result["attempts"]), "X-Output-Tokens": str(result["output_tokens"]),
                        "X-Model-Seconds": str(result["seconds"]), "X-Model-Load-Seconds": str(result["load_seconds"])})
        if result["status"] == "ok":
            body = dict(result["answer"])
            if n_tokens > WARN_PROMPT_TOKENS:
                body["warning"] = (f"Long input: the prompt has {n_tokens:,} tokens. The model was trained on "
                                   "prompts of up to about 3,000 tokens, so this answer may be less accurate.")
                info["warning"] = True
            return reply(200, body)
        if result["status"] == "invalid":
            info["problem"] = result.get("problem")
            return reply(502, {"error": "The model did not give a valid answer, even after one retry. "
                                        "Please try again."})
        if result["status"] == "timeout":
            return reply(504, {"error": f"The answer took longer than {REQUEST_TIMEOUT_S} seconds. Please try again."})
        info["error_type"] = result.get("error_type")
        return reply(500, {"error": "The model failed on this request. Please try again."})

    return web
