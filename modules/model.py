"""Comparison model primitives, source reconstruction and file helpers."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Iterator

SCHEMA_VERSION = 3
SIDES = ("A", "B", "C", "D")


def presentation_source(model: dict) -> str:
    """Return the presentation label after checking it names an available source."""
    side = model.get("presentation_side")
    if side not in SIDES or side not in model["sources"]:
        raise ValueError("Invalid presentation source")
    return side


def source_labels(model):
    """Read source labels in order from a comparison's source map."""
    sources = model.get("sources")
    if not isinstance(sources, dict):
        raise ValueError("Invalid sources: expected an object")
    sides = list(sources)
    if not 2 <= len(sides) <= 4 or sides != list(SIDES[:len(sides)]):
        raise ValueError("Invalid source labels/order")
    return sides


def read_text(path: Path) -> str:
    """Read strict UTF-8 without newline or BOM normalization."""
    return path.read_bytes().decode("utf-8")


def json_bytes(data: Any) -> bytes:
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def write_json(path: Path, data: Any) -> None:
    path.write_bytes(json_bytes(data))


def digest(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


def counter() -> Iterator[int]:
    i = 1
    while True:
        yield i
        i += 1


def read_parts(parts: list, choose) -> str:
    return "".join(p if isinstance(p, str) else p[choose(p["id"])] for p in parts)


def reconstruct(model: dict, side: str) -> str:
    """Reconstruct a single original, validating its SHA-256 digest."""
    if side not in model["sources"]:
        raise ValueError(f"Unknown source {side}")
    passages = {p["pid"]: p["parts"] for p in model["passages"]}
    choose = lambda _: side
    text = read_parts(model["prefix"], choose) + "".join(
        read_parts(passages[p], choose) for p in model["order"][side]
    )
    if digest(text) != model["sources"][side]:
        raise ValueError(f"Reconstruction digest mismatch for {side}")
    return text


def part_lists(model: dict):
    yield model["prefix"]
    for passage in model["passages"]:
        yield passage["parts"]


def changes(model: dict) -> dict[str, dict]:
    """Index individual textual occurrences and joint move decisions."""
    result = {p["id"]: p for parts in part_lists(model) for p in parts if isinstance(p, dict)}
    result.update({m["id"]: m for m in model["presence"]})
    result.update({m["id"]: m for m in model["moves"]})
    return result


def fingerprint(model: dict) -> str:
    return digest(json.dumps(model, sort_keys=True, ensure_ascii=False, separators=(",", ":")))
