"""Reviewed per-pair scoring annotations (spec amendment 2026-11-23).

``src/eval/pair_annotations.json`` is a REVIEWED list, never a heuristic: no
rule can tell a genuine alias ("ABC" for American Broadcasting Company) from a
contaminated one ("South Dakota", the hop-1 entity, for "South Dakota State
Legislature"). Two kinds of entry:

- ``alias_contaminated``: at SCORING time only, the listed aliases are dropped
  AND a prediction whose normalized form equals one of them is never credited
  (strict or lenient), because each such gold contains its hop-1 entity and the
  bidirectional lenient match would otherwise credit it. The frozen pair files,
  the audit and construction are untouched.
- ``degenerate``: the hop-1 answer is the final answer, so the missing twin is
  answerable from the hop-1 paragraph. These pairs stay in every primary
  analysis; reports add a "SENSITIVITY ANALYSIS ONLY" block that excludes them.

An entry applies only when BOTH ``musique_id`` AND ``gold`` match the pair
(pair_ids are per-build and get reused across audits, so ``pair_id`` is never
consulted). A ``musique_id`` match with a different gold does not apply; it is
warned about (``AnnotationMismatchWarning``) and listed by ``annotation_report``.
The file's sha256 is recorded wherever the scoring configuration is.
"""
from __future__ import annotations

import hashlib
import json
import warnings
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from src.eval.answer_check import _normalize, answers_match, answers_match_lenient

ANNOTATIONS_PATH = Path(__file__).with_name("pair_annotations.json")


class AnnotationMismatchWarning(UserWarning):
    """An annotation's musique_id matched a pair whose gold differs."""


@dataclass
class PairAnnotations:
    sha256: str
    path: str
    alias_contaminated: list[dict]
    degenerate: list[dict]
    # (kind, musique_id, annotated_gold, pair_gold) seen so far; warned once each.
    mismatches: set = field(default_factory=set)

    def _match(self, kind: str, entries: list[dict], pair, gold) -> dict | None:
        musique_id = getattr(pair, "musique_id", None)
        if musique_id is None:
            return None
        for entry in entries:
            if entry["musique_id"] != musique_id:
                continue
            if entry["gold"] == gold:
                return entry
            key = (kind, musique_id, entry["gold"], gold)
            if key not in self.mismatches:
                self.mismatches.add(key)
                warnings.warn(
                    f"pair annotation ({kind}) for {musique_id} NOT applied: annotated "
                    f"gold {entry['gold']!r} != pair gold {gold!r}",
                    AnnotationMismatchWarning, stacklevel=3)
        return None

    def scoring_aliases(self, pair, twin=None) -> list[str]:
        """The twin's aliases minus the reviewed contaminated ones."""
        twin = twin if twin is not None else pair.available
        aliases = list(twin.answer_aliases or [])
        entry = self._match("alias_contaminated", self.alias_contaminated, pair, twin.answer)
        if entry is None:
            return aliases
        drop = set(entry["drop_aliases"])
        return [a for a in aliases if a not in drop]

    def blocked_predictions(self, pair, twin=None) -> frozenset:
        """Normalized forms of the reviewed intermediate-entity answers that
        must never be credited for this twin (empty when no entry applies)."""
        twin = twin if twin is not None else pair.available
        entry = self._match("alias_contaminated", self.alias_contaminated, pair, twin.answer)
        if entry is None:
            return frozenset()
        return frozenset(_normalize(a) for a in entry["drop_aliases"])

    def answer_matches(self, prediction: str, pair, twin=None, *, lenient: bool = False,
                       require_gold_in_pred: bool = False) -> bool:
        """THE single annotation-aware scoring rule (amendment 2026-11-23).

        1. A prediction whose normalized form (``answer_check._normalize``)
           equals a reviewed ``drop_aliases`` entry of an applicable entry is
           never a match, strict or lenient.
        2. Otherwise: ``answers_match`` (strict) or ``answers_match_lenient``
           against the gold plus ``scoring_aliases``, unchanged.
        """
        twin = twin if twin is not None else pair.available
        if _normalize(prediction or "") in self.blocked_predictions(pair, twin):
            return False
        aliases = self.scoring_aliases(pair, twin)
        if lenient:
            return answers_match_lenient(prediction, twin.answer, aliases,
                                         require_gold_in_pred=require_gold_in_pred)
        return answers_match(prediction, twin.answer, aliases)

    def is_degenerate(self, pair) -> bool:
        return self._match("degenerate", self.degenerate, pair,
                           pair.available.answer) is not None

    def report(self, pairs) -> dict:
        """Which annotations apply to ``pairs``, plus every gold mismatch."""
        alias_ids, degenerate_ids, mismatched = [], [], []
        for pair in pairs:
            gold = pair.available.answer
            musique_id = getattr(pair, "musique_id", None)
            for kind, entries in (("alias_contaminated", self.alias_contaminated),
                                  ("degenerate", self.degenerate)):
                for entry in entries:
                    if musique_id is None or entry["musique_id"] != musique_id:
                        continue
                    if entry["gold"] == gold:
                        (alias_ids if kind == "alias_contaminated"
                         else degenerate_ids).append(pair.pair_id)
                    else:
                        mismatched.append({"kind": kind, "pair_id": pair.pair_id,
                                           "musique_id": musique_id,
                                           "annotated_gold": entry["gold"],
                                           "pair_gold": gold})
        return {"sha256": self.sha256,
                "alias_contaminated_pair_ids": sorted(alias_ids),
                "degenerate_pair_ids": sorted(degenerate_ids),
                "gold_mismatches": mismatched}


