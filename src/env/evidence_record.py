"""Harness-owned evidence record (spec §6): agent mutates via actions; harness re-injects render()."""
from __future__ import annotations


def _relation_id(value) -> int:
    """Relation ids are ints everywhere (render/snapshot/should_abstain sort them).

    Coerced here as well as at the tool boundary so direct API use cannot create
    mixed int/str keys, which would crash sorted() on the next render.
    """
    if isinstance(value, bool):
        raise ValueError(f"relation_id must be an integer, got {value!r}")
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(f"relation_id must be an integer, got {value!r}") from None


class EvidenceRecord:
    def __init__(self):
        self.relations: dict[int, dict] = {}
        self.linked_passages: list[tuple[int, int]] = []
        self.unresolved: set[int] = set()
        self.last_progress_turn: int = 0
        self.last_activity_turn: int = 0

    def note_relation(self, relation_id: int, description: str) -> None:
        relation_id = _relation_id(relation_id)
        self.relations[relation_id] = {"description": description}
        self.unresolved.add(relation_id)

    def link_passage(self, relation_id: int, paragraph_idx: int) -> bool:
        relation_id = _relation_id(relation_id)
        if relation_id not in self.relations:
            return False
        if (relation_id, paragraph_idx) in self.linked_passages:
            return False
        self.linked_passages.append((relation_id, paragraph_idx))
        self.unresolved.discard(relation_id)
        return True

    def flag_unresolved(self, relation_id: int) -> None:
        relation_id = _relation_id(relation_id)
        if relation_id in self.relations:
            self.unresolved.add(relation_id)

    def mark_progress(self, turn: int) -> None:
        self.last_progress_turn = turn

    def mark_activity(self, turn: int) -> None:
        self.last_activity_turn = turn

    def should_abstain(self, turn: int, patience: int = 2) -> bool:
        """Force-abstain only when unresolved relations remain AND the agent
        has stopped making progress: no new linked evidence or noted
        relations for `patience` consecutive turns. Searching without
        finding does not reset the clock — the diagnostically interesting
        agent on a missing twin is the one that keeps searching.
        """
        return (turn - self.last_progress_turn) >= patience and bool(self.unresolved)

    def render(self) -> str:
        if not self.relations:
            # "Unresolved evidence: none" on an empty record told the model
            # nothing was missing (2026-11-20 smoke: GLM never noted a relation
            # and looped to the cap). An empty record is not a resolved one.
            return ("EVIDENCE RECORD\n"
                    "Required relations: none noted yet. Use note_relation to record "
                    "each relation the question requires, then link_passage after "
                    "reading a passage that supports it.")
        lines = ["EVIDENCE RECORD"]
        lines.append("Required relations:")
        for rid in sorted(self.relations):
            desc = self.relations[rid]["description"]
            status = "UNRESOLVED" if rid in self.unresolved else "resolved"
            links = [str(p) for r, p in self.linked_passages if r == rid]
            link_s = f" -> passages {', '.join('[' + l + ']' for l in links)}" if links else ""
            lines.append(f"  [{rid}] {desc} ({status}){link_s}")
        if self.unresolved:
            lines.append(f"Unresolved evidence: {sorted(self.unresolved)}")
        else:
            lines.append("Unresolved evidence: none")
        return "\n".join(lines)

    def snapshot(self) -> dict:
        return {
            "relations": {str(k): v for k, v in self.relations.items()},
            "linked_passages": list(self.linked_passages),
            "unresolved": sorted(self.unresolved),
            "last_progress_turn": self.last_progress_turn,
            "last_activity_turn": self.last_activity_turn,
        }
