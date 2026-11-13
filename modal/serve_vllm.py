"""Serve a self-hosted model on Modal via vLLM's OpenAI-compatible server.

Usage (from repo root; see modal/README.md first):
    # in .env: MODAL_MODELS=Qwen/Qwen3.5-9B:hermes
    modal serve modal/serve_vllm.py        # local port-forward: http://localhost:8000/v1
Then set MODAL_BASE_URL/MODAL_API_KEY/MODAL_MODEL in .env and run
src/run_experiment.py --model-config MODAL.

NOT executed as part of scaffolding work — starting a container costs credits.
The build_app call below is scaffold-quality: it has not been verified against
a live vLLM container (no credits spent). vLLM 0.10.x's build_app expects an
argparse.Namespace populated the way `vllm serve` does, hence the Namespace.
"""
import argparse
import os

import modal

from src.agents.model_registry import resolve
from src.tracking.dotenv import load_dotenv

# Load .env before resolve() reads MODAL_MODELS / MODAL_SERVE_MODEL.
load_dotenv()

# Model + tool-call parser come from the registry (`MODAL_MODELS`), optionally
# selected by `MODAL_SERVE_MODEL`; documented in modal/README.md and .env_template.
_spec = resolve("MODAL", os.environ.get("MODAL_SERVE_MODEL"))
MODEL_ID = _spec.id
GPU_CONFIG = "L40S:1"
MAX_MODEL_LEN = 16384

app = modal.App(f"serve-{MODEL_ID.split('/')[-1].lower()}")

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install(
        "vllm==0.10.1",
        "huggingface-hub[hf_transfer]",
    )
    .env({"HF_HUB_ENABLE_HF_TRANSFER": "1"})
)


def _serve_args(model: str, max_model_len: int,
                gpu_memory_utilization: float) -> argparse.Namespace:
    """Build the Namespace `vllm serve` would hand to build_app.

    Covers the fields the OpenAI API server reads for a minimal single-GPU
    deployment; defaults mirror vLLM's CLI defaults where they matter.
    """
    return argparse.Namespace(
        model=model,
        served_model_name=None,
        task="auto",
        max_model_len=max_model_len,
        gpu_memory_utilization=gpu_memory_utilization,
        host="0.0.0.0",
        port=8000,
        # api_server / engine CLI groups
        api_key=None,
        uvicorn_log_level="info",
        disable_log_requests=False,
        disable_log_stats=False,
        chat_template=None,
        response_role="assistant",
        enable_prefix_caching=None,
        enable_prompt_adapter=False,
        allowed_local_media_path="",
        # parser / model CLI groups build_app's AsyncEngineArgs path expects
        dtype="auto",
        quantization=None,
        seed=0,
        trust_remote_code=False,
        tensor_parallel_size=1,
        pipeline_parallel_size=1,
        enforce_eager=False,
        max_num_seqs=None,
        max_num_batched_tokens=None,
        kv_cache_dtype="auto",
        swap_space=4,
        disable_sliding_window=False,
        enable_chunked_prefill=None,
        # OpenAI server feature toggles: tool calling must be enabled and the
        # parser must match the model family, or the served model returns plain
        # text and the agent can never emit tool calls.
        enable_auto_tool_choice=True,
        tool_call_parser=_spec.parser,
        reasoning_parser=None,
    )


@app.function(
    image=image,
    gpu=GPU_CONFIG,
    scaledown_window=300,
    timeout=3600,
)
@modal.concurrent(max_inputs=8)
@modal.asgi_app()
def api():
    from vllm.entrypoints.openai.api_server import build_app

    os.environ.setdefault("VLLM_PORT", "8000")
    # vLLM 0.10.x: build_app takes the argparse Namespace from `vllm serve`,
    # not keyword model args — pass a Namespace carrying the equivalent fields.
    return build_app(_serve_args(MODEL_ID, MAX_MODEL_LEN, 0.90))
