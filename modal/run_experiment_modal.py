"""Run the full experiment inside Modal (job-runner pattern).

Usage (see modal/README.md first):
    modal run modal/run_experiment_modal.py --policy evidence --n 20

The function references the named Modal secret (created beforehand via
`modal secret create`) whose name comes from MODAL_SECRET_NAME in your local
.env, and the wandb team entity/project resolve from
WANDB_API_KEY/WANDB_ENTITY inside the container.

NOT executed as part of scaffolding work — running functions costs credits.
"""
import modal

from src.tracking.dotenv import load_dotenv

load_dotenv()

import os
import pathlib
import sys

# Modal mounts only the entrypoint's directory (`modal/`) by default; mount the
# repo root at /root so `import src...` works inside the container. copy=False
# keeps it a mount (no image-layer copy). `.env` is excluded so local secrets
# never travel into the container — the Modal secret supplies them instead.
_REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]

_secret_name = os.environ.get("MODAL_SECRET_NAME", "").strip()
if not _secret_name:
    raise SystemExit(
        "MODAL_SECRET_NAME not set. Create a Modal secret once:\n"
        "  modal secret create <your-name> WANDB_API_KEY=<key>\n"
        "then set MODAL_SECRET_NAME=<your-name> in your .env.")

app = modal.App("run-experiment")

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install(
        "datasets==5.1.0", "rank_bm25==0.2.2", "openai==2.24.0",
        "httpx==0.28.1", "wandb==0.31.0",
    )
    .add_local_dir(str(_REPO_ROOT), "/root", copy=False,
                   ignore=["**/.env", "**/__pycache__/**"])
)


@app.function(
    image=image,
    secrets=[modal.Secret.from_name(_secret_name)],
    timeout=4 * 60 * 60,
)
def run(policy: str = "evidence", n: int | None = None, seed: int = 0,
        model_config: str = "SAIL", split: str = "dev",
        pairs: str = "", max_turns: int = 15, confidence_threshold: float = 0.3,
        conf_patience: int = 2, evidence_patience: int = 2):
    # Inside the container: SAIL_API_KEY etc. must come from the Modal secret,
    # so the secret must also carry the provider env vars the run needs.
    # modal/README.md documents this; the runner's .env loader is a no-op here.
    os.chdir("/root")
    sys.path.insert(0, "/root")
    from src.run_experiment import main_parsed
    # Only forward --n when the caller set it; a hardcoded default would
    # silently truncate the run to that many pairs.
    argv = ["--policy", policy, "--seed", str(seed),
            "--model-config", model_config, "--split", split,
            "--pairs", pairs or f"src/data/{split}_pairs.jsonl",
            "--max-turns", str(max_turns), "--confidence-threshold", str(confidence_threshold),
            "--conf-patience", str(conf_patience), "--evidence-patience", str(evidence_patience),
            "--no-interactive"]
    if n is not None:
        argv += ["--n", str(n)]
    rc = main_parsed(argv, env={})
    if rc != 0:
        raise SystemExit(rc)


# No __main__ block on purpose: running this file directly with plain `python`
# would execute the experiment on the local machine (no tracking, real credits).
# Launch the cloud job instead:
#     modal run modal/run_experiment_modal.py --policy evidence --n 20
