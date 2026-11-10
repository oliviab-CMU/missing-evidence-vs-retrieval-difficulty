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
import sys

_secret_name = os.environ.get("MODAL_SECRET_NAME", "").strip()
if not _secret_name:
    raise SystemExit(
        "MODAL_SECRET_NAME not set. Create a Modal secret once:\n"
        "  modal secret create <your-name> WANDB_API_KEY=<key>\n"
        "then set MODAL_SECRET_NAME=<your-name> in your .env.")

app = modal.App("run-experiment")

image = modal.Image.debian_slim(python_version="3.11").pip_install(
    "datasets==5.1.0", "rank_bm25==0.2.2", "openai==2.24.0", "httpx==0.28.1",
    "wandb",
)


@app.function(
    image=image,
    secrets=[modal.Secret.from_name(_secret_name)],
    timeout=4 * 60 * 60,
)
def run(policy: str = "evidence", n: int = 20, seed: int = 0,
        model_config: str = "SAIL", split: str = "dev"):
    # Inside the container: SAIL_API_KEY etc. must come from the Modal secret,
    # so the secret must also carry the provider env vars the run needs.
    # modal/README.md documents this; the runner's .env loader is a no-op here.
    sys.path.insert(0, "/root")
    from src.run_experiment import main_parsed
    argv = ["--policy", policy, "--n", str(n), "--seed", str(seed),
            "--model-config", model_config, "--split", split,
            "--no-interactive"]
    rc = main_parsed(argv, env={})
    if rc != 0:
        raise SystemExit(rc)


if __name__ == "__main__":
    with app.run():
        run.local()