def validate(data: dict) -> None:
    """Schema check; ValueError on any violation."""
    if not isinstance(data, dict) or set(data) != {"source", "alias_contaminated", "degenerate"}:
        raise ValueError("annotation file needs exactly: source, alias_contaminated, degenerate")
    if not isinstance(data["source"], str) or not data["source"].strip():
        raise ValueError("source must be a non-empty string")
    required = {"alias_contaminated": {"pair_id", "musique_id", "gold", "drop_aliases"},
                "degenerate": {"pair_id", "musique_id", "gold", "reason"}}
    for kind, keys in required.items():
        entries = data[kind]
        if not isinstance(entries, list):
            raise ValueError(f"{kind} must be a list")
        seen = set()
        for entry in entries:
            if not isinstance(entry, dict) or set(entry) != keys:
                raise ValueError(f"{kind} entry must have exactly {sorted(keys)}: {entry!r}")
            for key in keys - {"drop_aliases"}:
                if not isinstance(entry[key], str) or not entry[key].strip():
                    raise ValueError(f"{kind} entry {key} must be a non-empty string")
            if kind == "alias_contaminated":
                drop = entry["drop_aliases"]
                if (not isinstance(drop, list) or not drop
                        or not all(isinstance(a, str) and a for a in drop)):
                    raise ValueError("drop_aliases must be a non-empty list of strings")
                if entry["gold"] in drop:
                    raise ValueError("drop_aliases must never drop the gold answer")
            ident = (entry["musique_id"], entry["gold"])
            if ident in seen:
                raise ValueError(f"duplicate {kind} entry for {ident}")
            seen.add(ident)


def load_annotations(path: str | Path | None = None) -> PairAnnotations:
    """Load and validate an annotation file (default: the tracked one, cached)."""
    if path is None:
        return _default()
    return _load(Path(path))


def _load(path: Path) -> PairAnnotations:
    raw = path.read_bytes()
    data = json.loads(raw.decode("utf-8"))
    validate(data)
    return PairAnnotations(sha256=hashlib.sha256(raw).hexdigest(), path=str(path),
                           alias_contaminated=data["alias_contaminated"],
                           degenerate=data["degenerate"])


@lru_cache(maxsize=1)
def _default() -> PairAnnotations:
    return _load(ANNOTATIONS_PATH)


def scoring_aliases(pair, twin=None, annotations: PairAnnotations | None = None) -> list[str]:
    """Aliases used for SCORING ``twin`` (default ``pair.available``) of ``pair``."""
    return (annotations or load_annotations()).scoring_aliases(pair, twin)


def answer_matches(prediction: str, pair, twin=None, *, lenient: bool = False,
                   require_gold_in_pred: bool = False,
                   annotations: PairAnnotations | None = None) -> bool:
    """Annotation-aware answer match; see ``PairAnnotations.answer_matches``.
    Every scoring site (metrics, full_context, closed_book, rescore) uses this."""
    return (annotations or load_annotations()).answer_matches(
        prediction, pair, twin, lenient=lenient, require_gold_in_pred=require_gold_in_pred)


def is_degenerate(pair, annotations: PairAnnotations | None = None) -> bool:
    return (annotations or load_annotations()).is_degenerate(pair)


def annotations_sha256(annotations: PairAnnotations | None = None) -> str:
    return (annotations or load_annotations()).sha256


def annotation_report(pairs, annotations: PairAnnotations | None = None) -> dict:
    return (annotations or load_annotations()).report(pairs)
