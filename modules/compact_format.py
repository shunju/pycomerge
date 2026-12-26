"""pycomerge compact format."""
from __future__ import annotations

import json
from pathlib import Path

from .model import SCHEMA_VERSION, SIDES, read_text, reconstruct


def compact_parts(parts: list) -> str:
    def escape(s: str) -> str:
        # Keep actual newlines for readability; escape reserved delimiters and
        # visually ambiguous tabs/CR. JSON alternatives are fully escaped.
        return s.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").replace("\r", "\\r").replace("\t", "\\t")
    return "".join(
        escape(p) if isinstance(p, str) else
        "{" + str(p["id"]) + ":" + json.dumps(p["A"], ensure_ascii=False) +
        "|" + json.dumps(p["B"], ensure_ascii=False) + "}"
        for p in parts
    )


def compact(model: dict) -> str:
    """LLM-facing view; JSON is the authoritative machine-readable format."""
    lines = [
        "Alternatives: {id:\"A reading\"|\"B reading\"}; empty string means absent.",
        "Choose A or B for each numbered change (no version is preferred).",
        "Return JSON [[id, \"A or B\", \"exact selected reading\"], ...].",
        "For moves, quote the selected position string as evidence.",
        "ORDER A: " + " ".join(model["order"]["A"]),
        "ORDER B: " + " ".join(model["order"]["B"]),
    ]
    if model["prefix"]:
        lines += ["PREFIX:", compact_parts(model["prefix"])]
    for p in model["passages"]:
        a, b = (p["lines"][s] for s in SIDES)
        def fmt(r):
            return "-" if r is None else str(r[0]) if r[0] == r[1] else f"{r[0]}-{r[1]}"
        ca, cb = p["line_counts"]["A"], p["line_counts"]["B"]
        grouping = f" ({ca}:{cb} meaningful lines)" if max(ca, cb) > 1 else ""
        lines += [f"{p['pid']}  A:{fmt(a)} B:{fmt(b)}{grouping}", compact_parts(p["parts"])]
        if p["review"]:
            lines += [f"REVIEW {p['pid']}: " + "; ".join(p["review"])]
    for m in model["moves"]:
        lines.append(f"MOVE {m['passage']} " + compact_parts([m]))
    for d in model["dependencies"]:
        lines.append(f"RELATED {d['passage']}: changes {d['ids'][0]} and {d['ids'][1]}")
    return "\n".join(lines) + "\n"


def load_model(path: Path) -> dict:
    model = json.loads(read_text(path))
    if model.get("schema") != SCHEMA_VERSION:
        raise ValueError("Unsupported model schema")
    for side in SIDES:
        reconstruct(model, side)
    return model
