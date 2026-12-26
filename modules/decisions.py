"""Validate editorial choices, resolve overrides and merge selected readings."""
from __future__ import annotations

from dataclasses import dataclass

from .model import SIDES, changes, part_lists, fingerprint
from .ordering import merge_order


def decision_options(model: dict) -> dict[str, dict]:
    options = dict(changes(model))
    for group, members in model["groups"].items():
        options[group] = options[members[0]]
    return options


@dataclass(frozen=True)
class Decision:
    side: str
    text: str
    context: str | None = None


def context_matches(text: str, start: int, end: int, context: str) -> bool:
    """Evidence must include the actual target span (or empty-reading junction)."""
    if not context:
        return False
    i = text.find(context)
    while i != -1:
        j = i + len(context)
        if i <= start and j >= end:
            if start == end:
                if (start == 0 or i < start) and (end == len(text) or j > end):
                    return True
            elif (start == 0 and end == len(text)) or i < start or j > end:
                return True
        i = text.find(context, i + 1)
    return False


def evidence_valid(index: dict[str, list], cid: str, decision: Decision) -> bool:
    context = decision.context
    if context is None:
        return False
    if cid not in index:  # structural position
        return bool(context) and context in decision.text
    parts = index[cid]
    for side in SIDES if decision.side == "X" else (decision.side,):
        before, after = [], []
        target_seen = False
        for part in parts:
            if isinstance(part, dict) and part["id"] == cid:
                target_seen = True
                continue
            value = part if isinstance(part, str) else part[side]
            (after if target_seen else before).append(value)
        left, right = "".join(before), "".join(after)
        text = left + decision.text + right
        if context_matches(text, len(left), len(left) + len(decision.text), context):
            return True
    return False


def parse_decisions(model: dict, records: list | dict, default: str | None = None, *,
                    allow_custom: bool = False, context_required: bool = False):
    """Validate exact readings and expand group defaults into individual choices."""
    if isinstance(records, dict):
        if records.get("fingerprint") != fingerprint(model):
            raise ValueError("Decision fingerprint mismatch")
        records = records.get("decisions")
    if not isinstance(records, list):
        raise ValueError("Decisions must be an array or fingerprint envelope")
    options = decision_options(model)
    index = {p["id"]: parts for parts in part_lists(model)
             for p in parts if isinstance(p, dict)}
    groups = model["groups"]
    picks, warnings = {}, []
    for record in records:
        if not isinstance(record, list) or len(record) not in (3, 4):
            raise ValueError("Each v2 decision must be [id, side, exact text, optional context]")
        key, side, text = record[:3]
        cid = str(key) if type(key) in (str, int) else ""
        if cid not in options or side not in ("A", "B", "X") or not isinstance(text, str):
            raise ValueError(f"Invalid decision: {record!r}")
        if cid in picks:
            raise ValueError(f"Duplicate decision {cid}")
        members = groups.get(cid, [cid])
        if side == "X":
            if not allow_custom or any(m not in index for m in members):
                raise ValueError(f"Change {cid}: X requires --allow-custom and a textual change")
            # Reject lone surrogate characters: source/output are strict UTF-8.
            text.encode("utf-8")
        elif text != options[cid][side]:
            raise ValueError(f"Change {cid}: selected text does not match {side}")
        context = record[3] if len(record) == 4 else None
        if len(record) == 4 and not isinstance(context, str):
            raise ValueError(f"Change {cid}: context must be a string")
        decision = Decision(side, text, context)
        if context is not None or context_required:
            valid = any(evidence_valid(index, m, decision) for m in members)
            if not valid:
                message = f"Change {cid}: missing or incorrect contextual evidence"
                if context_required:
                    raise ValueError(message)
                warnings.append(message)
        picks[cid] = decision
    resolved = {cid: picks[cid] for cid in changes(model) if cid in picks}
    for group, members in groups.items():
        if group in picks:
            for member in members:
                resolved.setdefault(member, picks[group])
    missing = [cid for cid in changes(model) if cid not in resolved]
    if missing:
        if default not in SIDES or context_required:
            raise ValueError(f"Missing decisions: {missing}")
        for cid in missing:
            resolved[cid] = Decision(default, options[cid][default])
        warnings.append(f"Explicit default {default} used for missing changes {missing}.")
    for cid, decision in resolved.items():
        if decision.side == "X":
            p = options[cid]
            warnings.append(f"Custom change {cid}: A={p['A']!r}, B={p['B']!r}, X={decision.text!r}")
    return resolved, warnings


def apply_decisions(model: dict, picks: dict[str, Decision], warnings: list[str]) -> tuple[str, list[str]]:
    for dep in model["dependencies"]:
        a, b = dep["ids"]
        if picks[a].side != picks[b].side or "X" in (picks[a].side, picks[b].side):
            warnings.append(f"Paired markup choices may differ in {dep['passage']}: "
                            f"change {a}={picks[a].side}, change {b}={picks[b].side}.")
    def render(parts):
        return "".join(p if isinstance(p, str) else picks[p["id"]].text for p in parts)
    text = {p["pid"]: render(p["parts"]) for p in model["passages"]}
    active = {p for p, raw in text.items() if raw}
    order, notes = merge_order(model, active, {cid: d.side for cid, d in picks.items()})
    warnings.extend(notes)
    for p, q in zip(order, order[1:]):
        if not text[p].endswith(("\r", "\n")):
            warnings.append(f"No line terminator between {p} and {q}; raw text concatenated.")
    return render(model["prefix"]) + "".join(text[p] for p in order), warnings


def merge(model: dict, records: list | dict, default: str | None = None, *,
          allow_custom: bool = False, context_required: bool = False) -> tuple[str, list[str]]:
    picks, warnings = parse_decisions(model, records, default,
                                      allow_custom=allow_custom, context_required=context_required)
    return apply_decisions(model, picks, warnings)
