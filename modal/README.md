# Modal setup

**Prerequisites (one-time, all free — no containers started):**

    pip install modal
    modal setup          # authenticate; writes ~/.modal.toml
    modal secret create <your-name> WANDB_API_KEY=<your-wandb-key>
    # (or copy your .env wholesale:)
    # modal secret create <your-name> --from-dotenv .env

Pick any secret name you like; put it in your `.env`:

    MODAL_SECRET_NAME=<your-name>

Note: this `modal/` directory is a namespace portion of the `modal` package —
Python's regular-package rule means the installed Modal SDK always wins over
it, so the scripts here never shadow `import modal`.

## Running experiments inside Modal (job-runner)

    modal run modal/run_experiment_modal.py --policy evidence

The container needs every provider env var the run reads (`SAIL_*` or
`FIREWORKS_*`/`MODAL_*` for the episodes, `WANDB_API_KEY` for tracking).
Stopping parameters (`--confidence-threshold`, `--evidence-patience`,
`--conf-patience`) are plain CLI flags and work inside Modal unchanged.
Add them to the Modal secret the same way you added the wandb key, or switch
`modal/run_experiment_modal.py` to mount the values you need. The runner
inside the container is non-interactive: either include a working
`WANDB_API_KEY` in the secret or set `ALLOW_UNTRACKED=1` in the secret —
without one of these the run refuses to start (credit protection).

The secret must ALSO contain
`WANDB_ENTITY=missing-evidence-vs-retrieval-difficulty`; without it the wandb
project is unqualified (`<sanitized-model>` instead of
`missing-evidence-vs-retrieval-difficulty/<sanitized-model>`).

The pairs JSONL (e.g. `src/data/dev_pairs.jsonl`) and
`src/data/pairs_fingerprint.json` must exist in the mounted repo — the image
mounts the repo root, so committed data travels with it. If they are absent,
run `--audit` once in-container first (it calls the judge API and spends
credits). If you invoke `--audit` inside Modal (via a custom entrypoint — the
standard `run()` entrypoint does not forward it), the Modal secret must also
carry `JUDGE_BASE_URL`, `JUDGE_API_KEY`, and `JUDGE_MODEL` in addition to the
agent keys; without them a shared judge is refused unless
`--allow-shared-judge` is passed (recorded as `judge_shared: true` in the
fingerprint).

Per-model wandb projects are automatic: the project is
`missing-evidence-vs-retrieval-difficulty/<sanitized-model-name>`, created on
first log. Costs: `run` bills GPU/CPU only while the function executes;
`scaledown_window` on the serving app keeps idle cost near zero.

Tracking requires the `wandb` package; it is in `requirements.txt`, and the
Modal image also installs it explicitly. Tests inject a fake wandb module,
so the test suite never imports or contacts the real one.

## Serving a self-hosted model with vLLM (OpenAI-compatible endpoint)

    modal serve modal/serve_vllm.py

This port-forwards `http://localhost:8000/v1` to a GPU container. Point the
local runner at it:

    # in .env
    MODAL_BASE_URL=http://localhost:8000/v1
    MODAL_API_KEY=dummy-local-serve
    MODAL_MODEL=Qwen/Qwen3.5-9B
    MODAL_MODELS=Qwen/Qwen3.5-9B:hermes

    python -m src.run_experiment --model-config MODAL --policy evidence

Choose the served model with the model registry instead of editing code:
`MODAL_MODELS` is a comma-separated list of `id:parser` entries (the parser
is the vLLM tool-call parser for that model family, e.g. `hermes`,
`llama3_json`). `MODAL_SERVE_MODEL` optionally selects one entry by `id`;
when empty the first entry is served. The Modal app is named after the model
slug (`serve-qwen3.5-9b`). The registry entry's parser is wired into vLLM as
`tool_call_parser` with `enable_auto_tool_choice=True` — without these the
served model returns plain text and the agent can never emit tool calls.
When `MODAL_MODELS` is set, the runner also validates `MODAL_MODEL` against
the registry and exits with the valid ids if it is not an entry.

**Costs warning:** `modal serve` keeps a GPU container alive while the
process runs. Ctrl-C stops it. `GPU_CONFIG`/`MAX_MODEL_LEN` in
`modal/serve_vllm.py` still need editing per experiment (defaults follow the
proposal's Qwen3.5-9B on L40S, 16k context).
