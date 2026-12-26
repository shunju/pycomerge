"""pycomerge decisions."""
from __future__ import annotations

from .model import SIDES, changes, read_parts
from .ordering import merge_order


def parse_decisions(model: dict, records: list, default: str | None = None) -> tuple[dict, list[str]]:
    """Validate numbered decisions and optionally check exact quoted evidence."""
    options = changes(model)
    picks, warnings = {}, []
    if not isinstance(records, list):
        raise ValueError("decisions must be a JSON array")
    for record in records:
        if not isinstance(record, list) or len(record) not in (2, 3):
            raise ValueError("each decision must be [id, side, optional evidence]")
        number, side = record[:2]
        if type(number) is not int or number not in options or side not in SIDES:
            raise ValueError(f"Invalid decision: {record!r}")
        if number in picks:
            raise ValueError(f"Duplicate decision {number}")
        picks[number] = side
        if len(record) == 3 and record[2] != options[number][side]:
            warnings.append(f"Change {number}: evidence does not equal selected alternative {side}.")
    missing = sorted(set(options) - set(picks))
    if missing:
        if default not in SIDES:
            raise ValueError(f"Missing decisions: {missing}; provide them or --default A/B")
        picks.update({i: default for i in missing})
        warnings.append(f"Explicit default {default} used for missing changes {missing}.")
    return picks, warnings


def merge(model: dict, records: list, default: str | None = None) -> tuple[str, list[str]]:
    """Apply choices, with specific warnings for conflicts; never invent text."""
    picks, warnings = parse_decisions(model, records, default)
    for dependency in model["dependencies"]:
        a, b = dependency["ids"]
        if picks[a] != picks[b]:
            warnings.append(f"Paired markup choices differ in {dependency['passage']}: "
                            f"change {a}={picks[a]}, change {b}={picks[b]}.")
    text = {p["pid"]: read_parts(p["parts"], picks.__getitem__) for p in model["passages"]}
    active = {p for p, raw in text.items() if raw}
    order, order_warnings = merge_order(model, active, picks)
    warnings.extend(order_warnings)
    for p, q in zip(order, order[1:]):
        if not text[p].endswith(("\r", "\n")):
            warnings.append(f"No line terminator between {p} and {q}; "
                            "selected raw text concatenated without inventing a separator.")
    return read_parts(model["prefix"], picks.__getitem__) + "".join(text[p] for p in order), warnings
