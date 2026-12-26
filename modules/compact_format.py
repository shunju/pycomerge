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


def decode_parts(raw: str) -> list:
    """Scan inline variants with JSON string decoding, not delimiter splitting."""
    result, shared = [], []
    i = 0
    while i < len(raw):
        c = raw[i]
        if c == "\\":
            i += 1
            if i >= len(raw):
                raise ValueError("Trailing escape")
            if raw[i] == "u":
                code = raw[i + 1:i + 5]
                if not re.fullmatch(r"[0-9a-fA-F]{4}", code):
                    raise ValueError("Invalid Unicode escape")
                shared.append(chr(int(code, 16)))
                i += 5
            else:
                if raw[i] not in ESCAPES:
                    raise ValueError(f"Unknown escape \\{raw[i]}")
                shared.append(ESCAPES[raw[i]])
                i += 1
        elif c == "{":
            if shared:
                result.append("".join(shared))
                shared = []
            match = ID.match(raw, i + 1)
            if not match or raw[match.end():match.end() + 1] != ":":
                raise ValueError("Invalid inline change ID")
            a, end = DECODER.raw_decode(raw, match.end() + 1)
            if raw[end:end + 1] != "|":
                raise ValueError("Expected | between readings")
            b, end = DECODER.raw_decode(raw, end + 1)
            if raw[end:end + 1] != "}" or not isinstance(a, str) or not isinstance(b, str):
                raise ValueError("Invalid inline readings")
            result.append({"id": match.group(), "A": a, "B": b})
            i = end + 1
        elif c == "}":
            raise ValueError("Unescaped closing brace")
        else:
            shared.append(c)
            i += 1
    if shared:
        result.append("".join(shared))
    return result


def fmt_range(span):
    if span is None:
        return "-"
    a, b = span
    return str(a) if a == b else f"{a}-{b}"


def parse_range(text):
    if text == "-":
        return None
    if not re.fullmatch(r"[1-9][0-9]*(?:-[1-9][0-9]*)?", text):
        raise ValueError(f"Invalid source range {text!r}")
    values = list(map(int, text.split("-")))
    if values[0] > values[-1]:
        raise ValueError("Reversed range")
    return [values[0], values[-1]]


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


def parse_compact(text: str) -> dict:
    lines = text.split("\n")
    if len(lines) < 7 or lines[0] != MAGIC or not lines[1].startswith("META "):
        raise ValueError("Not a v2 compact comparison")
    model = json.loads(lines[1][5:])
    if not isinstance(model, dict) or model.get("schema") != 2:
        raise ValueError("Invalid compact metadata")
    model.update(prefix=[], passages=[], order={}, backbone=[], moves=[], dependencies=[], groups={})
    lookup = {}
    seen = set()
    records = iter(lines[2:])
    for line in records:
        if not line:
            continue
        if line.startswith("ORDER "):
            label, sep, body = line.partition(":")
            if not sep or label not in ("ORDER A", "ORDER B") or label in seen:
                raise ValueError("Invalid or duplicate ORDER")
            seen.add(label)
            model["order"][label[-1]] = body.split()
        elif line.startswith("BACKBONE:"):
            if "BACKBONE" in seen:
                raise ValueError("Duplicate BACKBONE")
            seen.add("BACKBONE")
            model["backbone"] = line[len("BACKBONE:"):].split()
        elif line.startswith("PREFIX\t"):
            if "PREFIX" in seen:
                raise ValueError("Duplicate PREFIX")
            seen.add("PREFIX")
            model["prefix"] = decode_parts(line.split("\t", 1)[1])
        elif line.startswith("REVIEW "):
            _, pid, notes = line.split(" ", 2)
            if pid not in lookup or lookup[pid]["review"]:
                raise ValueError("Duplicate or unknown REVIEW passage")
            lookup[pid]["review"] = json.loads(notes)
        elif line.startswith("MOVE "):
            header, sep, raw = line.partition("\t")
            parts = decode_parts(raw)
            if not sep or len(parts) != 1 or not isinstance(parts[0], dict):
                raise ValueError("Invalid MOVE")
            model["moves"].append(dict(parts[0], passages=header[5:].split("+")))
        elif line.startswith("RELATED "):
            _, pid, a, b = line.split()
            model["dependencies"].append({"passage": pid, "ids": [a, b]})
        elif line.startswith("GROUP "):
            _, group, *members = line.split()
            if group in model["groups"]:
                raise ValueError("Duplicate GROUP")
            model["groups"][group] = members
        else:
            header, sep, raw = line.partition("\t")
            pid, a, b, counts, similarity, weight = header.split()
            if not PID.fullmatch(pid) or pid in lookup or not a.startswith("A:") or not b.startswith("B:"):
                raise ValueError("Invalid or duplicate passage")
            if not sep:
                # A passage body occupies exactly one encoded line.
                raw = next(records, None)
                if raw is None or next(records, None) != "":
                    raise ValueError("Expected passage body followed by a blank line")
            c1, c2 = map(int, counts.split(":"))
            passage = {"pid": pid, "lines": {"A": parse_range(a[2:]), "B": parse_range(b[2:])},
                       "line_counts": {"A": c1, "B": c2}, "similarity": json.loads(similarity),
                       "weight": json.loads(weight), "review": [], "parts": decode_parts(raw)}
            model["passages"].append(passage)
            lookup[pid] = passage
    if not {"ORDER A", "ORDER B", "BACKBONE", "PREFIX"} <= seen:
        raise ValueError("Missing compulsory compact record")
    validate_model(model)
    return model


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
    if text.startswith(MAGIC + "\n"):
        return parse_compact(text)
    model = json.loads(text)
    validate_model(model)
    return model
