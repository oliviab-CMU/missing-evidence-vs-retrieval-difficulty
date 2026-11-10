"""Serve a self-hosted model on Modal via vLLM's OpenAI-compatible server.

Usage (from repo root; see modal/README.md first):
    modal serve modal/serve_vllm.py        # local port-forward: http://localhost:8000/v1
Then set MODAL_BASE_URL/MODAL_API_KEY/MODAL_MODEL in .env and run
src/run_experiment.py --model-config MODAL.

NOT executed as part of scaffolding work — starting a container costs credits.
"""
import modal

from src.tracking.dotenv import load_dotenv

load_dotenv()

import os

MODEL_ID = "Qwen/Qwen3.5-9B"  # change per experiment; documented in modal/README.md
GPU_CONFIG = "L40S:1"
MAX_MODEL_LEN = 16384

app = modal.App("serve-vllm")

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install(
        "vllm==0.10.1",
        "huggingface-hub[hf_transfer]",
    )
    .env_modal({"HF_HUB_ENABLE_HF_TRANSFER": "1"})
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
    import os

    os.environ.setdefault("VLLM_PORT", "8000")
    app = build_app(
        model=MODEL_ID,
        max_model_len=MAX_MODEL_LEN,
        gpu_memory_utilization=0.90,
    )
    return app
