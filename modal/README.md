# Optional Modal execution

No containers are started by the tests. Serving/running below spends credits.
First install Modal in your environment and authenticate using its documentation.
The default vLLM version is 0.21.0; set VLLM_VERSION explicitly to reproduce a
validated deployment. Model/parser/GPU compatibility still needs a live smoke test.

## Serve one model

Set MODAL_MODELS to comma-separated `model-id:tool-parser` entries and select
MODAL_SERVE_MODEL (otherwise MODAL_MODEL or the first registry entry is used).
Optional settings: MODAL_GPU (default L40S:1), MODAL_MAX_MODEL_LEN (16384), VLLM_VERSION.

```sh
modal serve modal/serve_vllm.py
```

Use the **HTTPS endpoint printed by Modal**, with `/v1` appended, as MODAL_BASE_URL.
This command does not port-forward localhost:8000. The server starts the complete
`vllm serve` process with automatic tool calling and the registry's parser.
For this unauthenticated development endpoint, MODAL_API_KEY may be a dummy value.
Stop the development serve session when finished.

Set MODAL_MODEL to the exact served ID, then explicitly run a small diagnostic:

```sh
python -m src.run_experiment --model-config MODAL --pilot --policy evidence --n 2
```

Verify `/health`, model identity, valid tool calls, usage accounting, long contexts,
and the full-context control before committing to a larger run. Offline command
construction tests do not verify these properties.

## Run the experiment in a cloud job

Create a named Modal secret with provider credentials and WANDB_API_KEY plus
WANDB_ENTITY. Set MODAL_SECRET_NAME locally. Frozen pair files and fingerprint
must already exist in the local repository; .env is excluded from the mount.

```sh
modal run modal/run_experiment_modal.py --policy evidence --split heldout \
  --pairs src/data/heldout_pairs.jsonl --evidence-patience 4 --max-turns 15
```

Patience 4 is only an example; use the value selected on dev. The cloud entrypoint
forwards n, seed, model-config, split, pairs, max-turns, confidence-threshold,
conf-patience, and evidence-patience. Omitted n means all pairs. It runs from /root.
Provider sampling parameters come from the secret; --seed is not the provider seed.
The standard cloud entrypoint does not forward audit/calibration/full-context flags.
Run those with the local CLI against the endpoint or add an explicit job entrypoint.

Main-run tracking guards also apply in the container. The job uploads results,
summary, and metadata through wandb; its local container filesystem is ephemeral.
Do not use untracked cloud runs unless you have added persistent storage or a
retrieval mechanism. A wandb failure mid-run can still leave outputs only in the
container; use the local runner against the remote endpoint if persistence is a
requirement until a persistent cloud volume is configured.
