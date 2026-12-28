"""Validate editorial choices, resolve overrides and merge selected readings."""
from __future__ import annotations

from dataclasses import dataclass

from .model import SIDES, changes, part_lists, fingerprint
from .corrections import review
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
    if len(parts) == 1 and not decision.text:
        # No surviving junction to quote when deleting an entire reading.
        return bool(context) and any(context == parts[0].get(s) for s in SIDES)
    for side in (s for s in SIDES if all(isinstance(p,str) or isinstance(p.get(s),str) for p in parts)) if decision.side == "X" else (decision.side,):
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
        unknown = set(records) - {"fingerprint","decisions","corrections","objections","merge_digest"}
        if unknown:
            raise ValueError(f"Unknown decision envelope fields: {sorted(unknown)}")
        records = records.get("decisions")
    if not isinstance(records, list):
        raise ValueError("Decisions must be an array or fingerprint envelope")
    options = decision_options(model)
    index = {p["id"]: parts for parts in part_lists(model)
             for p in parts if isinstance(p, dict)}
    groups = model["groups"]
    if default is not None and default not in model["sources"]:
        raise ValueError(f"Unknown default source {default}")
    picks, warnings = {}, []
    for record in records:
        if not isinstance(record, list) or len(record) not in (3, 4):
            raise ValueError("Each decision must be [id, side, exact text, optional context]")
        key, side, text = record[:3]
        cid = str(key) if type(key) in (str, int) else ""
        if cid not in options or side not in (*model["sources"], "X") or not isinstance(text, str):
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
        # Supplied context is always checked, including unused choices.
        if context is not None and not any(evidence_valid(index, m, decision) for m in members):
            message = f"Change {cid}: incorrect contextual evidence"
            if context_required:
                raise ValueError(message)
            warnings.append(message)
        picks[cid] = decision
    resolved = {cid: picks[cid] for cid in changes(model) if cid in picks}
    for group, members in groups.items():
        if group in picks:
            for member in members:
                resolved.setdefault(member, picks[group])
    # Resolve gates first, then text, then placement only for surviving passages.
    defaulted=[]
    def require(cid):
        if cid in resolved:
            return
        if default is None or context_required or options[cid].get(default) is None:
            raise ValueError(f"Missing decision {cid}; no available explicit default")
        resolved[cid]=Decision(default,options[cid][default])
        defaulted.append(cid)

    gates={r["passage"]:r["id"] for r in model["presence"]}
    for cid in gates.values():
        require(cid)
    omitted={p for p,cid in gates.items() if resolved[cid].text=="absent"}
    applicable=set(gates.values())
    def render(parts):
        return "".join(p if isinstance(p,str) else resolved[p["id"]].text for p in parts)
    for p in model["passages"]:
        pid=p["pid"]
        cids=[part["id"] for part in p["parts"] if isinstance(part,dict)]
        if pid in omitted:
            unused=[cid for cid in cids if cid in resolved]
            if unused:
                warnings.append(f"Unused decisions for omitted passage {pid}: {', '.join(unused)}")
            continue
        for cid in cids:
            require(cid)
            applicable.add(cid)
        if not render(p["parts"]):
            omitted.add(pid)
    for part in model["prefix"]:
        if isinstance(part,dict):
            require(part["id"])
            applicable.add(part["id"])
    for move in model["moves"]:
        cid=move["id"]
        if any(p not in omitted for p in move["passages"]):
            require(cid)
            applicable.add(cid)
        elif cid in resolved:
            warnings.append(f"Unused move decision {cid} for omitted passages {', '.join(move['passages'])}")
    if context_required:
        for cid, decision in picks.items():
            members = groups.get(cid, [cid])
            applied = any(m in applicable and resolved.get(m) is decision for m in members)
            if applied and decision.context is None:
                raise ValueError(f"Change {cid}: missing contextual evidence")
    if defaulted:
        warnings.append(f"Explicit default {default} used for missing changes {defaulted}.")
    for cid,decision in resolved.items():
        if cid in applicable and decision.side=="X":
            p=options[cid]
            readings=", ".join(f"{s}={p[s]!r}" for s in model["sources"])
            warnings.append(f"Custom change {cid}: {readings}, X={decision.text!r}")
    return resolved,warnings


def _render(model, picks, warnings):
    gates={r["passage"]:r["id"] for r in model["presence"]}
    omitted={p for p,cid in gates.items() if picks[cid].text=="absent"}
    alternatives=changes(model)
    for dep in model["dependencies"]:
        if dep["passage"] in omitted:
            continue
        a,b=dep["ids"]
        known={(alternatives[a][s],alternatives[b][s]) for s in model["sources"]}
        if (picks[a].text,picks[b].text) not in known:
            warnings.append(f"Paired markup choices may differ in {dep['passage']}: change {a}={picks[a].side}, change {b}={picks[b].side}.")
    def render(parts):
        return "".join(p if isinstance(p,str) else picks[p["id"]].text for p in parts)
    text={p["pid"]:render(p["parts"]) for p in model["passages"] if p["pid"] not in omitted}
    active = {p for p, raw in text.items() if raw}
    order, notes = merge_order(model, active, {cid: d.side for cid, d in picks.items()})
    warnings.extend(notes)
    for p, q in zip(order, order[1:]):
        if "spans" in model and text[p][-1].isspace() and any(
                p in spans and q in spans and spans[p][1] == spans[q][0]
                for spans in model["spans"].values()):
            continue
        if not text[p].endswith(("\r", "\n")):
            warnings.append(f"No line terminator between {p} and {q}; raw text concatenated.")
    return render(model["prefix"]), {p:text[p] for p in order}


def apply_decisions(model, picks, warnings):
    prefix, passages = _render(model, picks, warnings)
    return prefix + "".join(passages.values()), warnings


def merge(model: dict, records: list | dict, default: str | None = None, *,
          allow_custom: bool = False, context_required: bool = False, report=None) -> tuple[str, list[str]]:
    picks, warnings = parse_decisions(model, records, default,
                                      allow_custom=allow_custom, context_required=context_required)
    envelope = records if isinstance(records,dict) else {}
    if envelope.get("corrections") and not allow_custom:
        raise ValueError("Literal corrections require --allow-custom")
    if report is None and not {"corrections","objections","merge_digest"}.intersection(envelope):
        return apply_decisions(model, picks, warnings)
    prefix, passages = _render(model, picks, warnings)
    text, audit = review(model, envelope, prefix, passages)
    if report is not None:
        report.update(audit)
    for edit in audit["edits"]:
        warnings.append(f"Literal correction at {edit['start']}: {edit['original']!r} to {edit['replacement']!r}")
    return text,warnings
