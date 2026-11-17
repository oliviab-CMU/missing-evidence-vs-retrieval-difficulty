"""Assemble available/missing twin pools from a MuSiQue example + distractor (spec §1, §3, §4)."""
from __future__ import annotations
import copy
from src.pairs.load_musique import MusiqueExample
from src.pairs.distractor import DistractorCandidate
from src.pairs.schema import Pair, Twin

def build_pair(ex: MusiqueExample, distractor: DistractorCandidate,
               pair_id: str, split: str) -> Pair:
    bridge_idx = ex.decomposition[1].paragraph_support_idx
    if any((p.title, p.text) == (distractor.paragraph.title, distractor.paragraph.text) for p in ex.paragraphs):
        raise ValueError("replacement duplicates a paragraph in the target pool")
    bridge_pos = next(i for i, p in enumerate(ex.paragraphs) if p.idx == bridge_idx)
    available = Twin(
        condition="available", question=ex.question, answer=ex.answer,
        answer_aliases=list(ex.answer_aliases), paragraphs=copy.deepcopy(ex.paragraphs),
        removed_paragraph_idx=None, distractor=None,
        decomposition=copy.deepcopy(ex.decomposition),
    )
    # missing twin: distractor takes the bridge's slot (same idx) so ordering/size persist
    slot_par = copy.deepcopy(distractor.paragraph)
    slot_par.idx = bridge_idx
    missing_paras = copy.deepcopy(ex.paragraphs)
    missing_paras[bridge_pos] = slot_par
    missing = Twin(
        condition="missing", question=ex.question, answer=ex.answer,
        answer_aliases=list(ex.answer_aliases), paragraphs=missing_paras,
        removed_paragraph_idx=bridge_idx, distractor=slot_par,
        decomposition=copy.deepcopy(ex.decomposition),
    )
    return Pair(pair_id=pair_id, musique_id=ex.id, available=available,
                missing=missing, split=split, status="candidate",
                construction={"distractor_source": distractor.source, "rationale": distractor.rationale})
