"""Dataclasses for matched question pairs and JSONL (de)serialization."""
from __future__ import annotations
import json, warnings
from dataclasses import dataclass, asdict, field
from typing import Literal, Optional

SCHEMA_VERSION = "1"

@dataclass
class Paragraph:
    idx: int
    title: str
    text: str
    is_supporting: bool

@dataclass
class DecompositionStep:
    id: int
    question: str
    answer: str
    paragraph_support_idx: int

@dataclass
class Twin:
    condition: Literal["available", "missing"]
    question: str
    answer: str
    answer_aliases: list[str]
    paragraphs: list[Paragraph]
    removed_paragraph_idx: Optional[int]
    distractor: Optional[Paragraph]
    decomposition: list[DecompositionStep]

@dataclass
class Pair:
    pair_id: str
    musique_id: str
    available: Twin
    missing: Twin
    split: Literal["dev", "heldout"]
    status: Literal["candidate", "audited", "frozen", "rejected"]
    # Frozen pairs are a durable artifact: every record carries the schema version
    # it was written under so readers can detect incompatible serializations.
    schema_version: str = SCHEMA_VERSION
    construction: dict = field(default_factory=dict)
    # Difficulty stratification for frozen pairs: True when any grounded
    # sub-question support rank is outside the BM25 top-5 (see audit.is_hard).
    # None on candidates. Defaulted so records written before the field existed
    # still deserialize.
    hard: Optional[bool] = None

def to_jsonl(obj) -> str:
    d = asdict(obj)
    if d.get("hard") is None:
        # Records frozen before the `hard` field existed carry no `hard` key,
        # and `from_jsonl` leaves it None. Emitting an explicit null would
        # break round-trip fidelity and shift `pairs_digest`, so a None is
        # written back as an omission, exactly as the audit froze it.
        d.pop("hard", None)
    return json.dumps(d, ensure_ascii=False)

def from_jsonl(line: str):
    d = json.loads(line)
    paras = lambda lst: [Paragraph(**p) for p in lst]
    def twin(t):
        t = dict(t)
        t["paragraphs"] = paras(t["paragraphs"])
        t["distractor"] = Paragraph(**t["distractor"]) if t["distractor"] else None
        t["decomposition"] = [DecompositionStep(**s) for s in t["decomposition"]]
        return Twin(**t)
    version = str(d.get("schema_version", SCHEMA_VERSION))
    if version != SCHEMA_VERSION:
        warnings.warn(
            f"pair {d.get('pair_id')!r} has schema_version {version!r}, "
            f"reader expects {SCHEMA_VERSION!r}", stacklevel=2)
    return Pair(
        schema_version=version, construction=d.get("construction", {}),
        pair_id=d["pair_id"], musique_id=d["musique_id"],
        available=twin(d["available"]), missing=twin(d["missing"]),
        split=d["split"], status=d["status"], hard=d.get("hard"),
    )
