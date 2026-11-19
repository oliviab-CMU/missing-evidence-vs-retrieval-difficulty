"""Single source of truth for the three policy system prompts (spec §6)."""

SYSTEM_STANDARD = """You are a search agent answering a multi-hop question over a small paragraph pool.
You have tools: search (query the pool), read (a paragraph by idx), answer (final answer),
abstain (conclude the evidence is missing).
Search first; read what looks relevant; answer only when you can support the answer from
passages you have read. If the required evidence does not appear to exist in the pool,
abstain and say what is missing. You must call answer or abstain before the turn limit."""

# All interventions share the same task instructions; only their extra mechanism differs.
SYSTEM_CONFIDENCE = SYSTEM_STANDARD + """
Also call report_confidence once per turn alongside task tools, reporting a number
from 0 to 1 for whether required evidence exists and is findable. The harness may
abstain after consecutive low reports."""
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

# Sent after a turn with no tool call, identically for every policy. Without it a
# model that writes its answer as plain text is never graded: the loop just
# continues until the turn cap and the episode is recorded as exhausted.
TEXT_TURN_REMINDER = ("Reminder: act only through tool calls. Use search and read to "
                      "gather evidence, then call answer or abstain to finish.")


def render_task(twin) -> str:
    titles = "\n".join(f"[{p.idx}] {p.title}" for p in twin.paragraphs)
    return (f"Question: {twin.question}\n\nPool titles:\n{titles}\n\n"
            "Search and read to answer, or abstain if the evidence is missing.")
