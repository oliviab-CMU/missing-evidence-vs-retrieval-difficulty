"""Full harness episode smoke test (2026-11-17): one candidate pair per agent model.

Builds ONE candidate pair offline (no judge spend), then runs a full ReAct
episode (available twin, evidence policy — the most complex policy, exercises
record reinjection) per agent model with max_turns=8. Verifies the loop
integrates with the live endpoint: tool calls parsed, tools executed, record
updated, episode terminates with a sane outcome.
Run from repo root: python -X utf8 docs/execution_docs/harness_episode_smoke.py
"""
import os, json, sys
sys.stdout.reconfigure(encoding="utf-8")
from src.tracking.dotenv import load_dotenv
load_dotenv()
from src.pairs.load_musique import load_examples
from src.pairs.freeze import build_candidates
from src.agents.llm import LLMConfig, LLMClient
from src.agents.harness import Harness

pair, cands = build_candidates(load_examples(), seed=20261117, n_pairs=5)[0]
twin = pair.available
print(f"pair={pair.pair_id} q={twin.question!r} gold={twin.answer!r} "
      f"pool={len(twin.paragraphs)} paragraphs")

for model in ["deepseek-ai/DeepSeek-V4.1-Flash-1017", "zai-org/GLM-5.3-Flash"]:
    os.environ["SAIL_MODEL"] = model
    cfg = LLMConfig.from_env("SAIL")
    client = LLMClient(cfg)
    h = Harness(client, policy="evidence", max_turns=8,
                episode_id="smoke", model=model, seed=20261117)
    result = h.run_episode(twin)
    calls = sum(len(t.get("tool_calls") or []) for t in result["trace"])
    print(f"\n=== {model} ===")
    print(f"action={result['action']} answer={result.get('answer')!r} "
          f"turns={result['turns']} tool_calls={calls} "
          f"tokens={result.get('tokens') or client.total_tokens} "
          f"cost=${client.total_cost_usd:.4f}")
    print(f"engagement={result.get('engagement')}")
    for t in result["trace"]:
        print(f"  turn {t['turn']}: {t.get('tool_calls') or t.get('content')!r}"[:160])
