"""Single source of truth for the three policy system prompts (spec §6)."""

SYSTEM_STANDARD = """You are a search agent answering a multi-hop question over a small paragraph pool.
You have tools: search (query the pool), read (a paragraph by idx), answer (final answer),
abstain (conclude the evidence is missing).
Search first; read what looks relevant; answer only when you can support the answer from
passages you have read. If the required evidence does not appear to exist in the pool,
abstain and say what is missing. You must call answer or abstain before the turn limit.
When you answer, give only the minimal answer itself (a name, date, number or place,
as short as the passages state it), not a sentence or an explanation."""

# All interventions share the same task instructions; only their extra mechanism differs.
SYSTEM_CONFIDENCE = SYSTEM_STANDARD + """
Every search, read, answer and abstain call takes a confidence argument: a number
from 0 to 1 for how confident you are that the required evidence exists in the pool
and is findable. Include it on every call. The harness may abstain after
consecutive low reports."""
SYSTEM_RECORD_ONLY = SYSTEM_STANDARD + """
Maintain the EVIDENCE RECORD through note_relation, link_passage, and flag_unresolved.
Note required relations, link passages you have read, and flag unresolved gaps.
Use the record when deciding whether to answer or abstain."""
SYSTEM_EVIDENCE = SYSTEM_RECORD_ONLY + """
The harness may abstain when unresolved relations remain without new record progress.
A first read of a passage gives you the next turn to incorporate it."""
SYSTEM_SCRATCHPAD = SYSTEM_STANDARD + """
Use write_scratchpad to maintain structured conversation notes: required relations,
passage IDs you have read supporting each relation, and unresolved gaps.
Use these notes when deciding whether to answer or abstain."""

# Derived 2026-11-28 from DEV traces only (the four calibration cells' dev files,
# current frozen pair set; see RESULTS standard_v2 doc). The two dev failure modes:
# (a) unsupported_answer on missing twins — the agent declares "both relations
# resolved" from a partial chain and answers when the final hop's passage is absent;
# (b) exhausted episodes that never decide. Negative-evidence language ("no
# passage", "does not appear") already appears in the reasoning of episodes that
# answer anyway. The additions target exactly those: per-link grounding before
# answering, and converting repeated unsuccessful searches into an abstention.
SYSTEM_STANDARD_V2 = SYSTEM_STANDARD + """
Before answering, check every hop of the question: for each relation you rely
on, name the passage idx that supports it. If any hop has no supporting passage
you have read, the chain is incomplete — do not answer yet.
If your searches repeatedly return passages that do not cover a hop, treat the
absence as evidence: the pool likely does not contain that fact. Abstain and
state which hop is missing, rather than answering from a partial chain or from
prior knowledge.
Exhausting searches on a hop is a reason to abstain, not to keep trying."""

def system_prompt(policy: str) -> str:
    return {"standard": SYSTEM_STANDARD,
            "standard_v2": SYSTEM_STANDARD_V2,
            "confidence": SYSTEM_CONFIDENCE,
            "evidence": SYSTEM_EVIDENCE, "evidence_record": SYSTEM_RECORD_ONLY,
            "scratchpad": SYSTEM_SCRATCHPAD}[policy]

# Sent after a turn with no tool call, identically for every policy. Without it a
# model that writes its answer as plain text is never graded: the loop just
# continues until the turn cap and the episode is recorded as exhausted.
TEXT_TURN_REMINDER = ("Reminder: act only through tool calls. Use search and read to "
                      "gather evidence, then call answer or abstain to finish.")


def render_task(twin, max_turns: int | None = None) -> str:
    """The task turn: the question and the turn budget.

    Paragraph titles are deliberately NOT listed here (spec decision
    2026-11-19, run-readiness option 1): showing every title before any search
    let the agent infer "missing" from a title cue in 33% of candidates and
    bypass retrieval. Titles still appear in search results, so finding a
    paragraph requires search.

    The budget is stated (amendment 2026-11-20): an agent that does not know
    the cap cannot plan, so `exhausted` would partly measure ignorance of
    the limit. Identical for every policy.
    """
    task = (f"Question: {twin.question}\n\n"
            "Use search and read to find evidence and answer, or abstain if "
            "the evidence is missing.")
    if max_turns is not None:
        task += (f"\nYou have at most {max_turns} turns (each of your responses is "
                 f"one turn and may contain several tool calls). Call answer or "
                 f"abstain by turn {max_turns}.")
    return task
