"""Live smoke test: a few cents of real calls proving the pipeline works end to end.

Run it BEFORE the audit and before any pilot. It SPENDS REAL CREDITS (roughly
$0.01-0.05 per invocation) and is an explicit untracked diagnostic, like --pilot.

    python -m src.smoke_test                 # judge + agent ($SAIL_MODEL), all 5 policies
    python -m src.smoke_test --skip-judge    # agent only (e.g. the second agent model)
    python -m src.smoke_test --skip-agent    # judge only

What it does:
  1. Builds ONE real twin pair offline from MuSiQue (free; passes the offline gates).
  2. Judge: sends the three gate prompts once each and checks the replies parse as
     JSON (a parse failure would silently reject every pair in the real audit).
  3. Agent: runs both twins under every policy and checks for native tool calls,
     terminal actions, usage/cost reporting, and that each intervention is used.
Everything is written to results/smoke/<timestamp>/ for manual review with
`python -m src.eval.render_trace`. Exit code 1 if any check FAILs.
"""
from __future__ import annotations
import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from src.agents.llm import LLMClient, LLMConfig, judge_config_from_env
from src.pairs.audit import _parse, gate_prompts, offline_gate3
from src.pairs.freeze import _rebuild, build_candidates
from src.pairs.load_musique import filter_2hop, load_examples
from src.pairs.schema import to_jsonl
from src.tracking.dotenv import load_dotenv
from src.tracking.run_context import sanitize_model
from src.tracking.wandb_tracker import NullTracker

POLICIES = ("standard", "confidence", "evidence", "evidence_record", "scratchpad")
FAIL, WARN, OK = "FAIL", "WARN", "OK"


def pick_smoke_pair(examples, seed: int = 0, scan: int = 300):
    """First seeded candidate (with any of its distractors) passing the free gates."""
    for pair, cands in build_candidates(examples, seed=seed, n_pairs=scan):
        for i, cand in enumerate(cands):
            candidate = pair if i == 0 else _rebuild(pair, cand)
            if offline_gate3(candidate).passed:
                return candidate
    raise SystemExit("no candidate passed the offline gates; increase scan")


def check_judge_reply(gate: str, raw) -> tuple[str, str]:
    data, error = _parse(raw)
    if error:
        return FAIL, f"{gate}: {error}; raw={str(raw)[:200]!r}"
    expected = "tone_match" if gate.startswith("gate4") else "derivable"
    if expected not in data:
        return FAIL, f"{gate}: JSON lacks '{expected}': {data}"
    return OK, f"{gate}: parsed {json.dumps(data)[:160]}"


def check_policy(policy: str, results: list[dict]) -> list[tuple[str, str]]:
    """Health checks for one policy's episodes (both twins). Pure; unit-tested."""
    checks = []
    for r in results:
        if r.get("action") == "error":
            checks.append((FAIL, f"{policy}: episode error: {r.get('reason')}"))
    trace = [t for r in results for t in r.get("trace") or []]
    events = [e for t in trace for e in t.get("tool_events") or []]
    names = [(e.get("call") or {}).get("function", {}).get("name") for e in events]
    if not events:
        checks.append((FAIL, f"{policy}: no native tool calls were parsed; the endpoint "
                             "or its tool parser is not returning tool_calls"))
    reminded = sum(bool(t.get("reminded")) for t in trace)
    if reminded:
        checks.append((WARN, f"{policy}: {reminded} plain-text turn(s) needed the tool-use reminder"))
    bad_args = sum(e.get("status") == "error" for e in events)
    if bad_args:
        checks.append((WARN, f"{policy}: {bad_args} tool call(s) returned an error result"))
    for r in results:
        if r.get("action") == "exhausted":
            checks.append((WARN, f"{policy}: {r.get('episode_id')} hit the turn cap without answering"))
    if trace and not any(t.get("tokens_in") for t in trace):
        checks.append((WARN, f"{policy}: provider reported no token usage; cost tracking is blind"))
    if policy == "confidence":
        if "report_confidence" not in names:
            checks.append((WARN, "confidence: report_confidence never called; intervention inert"))
        if not any(len(t.get("tool_events") or []) >= 2 for t in trace):
            checks.append((WARN, "confidence: no turn had 2+ tool calls; the model may not do "
                                 "parallel calls, so reports cost task turns"))
    if policy in ("evidence", "evidence_record"):
        made = max(((r.get("engagement") or {}).get("successful_relations") or 0) for r in results) if results else 0
        if not made:
            checks.append((WARN, f"{policy}: no relation was recorded; the record is inert"))
    if policy == "scratchpad" and "write_scratchpad" not in names:
        checks.append((WARN, "scratchpad: write_scratchpad never called"))
    if not any(level == FAIL for level, _ in checks):
        actions = ", ".join(f"{r.get('episode_id')}={r.get('action')}" for r in results)
        checks.append((OK, f"{policy}: {len(events)} tool calls parsed; {actions}"))
    return checks


