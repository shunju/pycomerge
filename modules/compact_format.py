"""Lossless version-2 compact text grammar, independent of JSON file storage."""
from __future__ import annotations

import json
from pathlib import Path
import re

from .model import SCHEMA_VERSION, SIDES, presentation_source, reconstruct, read_text

MAGIC = "pycomerge 2"
ID = re.compile(r"[1-9][0-9]*(?:\.[1-9][0-9]*)?")
PID = re.compile(r"P[0-9]{3,}")
DECODER = json.JSONDecoder()
ESCAPES = {"\\": "\\", "{": "{", "}": "}", "n": "\n", "r": "\r", "t": "\t"}


def j(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def escape_shared(text: str) -> str:
    reverse = {value: key for key, value in ESCAPES.items()}
    return "".join("\\" + reverse[c] if c in reverse else
                   f"\\u{ord(c):04x}" if ord(c) < 32 or ord(c) == 127 else c
                   for c in text)


def encode_parts(parts: list) -> str:
    return "".join(escape_shared(p) if isinstance(p, str) else
                   "{" + p["id"] + ":" + j(p["A"]) + "|" + j(p["B"]) + "}"
                   for p in parts)


def fmt_range(span):
    if span is None:
        return "-"
    a, b = span
    return str(a) if a == b else f"{a}-{b}"


def compact(model: dict) -> str:
    """Encode a complete lossless compact comparison."""
    omitted = {"prefix", "passages", "order", "backbone", "moves", "dependencies", "groups"}
    metadata = {k: v for k, v in model.items() if k not in omitted}
    result = [MAGIC, "META " + j(metadata)]
    for s in SIDES:
        result.append(f"ORDER {s}: " + " ".join(model["order"][s]))
    result += ["BACKBONE: " + " ".join(model["backbone"]),
               "PREFIX\t" + encode_parts(model["prefix"])]
    for p in model["passages"]:
        a, b = (fmt_range(p["lines"][s]) for s in SIDES)
        counts = ":".join(str(p["line_counts"][s]) for s in SIDES)
        result.extend((
            f"{p['pid']} A:{a} B:{b} {counts} {j(p['similarity'])} {j(p['weight'])}",
            encode_parts(p["parts"]),
            "",
        ))
        if p["review"]:
            result.append(f"REVIEW {p['pid']} " + j(p["review"]))
    for move in model["moves"]:
        result.append("MOVE " + "+".join(move["passages"]) + "\t" + encode_parts([move]))
    for dep in model["dependencies"]:
        result.append("RELATED " + dep["passage"] + " " + " ".join(dep["ids"]))
    for group, members in model["groups"].items():
        result.append("GROUP " + group + " " + " ".join(members))
    return "\n".join(result) + "\n"


def validate_model(model):
    """Check core v2 structural invariants, references and original hashes."""
    if not isinstance(model, dict) or model.get("schema") != SCHEMA_VERSION:
        raise ValueError("Unsupported model schema")
    presentation_source(model)
    passages = {p["pid"]: p for p in model["passages"]}
    if len(passages) != len(model["passages"]) or any(
        not isinstance(pid, str) or not PID.fullmatch(pid) for pid in passages
    ):
        raise ValueError("Invalid or duplicate passage IDs")
    for s in SIDES:
        order = model["order"][s]
        required = {p for p, r in passages.items() if r["lines"][s] is not None}
        if len(set(order)) != len(order) or set(order) != required:
            raise ValueError(f"Invalid passage order {s}")
    parts = model["prefix"] + [part for p in model["passages"] for part in p["parts"]]
    textual = [p for p in parts if isinstance(p, dict)]
    variants = textual + model["moves"]
    ids = {p["id"] for p in variants}
    if len(ids) != len(variants) or not all(isinstance(i, str) and ID.fullmatch(i) for i in ids):
        raise ValueError("Invalid or duplicate change IDs")
    common = set(model["order"]["A"]) & set(model["order"]["B"])
    backbone = model["backbone"]
    if len(set(backbone)) != len(backbone) or not set(backbone) <= common:
        raise ValueError("Invalid backbone")
    for s in SIDES:
        if [p for p in model["order"][s] if p in set(backbone)] != backbone:
            raise ValueError("Backbone order mismatch")
    moved = [p for m in model["moves"] for p in m["passages"]]
    if set(moved) != common - set(backbone) or len(moved) != len(set(moved)):
        raise ValueError("Invalid move coverage")
    for move in model["moves"]:
        group = move["passages"]
        if not group:
            raise ValueError("Empty move group")
        for s in SIDES:
            order = model["order"][s]
            start = order.index(group[0])
            if order[start:start + len(group)] != group:
                raise ValueError("Noncontiguous move group")
    text_lookup = {p["id"]: p for p in textual}
    members_seen = set()
    for group, members in model["groups"].items():
        if not ID.fullmatch(group) or "." in group or group in ids or len(members) < 2:
            raise ValueError("Invalid group ID")
        if members != [f"{group}.{i}" for i in range(1, len(members) + 1)]:
            raise ValueError("Invalid group member IDs")
        if not set(members) <= text_lookup.keys() or members_seen & set(members):
            raise ValueError("Unknown or duplicate group members")
        if len({(text_lookup[m]["A"], text_lookup[m]["B"]) for m in members}) != 1:
            raise ValueError("Group alternatives differ")
        members_seen.update(members)
    if {i for i in ids if "." in i} != members_seen:
        raise ValueError("Unregistered group member")
    for dep in model["dependencies"]:
        if dep["passage"] not in passages or not set(dep["ids"]) <= text_lookup.keys():
            raise ValueError("Invalid dependency")
    for s in SIDES:
        reconstruct(model, s)


def load_model(path: Path) -> dict:
    text = read_text(path)
    model = json.loads(text)
    validate_model(model)
    return model
