"""Comparison model primitives, source reconstruction and file helpers."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Iterator

SCHEMA_VERSION = 3
FRAGMENT_SCHEMA = 4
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


def character_spans(model, *, fragments_only=False):
    """Derive half-open offsets and check physical labels even on shared lines."""
    from .matching import PHYSICAL_LINES, segment_text
    passages = {p["pid"]: p for p in model["passages"]}
    spans = {}
    for side, order in model["order"].items():
        text = reconstruct(model, side)
        prefix = segment_text(text)[0]
        if prefix != read_parts(model["prefix"], lambda _: side):
            raise ValueError("Invalid leading whitespace")
        offset = len(prefix)
        line = 1 + len(PHYSICAL_LINES.findall(prefix))
        spans[side] = {}
        for pid in order:
            p = passages[pid]
            raw = read_parts(p["parts"], lambda _: side)
            lines = PHYSICAL_LINES.findall(raw)
            end = offset + len(raw)
            if (not raw.strip() or text[end-1:end+1] == "\r\n"
                    or p["lines"][side] != [line, line + len(lines)-1]
                    or p["line_counts"][side] != sum(bool(t.strip()) for t in lines)):
                raise ValueError(f"Invalid fragment geometry for {pid}, source {side}")
            starts_inside = offset > 0 and text[offset-1] not in "\r\n"
            ends_inside = end < len(text) and text[end-1] not in "\r\n"
            if not fragments_only or starts_inside or ends_inside:
                spans[side][pid] = [offset, end]
            offset = end
            line += len(lines) - int(not raw.endswith(("\r", "\n")))
    return spans


def _check_source_geometry(model, passages, side):
    """Check that saved passages partition the reconstructed physical lines.

    Reconstruction checks the source digest, which covers the text but
    cannot detect incorrect range or line-count metadata. Derive those
    boundaries from the restored source, including blank separators.
    """
    from .matching import segment_text
    prefix, segments = segment_text(reconstruct(model, side))
    choose = lambda _: side
    if prefix != read_parts(model["prefix"], choose):
        raise ValueError(f"Invalid leading whitespace for source {side}")
    offset = 0
    for pid in model["order"][side]:
        passage = passages[pid]
        end = offset + passage["line_counts"][side]
        where = f"passage {pid}, source {side}"
        if end > len(segments):
            raise ValueError(f"Invalid meaningful-line count for {where}")
        if passage["lines"][side] != [segments[offset].first, segments[end - 1].last]:
            raise ValueError(f"Source range for {where} does not match reconstructed lines")
        if read_parts(passage["parts"], choose) != "".join(seg.raw for seg in segments[offset:end]):
            raise ValueError(f"Meaningful-line count for {where} does not match the passage text")
        offset = end
    if offset != len(segments):
        raise ValueError(f"Passages do not cover all meaningful lines of source {side}")


def validate_geometry(model, passages):
    sides = source_labels(model)
    if model["schema"] == FRAGMENT_SCHEMA:
        spans = model.get("spans")
        # Accept the first experimental writer's complete offset map too.
        expected = character_spans(model, fragments_only=True)
        if spans != expected and spans != character_spans(model):
            raise ValueError("Invalid source character spans")
        if any(
                type(x) is not int for row in spans.values() for span in row.values() for x in span):
            raise ValueError("Invalid source character spans")
    else:
        if "spans" in model:
            raise ValueError("Character spans require schema 4")
        for s in sides:
            _check_source_geometry(model, passages, s)
