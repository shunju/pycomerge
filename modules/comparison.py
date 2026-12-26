"""pycomerge comparison."""
from __future__ import annotations

from .matching import Candidate, Settings, ambiguity_notes, generate_candidates, group_text, normalized, optimize_candidates, physical_range, segment_text
from .model import SCHEMA_VERSION, SIDES, counter, digest, reconstruct
from .textdiff import diff_parts, markup_dependencies
from .ordering import location, maximum_weight_backbone


def swap_versions(model: dict) -> dict:
    """Swap readings in-place without changing the canonical IDs."""
    def swap(mapping):
        mapping["A"], mapping["B"] = mapping["B"], mapping["A"]
    swap(model["sources"])
    swap(model["order"])
    for p in model["passages"]:
        swap(p["lines"])
        swap(p["line_counts"])
        for part in p["parts"]:
            if isinstance(part, dict):
                swap(part)
        p["review"] = [
            note.replace("Alternative A ", "Alternative B ", 1) if note.startswith("Alternative A ")
            else note.replace("Alternative B ", "Alternative A ", 1) if note.startswith("Alternative B ")
            else note for note in p["review"]
        ]
    for part in model["prefix"]:
        if isinstance(part, dict):
            swap(part)
    for move in model["moves"]:
        swap(move)
    model["canonical_side"] = "B"
    return model


def compare(text_a: str, text_b: str, settings: Settings = Settings()) -> dict:
    """Collate two equal-status texts, assigning stable canonical change IDs."""
    reversed_input = text_a.encode("utf-8") > text_b.encode("utf-8")
    a, b = (text_b, text_a) if reversed_input else (text_a, text_b)
    prefix_a, sa = segment_text(a)
    prefix_b, sb = segment_text(b)
    candidates = generate_candidates(sa, sb, settings) if a != b else []
    if a == b:
        # Exact identity is not a fuzzy matching problem, even with repetitions.
        selected = [
            Candidate((i,), (i,), 1.0, len(normalized(seg.raw)), len(normalized(seg.raw)))
            for i, seg in enumerate(sa)
        ]
    else:
        selected = optimize_candidates(candidates, len(sa), len(sb))
    used_a = {i for c in selected for i in c.a}
    used_b = {j for c in selected for j in c.b}
    # Canonical document is used solely for stable numbering and tie-breaking.
    # It is never the default reading.
    groups = [(c.a, c.b, c) for c in selected]
    groups += [((i,), (), None) for i in range(len(sa)) if i not in used_a]
    groups += [((), (j,), None) for j in range(len(sb)) if j not in used_b]
    groups.sort(key=lambda t: (t[0][0] if t[0] else len(sa), t[1][0] if t[1] else len(sb)))
    ids = counter()
    prefix = diff_parts(prefix_a, prefix_b, ids)
    passages = []
    order_a, order_b = [], []
    weights = {}
    dependencies = []
    for n, (ia, ib, c) in enumerate(groups, 1):
        pid = f"P{n:03}"
        x, y = group_text(sa, ia), group_text(sb, ib)
        parts = diff_parts(x, y, ids)
        notes = ambiguity_notes(c, candidates, settings.ambiguity_margin, {"a": sa, "b": sb}) if c and a != b else []
        if c and c.similarity < settings.review_similarity:
            notes.append(f"Similarity {c.similarity:.3f} below review threshold {settings.review_similarity:.3f}")
        passages.append({
            "pid": pid, "lines": {"A": physical_range(sa, ia), "B": physical_range(sb, ib)},
            "line_counts": {"A": len(ia), "B": len(ib)},
            "similarity": round(c.similarity, 6) if c else None,
            "weight": round(c.weight, 3) if c else None,
            "review": notes, "parts": parts,
        })
        if ia:
            order_a.append((ia[0], pid))
        if ib:
            order_b.append((ib[0], pid))
        if ia and ib:
            weights[pid] = max(1, len(normalized(x)) + len(normalized(y)))
        dependencies.extend({"passage": pid, "ids": list(pair)} for pair in markup_dependencies(parts))
    oa, ob = [[pid for _, pid in sorted(order)] for order in (order_a, order_b)]
    backbone = maximum_weight_backbone(oa, ob, weights)
    moved = sorted((set(oa) & set(ob)) - set(backbone))
    moves = [
        {"id": next(ids), "passage": p, "A": location(oa, p, backbone), "B": location(ob, p, backbone)}
        for p in moved
    ]
    model = {
        "schema": SCHEMA_VERSION, "canonical_side": "A",
        "sources": {"A": digest(a), "B": digest(b)},
        "settings": vars(settings), "prefix": prefix, "passages": passages,
        "order": {"A": oa, "B": ob}, "backbone": backbone,
        "moves": moves, "dependencies": dependencies,
    }
    if reversed_input:
        swap_versions(model)
    for side, text in zip(SIDES, (text_a, text_b)):
        if reconstruct(model, side) != text:
            raise AssertionError(f"Lossless reconstruction failed for {side}")
    return model
