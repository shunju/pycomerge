"""Lossless, version-neutral line collation and deterministic editorial merge."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from difflib import SequenceMatcher
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re
import sys
from typing import Any, Iterator

import numpy as np
from rapidfuzz.distance import Levenshtein
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

SCHEMA_VERSION = 1
SIDES = ("A", "B")
# ASCII digits intentionally exclude Unicode superscripts/subscripts.
ATOMS = re.compile(r"[0-9]+(?:[.,][0-9]+)*|[\s\S]")
PHYSICAL_LINES = re.compile(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+$")


@dataclass(frozen=True)
class Settings:
    min_similarity: float = 0.75
    min_weight: float = 0.0
    max_group: int = 3
    group_penalty: float = 4.0
    ambiguity_margin: float = 0.05
    review_similarity: float = 0.85

    def __post_init__(self):
        if not 0 < self.min_similarity <= 1:
            raise ValueError("min_similarity must be in (0, 1]")
        if self.min_weight < 0 or self.group_penalty < 0:
            raise ValueError("weights and penalties must be nonnegative")
        if not 1 <= self.max_group <= 5:
            raise ValueError("max_group must be between 1 and 5")
        if not 0 <= self.ambiguity_margin <= 1 or not 0 <= self.review_similarity <= 1:
            raise ValueError("review thresholds must be between 0 and 1")


@dataclass(frozen=True)
class Segment:
    raw: str
    first: int  # 1-based inclusive physical line
    last: int


@dataclass(frozen=True)
class Candidate:
    a: tuple[int, ...]  # 0-based meaningful-line indices
    b: tuple[int, ...]
    similarity: float
    weight: float
    length: int


def read_text(path: Path) -> str:
    """Read strict UTF-8 without newline or BOM normalization."""
    return path.read_bytes().decode("utf-8")


def digest(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


def segment_text(text: str) -> tuple[str, list[Segment]]:
    """Attach blank lines to the preceding nonblank line; keep a leading prefix."""
    lines = PHYSICAL_LINES.findall(text)
    starts = [i for i, line in enumerate(lines) if line.strip()]
    if not starts:
        return text, []
    prefix = "".join(lines[:starts[0]])
    segments = [
        Segment("".join(lines[i:j]), i + 1, j)
        for i, j in zip(starts, starts[1:] + [len(lines)])
    ]
    assert prefix + "".join(s.raw for s in segments) == text
    return prefix, segments


def normalized(text: str) -> str:
    """Collapse whitespace for scoring only, without case or Unicode folding."""
    return " ".join(text.split())


def group_text(segments: list[Segment], indices: tuple[int, ...]) -> str:
    return "".join(segments[i].raw for i in indices)


def ranges(n: int, max_group: int) -> Iterator[tuple[int, ...]]:
    for start in range(n):
        for size in range(1, min(max_group, n - start) + 1):
            yield tuple(range(start, start + size))


def generate_candidates(a: list[Segment], b: list[Segment], settings: Settings) -> list[Candidate]:
    """Consider 1:1, 1:k, k:1 and 2:2 contiguous group candidates.

    Every candidate competes globally. Weight rewards matching content instead
    of the number of lines; a small group penalty favours simple correspondences.
    """
    ga = [(r, normalized(group_text(a, r))) for r in ranges(len(a), settings.max_group)]
    gb = [(r, normalized(group_text(b, r))) for r in ranges(len(b), settings.max_group)]
    candidates = []
    for ia, x in ga:
        for ib, y in gb:
            if len(ia) > 1 and len(ib) > 1 and (len(ia) != 2 or len(ib) != 2):
                continue
            short, long = sorted((len(x), len(y)))
            if short / long < settings.min_similarity:
                continue
            similarity = Levenshtein.normalized_similarity(
                x, y, score_cutoff=settings.min_similarity
            )
            if similarity < settings.min_similarity:
                continue
            weight = short * similarity**2 - settings.group_penalty * (len(ia) + len(ib) - 2)
            if weight <= 0 or weight < settings.min_weight:
                continue
            candidates.append(Candidate(ia, ib, similarity, weight, short))
    return candidates


def _solve_packing(candidates: list[Candidate], na: int, nb: int,
                   objective: np.ndarray) -> list[Candidate]:
    """Solve the binary non-overlapping correspondence selection problem."""
    if not candidates:
        return []
    rows, cols = [], []
    for col, candidate in enumerate(candidates):
        for row in (*candidate.a, *(na + j for j in candidate.b)):
            rows.append(row)
            cols.append(col)
    matrix = coo_matrix(
        (np.ones(len(rows)), (rows, cols)), shape=(na + nb, len(candidates))
    ).tocsc()
    result = milp(
        c=-objective,
        integrality=np.ones(len(candidates)),
        bounds=Bounds(0, 1),
        constraints=LinearConstraint(matrix, 0, 1),
        options={"mip_rel_gap": 0.0},
    )
    if not result.success or result.x is None:
        raise RuntimeError(f"Matching optimizer failed: {result.message}")
    return [c for c, selected in zip(candidates, result.x) if selected > 0.5]


def optimize_candidates_index_tiebreak_legacy(
    candidates: list[Candidate], na: int, nb: int
) -> list[Candidate]:
    """Original set-packing objective, preserved at the user's request.

    Index-only ties can give equal total scores to distinct permutations of
    repeated lines, even in identical documents, manufacturing false moves.
    The revised optimizer prefers relative positional proximity on score ties.
    """
    n = len(candidates)
    weights = np.array([round(c.weight * 1000) for c in candidates], dtype=float)
    tie = (n - np.arange(n)) / (n * (n + 1) + 1)
    return _solve_packing(candidates, na, nb, weights + tie)


def optimize_candidates(candidates: list[Candidate], na: int, nb: int) -> list[Candidate]:
    """Maximum-weight packing, secondarily preferring positional proximity.

    Each meaningful line can be used at most once. Primary scores are rounded
    to integer thousandths. The sum of fractional tie preferences is below
    0.5, so proximity cannot override any distinct integer primary optimum.
    No positional restriction is imposed on moves.
    """
    if not candidates:
        return []
    weights = np.array([round(c.weight * 1000) for c in candidates], dtype=float)
    proximity = np.array([
        1 - abs((c.a[0] + c.a[-1] + 1) / (2 * na) -
                (c.b[0] + c.b[-1] + 1) / (2 * nb))
        for c in candidates
    ])
    tie = 0.49 * proximity / min(na, nb)
    return _solve_packing(candidates, na, nb, weights + tie)


def ambiguity_notes(chosen: Candidate, candidates: list[Candidate], margin: float,
                    segments: dict[str, list[Segment]] | None = None) -> list[str]:
    """Flag similarly weighted disjoint alternative counterparts on either side."""
    notes = []
    for side, other in (("a", "b"), ("b", "a")):
        options = [
            c for c in candidates
            if getattr(c, side) == getattr(chosen, side)
            and not set(getattr(c, other)) & set(getattr(chosen, other))
            and c.weight >= chosen.weight * (1 - margin)
        ]
        if options:
            best = max(options, key=lambda c: c.weight)
            indices = getattr(best, other)
            if segments is None:
                span = f"meaningful line(s) {','.join(str(i + 1) for i in indices)}"
            else:
                first, last = physical_range(segments[other], indices)
                span = f"physical lines {first}-{last}"
            notes.append(f"Alternative {other.upper()} {span}: "
                         f"similarity {best.similarity:.3f}, weight {best.weight:.2f}")
    return notes


def maximum_weight_backbone(order_a: list[str], order_b: list[str],
                            weights: dict[str, int]) -> list[str]:
    """O(n²) maximum-weight increasing subsequence, with deterministic ties."""
    position = {p: i for i, p in enumerate(order_b)}
    common = [p for p in order_a if p in position]
    scores: list[int] = []
    chains: list[tuple[str, ...]] = []
    for i, p in enumerate(common):
        score, chain = weights[p], (p,)
        for j in range(i):
            q = common[j]
            if position[q] < position[p]:
                alt_score, alt_chain = scores[j] + weights[p], chains[j] + (p,)
                if alt_score > score or (alt_score == score and alt_chain < chain):
                    score, chain = alt_score, alt_chain
        scores.append(score)
        chains.append(chain)
    return list(min(zip(scores, chains), key=lambda x: (-x[0], x[1]))[1]) if common else []


def diff_parts(a: str, b: str, next_id: Iterator[int]) -> list:
    """Return shared strings and numbered A/B variants; numbers are atomic.

    SequenceMatcher is used for readable contiguous edits on character/number
    tokens. autojunk=False preserves repeated characters in long paragraphs.
    """
    if a == b:
        return [a] if a else []
    if not a or not b:
        return [{"id": next(next_id), "A": a, "B": b}]
    x, y = ATOMS.findall(a), ATOMS.findall(b)
    result = []
    for op, i, j, k, l in SequenceMatcher(None, x, y, autojunk=False).get_opcodes():
        old, new = "".join(x[i:j]), "".join(y[k:l])
        if op == "equal":
            result.append(old)
        else:
            result.append({"id": next(next_id), "A": old, "B": new})
    return result


def markup_dependencies(parts: list) -> list[tuple[int, int]]:
    """Find separately edited Markdown wrapper delimiters (heuristic).

    Flag matching marker-only variants bracketing shared text in either reading.
    This is deliberately not a Markdown parser. No changes are forced together.
    """
    pairs = set()
    for side in SIDES:
        reading = "".join(p if isinstance(p, str) else p[side] for p in parts)
        offsets = {}
        offset = 0
        for p in parts:
            chunk = p if isinstance(p, str) else p[side]
            if isinstance(p, dict):
                offsets[(offset, offset + len(chunk))] = p
            offset += len(chunk)
        # Match paired markers within a small span of text, including nested
        # bold/italic wrapper runs, e.g. **_text_**.
        for marker in ("_", "*", "**", "***", "__", "___"):
            for (start, end), left in offsets.items():
                if left[side] != marker:
                    continue
                other = "B" if side == "A" else "A"
                if left[other] not in ("", marker):
                    continue
                for (s2, e2), right in offsets.items():
                    if s2 <= end or right[side] != marker or right[other] != left[other]:
                        continue
                    body = reading[end:s2]
                    if body and "\n" not in body and marker not in body and not (
                        body[0].isspace() or body[-1].isspace()
                    ):
                        pairs.add(tuple(sorted((left["id"], right["id"]))))
                        break
    return sorted(pairs)


def counter() -> Iterator[int]:
    i = 1
    while True:
        yield i
        i += 1


def physical_range(segments: list[Segment], indices: tuple[int, ...]) -> list[int] | None:
    return [segments[indices[0]].first, segments[indices[-1]].last] if indices else None


def location_immediate_neighbors_legacy(order: list[str], passage: str) -> str:
    """Original move evidence; insufficient for internal passages of a moved
    block, whose immediate neighbours can be identical in both readings.
    Retained for comparison with the revised implementation.
    """
    i = order.index(passage)
    before = order[i - 1] if i else "START"
    after = order[i + 1] if i + 1 < len(order) else "END"
    return f"{before} < {passage} < {after}"


def location(order: list[str], passage: str, backbone: list[str]) -> str:
    """Report placement relative to stable passages, plus immediate neighbours.

    Unlike the legacy function this distinguishes every relocated passage's
    A/B positions, even when several adjacent passages move together.
    """
    i = order.index(passage)
    stable = set(backbone)
    before = next((p for p in reversed(order[:i]) if p in stable), "START")
    after = next((p for p in order[i + 1:] if p in stable), "END")
    return (f"{before} < {passage} < {after}; "
            f"neighbours: {location_immediate_neighbors_legacy(order, passage)}; "
            f"position {i + 1}/{len(order)}")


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


def reachable(graph: dict[str, set[str]], start: str, goal: str) -> bool:
    pending, seen = [start], set()
    while pending:
        p = pending.pop()
        if p == goal:
            return True
        if p not in seen:
            seen.add(p)
            pending.extend(graph[p] - seen)
    return False


def merge_order(model: dict, active: set[str], picks: dict[int, str]) -> tuple[list[str], list[str]]:
    """Build pairwise precedence constraints and drop conflicting ones explicitly.

    Priority: invariant order > selected move > one-sided placement. Equal
    priorities are broken by canonical passage IDs (not by A/B). For a direct
    contradiction between two move choices, canonical ID order breaks the tie.
    """
    positions = {s: {p: i for i, p in enumerate(model["order"][s])} for s in SIDES}
    moved = {m["passage"]: m["id"] for m in model["moves"]}
    graph = {p: set() for p in active}
    warnings, edges = [], []
    for p, q in combinations(sorted(active), 2):
        orders = {
            s: (p, q) if pos[p] < pos[q] else (q, p)
            for s, pos in positions.items() if p in pos and q in pos
        }
        if not orders:
            continue
        if len(orders) == 1:
            edge = next(iter(orders.values()))
            edges.append((2, *edge, "one-sided placement"))
        elif orders["A"] == orders["B"]:
            edges.append((0, *orders["A"], "shared order"))
        else:
            votes = [(moved[r], picks[moved[r]]) for r in (p, q) if r in moved]
            if not votes:
                raise ValueError(f"No move decision for inverted pair {p}, {q}")
            chosen = {orders[s] for _, s in votes}
            desc = ", ".join(f"change {i}={s}" for i, s in votes)
            if len(chosen) > 1:
                warnings.append(f"Contradictory move choices for {p}, {q} ({desc}); "
                                f"using canonical ID order {p} before {q}.")
                edge = (p, q)
            else:
                edge = chosen.pop()
            edges.append((1, *edge, desc))
    for _, p, q, reason in sorted(edges):
        if reachable(graph, q, p):
            warnings.append(f"Ordering cycle: dropped {p} before {q} ({reason}) "
                            f"because {q} already precedes {p}.")
        else:
            graph[p].add(q)
    # If two one-sided passages have no common version and no implied order,
    # their relative placement is unknowable. Report it, not just guess.
    for p, q in combinations(sorted(active), 2):
        if not any(p in pos and q in pos for pos in positions.values()):
            if not reachable(graph, p, q) and not reachable(graph, q, p):
                warnings.append(f"Placement ambiguous for {p}, {q}; "
                                "canonical tie-breaking used where necessary.")
    incoming = {p: 0 for p in active}
    for successors in graph.values():
        for q in successors:
            incoming[q] += 1
    order = []
    while incoming:
        p = min(q for q, degree in incoming.items() if degree == 0)
        order.append(p)
        del incoming[p]
        for q in graph[p]:
            incoming[q] -= 1
    return order, warnings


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


def write_json(path: Path, data: Any) -> None:
    path.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    compare_cmd = sub.add_parser("compare", help="Generate compact text and/or a reversible JSON model")
    compare_cmd.add_argument("a", type=Path)
    compare_cmd.add_argument("b", type=Path)
    compare_cmd.add_argument("-o", dest="output", type=Path, help="Compact text output")
    compare_cmd.add_argument("--json", type=Path, help="JSON output")
    for name in ("min_similarity", "min_weight", "max_group", "group_penalty", "ambiguity_margin", "review_similarity"):
        value = getattr(Settings(), name)
        compare_cmd.add_argument("--" + name.replace("_", "-"), type=type(value), default=value)
    reconstruct_cmd = sub.add_parser("reconstruct", help="Recover one original exactly")
    reconstruct_cmd.add_argument("model", type=Path)
    reconstruct_cmd.add_argument("side", choices=SIDES)
    reconstruct_cmd.add_argument("-o", "--output", type=Path, required=True)
    merge_cmd = sub.add_parser("merge", help="Apply numbered A/B decisions")
    merge_cmd.add_argument("model", type=Path)
    merge_cmd.add_argument("decisions", type=Path)
    merge_cmd.add_argument("-o", "--output", type=Path, required=True)
    merge_cmd.add_argument("--default", choices=SIDES)
    merge_cmd.add_argument("--warnings", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "compare":
            if not (args.output or args.json):
                raise ValueError("Supply at least one of -o or --json")
            settings = Settings(**{key: getattr(args, key) for key in vars(Settings())})
            model = compare(read_text(args.a), read_text(args.b), settings)
            if args.output:
                args.output.write_bytes(compact(model).encode("utf-8"))
            if args.json:
                write_json(args.json, model)
            print(f"{len(model['passages'])} passages; {len(changes(model))} changes; "
                  f"{len(model['moves'])} moves; "
                  f"{sum(bool(p['review']) for p in model['passages'])} flagged matches")
        elif args.command == "reconstruct":
            args.output.write_bytes(reconstruct(load_model(args.model), args.side).encode("utf-8"))
        else:
            model = load_model(args.model)
            text, warnings = merge(model, json.loads(read_text(args.decisions)), args.default)
            args.output.write_bytes(text.encode("utf-8"))
            if args.warnings:
                write_json(args.warnings, warnings)
            for warning in warnings:
                print(f"WARNING: {warning}", file=sys.stderr)
    except (ValueError, RuntimeError, OSError) as exc:
        parser.exit(2, f"error: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
