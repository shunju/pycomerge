"""Orchestrate passage alignment, presentation and change numbering."""
from __future__ import annotations

from collections import defaultdict

from .matching import (
    Settings, Candidate, normalized, segment_text, generate_candidates,
    optimize_candidates, ambiguity_notes, group_text, physical_range,
)
from .model import SCHEMA_VERSION, SIDES, counter, digest, part_lists, reconstruct
from .textdiff import diff_parts, markup_dependencies
from .ordering import (
    maximum_weight_backbone, move_groups, presentation_scores,
    choose_presentation, group_location,
)


def restore_input_labels(model: dict) -> None:
    """Restore caller A/B labels on the intermediate alignment in-place."""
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
    model["canonical_side"] = "B"


def align_passages(text_a: str, text_b: str, settings: Settings = Settings()) -> dict:
    """Align passages in a deterministic lexical orientation, before presentation."""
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
    model = {
        "schema": SCHEMA_VERSION, "canonical_side": "A",
        "sources": {"A": digest(a), "B": digest(b)},
        "settings": dict(vars(settings)), "prefix": prefix, "passages": passages,
        "order": {"A": oa, "B": ob}, "backbone": backbone,
        "moves": [], "dependencies": dependencies,
    }
    if reversed_input:
        restore_input_labels(model)
    return model


def number_changes(model: dict, grouped: bool) -> None:
    """Assign textual IDs in presentation order, optionally sharing a group ID.

    A repeated variant qualifies only with a shared character immediately on
    each side, and identical exact A and B alternatives and shared context.
    No grouping of adjacent variants or entire one-sided passages.
    """
    occurrences = []
    repeated = defaultdict(list)
    for parts in part_lists(model):
        for i, part in enumerate(parts):
            if isinstance(part, str):
                continue
            key = None
            if (grouped and i > 0 and i + 1 < len(parts)
                    and isinstance(parts[i - 1], str) and parts[i - 1]
                    and isinstance(parts[i + 1], str) and parts[i + 1]):
                key = (part["A"], part["B"], parts[i - 1][-1], parts[i + 1][0])
                repeated[key].append(part)
            occurrences.append((part, key))
    ids = counter()
    remap, group_ids = {}, {}
    groups = {}
    for part, key in occurrences:
        old = part["id"]
        if key is not None and len(repeated[key]) > 1:
            if key not in group_ids:
                group_ids[key] = str(next(ids))
                groups[group_ids[key]] = []
            group = group_ids[key]
            new = f"{group}.{len(groups[group]) + 1}"
            groups[group].append(new)
        else:
            new = str(next(ids))
        remap[old] = new
        part["id"] = new
    for dependency in model["dependencies"]:
        dependency["ids"] = [remap[i] for i in dependency["ids"]]
    model["groups"] = groups
    for move in model["moves"]:
        move["id"] = str(next(ids))


def compare(text_a: str, text_b: str, settings: Settings = Settings(), *,
            presentation_order: str = "auto", group_repeated: bool = False) -> dict:
    """Construct a lossless two-source model, then assign presentation IDs."""
    model = align_passages(text_a, text_b, settings)
    groups = move_groups(model)
    scores = presentation_scores(model, groups)
    side = choose_presentation(model, scores, presentation_order)
    display = model["order"][side] + [
        p for p in model["order"]["B" if side == "A" else "A"]
        if p not in model["order"][side]
    ]
    mapping = {old: f"P{i:03}" for i, old in enumerate(display, 1)}
    old_passages = {p["pid"]: p for p in model["passages"]}
    model["passages"] = [old_passages[p] for p in display]
    for passage in model["passages"]:
        passage["pid"] = mapping[passage["pid"]]
    model["order"] = {s: [mapping[p] for p in model["order"][s]] for s in SIDES}
    model["backbone"] = [mapping[p] for p in model["backbone"]]
    for dependency in model["dependencies"]:
        dependency["passage"] = mapping[dependency["passage"]]
    model["dependencies"].sort(key=lambda d: d["passage"])
    groups = sorted(([mapping[p] for p in g] for g in groups), key=lambda g: g[0])
    model["moves"] = [
        {"id": None, "passages": group,
         **{s: group_location(model["order"][s], group, model["backbone"]) for s in SIDES}}
        for group in groups
    ]
    model.update(presentation_side=side, presentation_scores=scores)
    model["settings"].update(presentation_order=presentation_order, group_repeated=group_repeated)
    number_changes(model, group_repeated)
    for s, text in zip(SIDES, (text_a, text_b)):
        assert reconstruct(model, s) == text
    return model
