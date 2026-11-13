"""Launch the complete vLLM server lifecycle; no hand-built internal ASGI app.

`modal serve modal/serve_vllm.py` prints the HTTPS endpoint. Use its /v1 URL.
The configured model/parser/GPU combination still requires a live smoke test.
"""
import os
import subprocess
import modal
from src.agents.model_registry import resolve
from src.agents.serving import vllm_command
from src.tracking.dotenv import load_dotenv

load_dotenv()
_spec = resolve("MODAL", os.environ.get("MODAL_SERVE_MODEL") or None)
app = modal.App(f"serve-{_spec.id.split('/')[-1].lower()}")
image = modal.Image.debian_slim(python_version="3.11").pip_install(
    "vllm==" + os.environ.get("VLLM_VERSION", "0.21.0"))
# Resolve locally: the server container need not mount the experiment package.
_command = vllm_command(_spec.id, _spec.parser,
                        int(os.environ.get("MODAL_MAX_MODEL_LEN", "16384")))

@app.function(image=image, gpu=os.environ.get("MODAL_GPU", "L40S:1"),
              scaledown_window=300, timeout=3600)
@modal.concurrent(max_inputs=8)
@modal.web_server(8000, startup_timeout=1200)
def api():
    subprocess.Popen(_command)
