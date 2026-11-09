"""Dataclasses for matched question pairs and JSONL (de)serialization."""
from __future__ import annotations
import json
from dataclasses import dataclass, field, asdict
from typing import Literal, Optional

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

def to_jsonl(obj) -> str:
    return json.dumps(asdict(obj), ensure_ascii=False)

def from_jsonl(line: str):
    d = json.loads(line)
    paras = lambda lst: [Paragraph(**p) for p in lst]
    decomp = [DecompositionStep(**s) for s in d["available"]["decomposition"]]
    def twin(t):
        t = dict(t)
        t["paragraphs"] = paras(t["paragraphs"])
        t["distractor"] = Paragraph(**t["distractor"]) if t["distractor"] else None
        t["decomposition"] = decomp
        return Twin(**t)
    return Pair(
        pair_id=d["pair_id"], musique_id=d["musique_id"],
        available=twin(d["available"]), missing=twin(d["missing"]),
        split=d["split"], status=d["status"],
    )
