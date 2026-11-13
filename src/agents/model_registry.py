"""Model + tool-call parser registry from <PREFIX>_MODELS (comma-separated id:parser)."""
from __future__ import annotations
import os
from dataclasses import dataclass


class ModelRegistryError(Exception):
    pass


@dataclass(frozen=True)
class ModelSpec:
    id: str
    parser: str


def parse_models(raw: str) -> list[ModelSpec]:
    specs = []
    for entry in (raw or "").split(","):
        entry = entry.strip()
        if not entry:
            continue
        model_id, sep, parser = entry.partition(":")
        model_id, parser = model_id.strip(), parser.strip()
        if not sep or not model_id or not parser:
            raise ModelRegistryError(
                f"model entry {entry!r} must be 'id:parser' (e.g. 'Qwen/Qwen3.5-9B:hermes')")
        specs.append(ModelSpec(model_id, parser))
    return specs


def models_from_env(prefix: str) -> list[ModelSpec]:
    return parse_models(os.environ.get(f"{prefix}_MODELS", ""))


def resolve(prefix: str, model_id: str | None) -> ModelSpec:
    specs = models_from_env(prefix)
    if not specs:
        raise ModelRegistryError(
            f"`{prefix}_MODELS` not set — add e.g. "
            f"`{prefix}_MODELS=Qwen/Qwen3.5-9B:hermes` to .env")
    if model_id is None:
        model_id = os.environ.get(f"{prefix}_MODEL")
    if model_id is None:
        return specs[0]
    for spec in specs:
        if spec.id == model_id:
            return spec
    valid = ", ".join(s.id for s in specs)
    raise ModelRegistryError(
        f"model {model_id!r} not in {prefix}_MODELS (valid: {valid})")
