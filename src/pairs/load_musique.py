"""Load MuSiQue answerable config, normalize, filter to clean 2-hop."""
from __future__ import annotations
import json, os, hashlib
from dataclasses import dataclass
from pathlib import Path
from src.pairs.schema import Paragraph, DecompositionStep

CACHE = Path.home() / ".cache" / "musique" / "answerable.jsonl"

@dataclass
class MusiqueExample:
    id: str
    question: str
    answer: str
    answer_aliases: list[str]
    decomposition: list[DecompositionStep]
    paragraphs: list[Paragraph]

def _normalize(row) -> MusiqueExample:
    return MusiqueExample(
        id=row["id"],
        question=row["question"],
        answer=row["answer"],
        answer_aliases=row.get("answer_aliases") or [],
        decomposition=[DecompositionStep(id=s["id"], question=s["question"], answer=s["answer"],
                                         paragraph_support_idx=s["paragraph_support_idx"])
                       for s in row["question_decomposition"]],
        paragraphs=[Paragraph(idx=p["idx"], title=p["title"], text=p["paragraph_text"],
                              is_supporting=p.get("is_supporting", False))
                    for p in row["paragraphs"]],
    )

def load_examples(cache_dir: str | None = None) -> list[MusiqueExample]:
    cache = Path(cache_dir) / "answerable.jsonl" if cache_dir else CACHE
    if not cache.exists():
        from datasets import load_dataset
        cache.parent.mkdir(parents=True, exist_ok=True)
        ds = load_dataset("bdsaglam/musique", "answerable", split="train")
        with open(cache, "w", encoding="utf-8") as f:
            for row in ds:
                f.write(json.dumps(dict(row), ensure_ascii=False) + "\n")
    with open(cache, encoding="utf-8") as f:
        return [_normalize(json.loads(line)) for line in f]

def filter_2hop(examples: list[MusiqueExample]) -> list[MusiqueExample]:
    out = []
    for e in examples:
        if len(e.decomposition) != 2:
            continue
        by_idx = {p.idx: p for p in e.paragraphs}
        ok = True
        for s in e.decomposition:
            if s.paragraph_support_idx is None:
                ok = False; break
            p = by_idx.get(s.paragraph_support_idx)
            if p is None or not p.is_supporting:
                ok = False; break
        if ok:
            out.append(e)
    return out