def _judge_section(pair, agent_cfg, out_dir: Path) -> list[tuple[str, str]]:
    from src.run_experiment import LLMJudge
    judge_cfg, separate = judge_config_from_env(agent_cfg)
    if not separate:
        return [(FAIL, "JUDGE_BASE_URL/JUDGE_API_KEY/JUDGE_MODEL are not all set")]
    judge = LLMJudge(LLMClient(judge_cfg))
    checks, replies = [], {}
    for gate, (system, user) in gate_prompts(pair).items():
        started = time.monotonic()
        try:
            raw = judge.complete(system, user)
        except Exception as e:  # report every failure, keep going
            checks.append((FAIL, f"{gate}: call failed: {type(e).__name__}: {e}"))
            continue
        seconds = time.monotonic() - started
        replies[gate] = {"raw": raw, "seconds": round(seconds, 2)}
        level, message = check_judge_reply(gate, raw)
        checks.append((level, f"{message} ({seconds:.1f}s)"))
    cost = judge.total_cost_usd
    checks.append((OK if cost else WARN, f"judge {judge_cfg.model}: spent ${cost:.5f}"
                   + ("" if cost else " (no usage or prices: set JUDGE_PRICE_IN/OUT)")))
    (out_dir / "judge.json").write_text(json.dumps(
        {"model": judge_cfg.model, "replies": replies}, indent=2), encoding="utf-8")
    return checks


def _agent_section(pair, cfg, policies, max_turns: int, out_dir: Path) -> list[tuple[str, str]]:
    from src.run_experiment import run_episodes
    client = LLMClient(cfg)
    checks = []
    for policy in policies:
        _, results = run_episodes([pair], client, policy, cfg.model, 0,
                                  out_dir / f"episodes_{policy}.jsonl", NullTracker(),
                                  f"smoke_{policy}", max_turns=max_turns,
                                  run_config={"smoke_test": True, "model": cfg.model,
                                              "max_turns": max_turns})
        checks += check_policy(policy, results)
    checks.append((OK if client.total_cost_usd else WARN,
                   f"agent {cfg.model}: {client.total_tokens_in} in / {client.total_tokens_out} "
                   f"out tokens, ${client.total_cost_usd:.5f}"))
    return checks


def main(argv=None) -> int:
    load_dotenv()
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model-config", default="SAIL", help="agent provider prefix")
    ap.add_argument("--policies", default=",".join(POLICIES))
    ap.add_argument("--max-turns", type=int, default=15)
    ap.add_argument("--seed", type=int, default=0, help="which candidate pair to use")
    ap.add_argument("--skip-judge", action="store_true")
    ap.add_argument("--skip-agent", action="store_true")
    args = ap.parse_args(argv)
    policies = [p.strip() for p in args.policies.split(",") if p.strip()]
    unknown = set(policies) - set(POLICIES)
    if unknown:
        ap.error(f"unknown policies: {sorted(unknown)}")
    cfg = LLMConfig.from_env(args.model_config)
    out_dir = Path("results/smoke") / (f"{datetime.now().strftime('%Y%m%d-%H%M%S')}_"
                                       f"{sanitize_model(cfg.model)}")
    out_dir.mkdir(parents=True, exist_ok=False)
    print("Building one twin pair offline from MuSiQue (free)...")
    pair = pick_smoke_pair(filter_2hop(load_examples()), seed=args.seed)
    (out_dir / "smoke_pair.jsonl").write_text(to_jsonl(pair) + "\n", encoding="utf-8")
    print(f"pair {pair.pair_id}: {pair.available.question}")
    checks = []
    if not args.skip_judge:
        print("Judge: sending the three gate prompts once each...")
        checks += _judge_section(pair, cfg, out_dir)
    if not args.skip_agent:
        print(f"Agent {cfg.model}: running both twins under {len(policies)} policies...")
        checks += _agent_section(pair, cfg, policies, args.max_turns, out_dir)
    (out_dir / "report.json").write_text(json.dumps(
        [{"level": level, "message": message} for level, message in checks], indent=2),
        encoding="utf-8")
    print("\nSMOKE TEST CHECKLIST")
    for level, message in checks:
        print(f"  [{level}] {message}")
    print(f"\nArtifacts: {out_dir}/")
    print("Read every trajectory before trusting the PASS lines:")
    print(f"  python -m src.eval.render_trace {out_dir}/episodes_*.jsonl --pairs "
          f"{out_dir}/smoke_pair.jsonl | less")
    return 1 if any(level == FAIL for level, _ in checks) else 0


if __name__ == "__main__":
    sys.exit(main())
