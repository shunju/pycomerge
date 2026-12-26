"""pycomerge model."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Iterator



SCHEMA_VERSION = 1


SIDES = ("A", "B")


def read_text(path: Path) -> str:
    """Read strict UTF-8 without newline or BOM normalization."""
    return path.read_bytes().decode("utf-8")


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
    if side not in SIDES:
        raise ValueError("side must be A or B")
    passages = {p["pid"]: p["parts"] for p in model["passages"]}
    choose = lambda _: side
    text = read_parts(model["prefix"], choose) + "".join(
        read_parts(passages[p], choose) for p in model["order"][side]
    )
    if digest(text) != model["sources"][side]:
        raise ValueError(f"Reconstruction digest mismatch for {side}")
    return text


def changes(model: dict) -> dict[int, dict]:
    parts = model["prefix"] + [part for p in model["passages"] for part in p["parts"]]
    result = {p["id"]: p for p in parts if isinstance(p, dict)}
    result.update({m["id"]: m for m in model["moves"]})
    return result


def write_json(path: Path, data: Any) -> None:
    path.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
