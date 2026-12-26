"""Stable backbone, moved groups, presentation and merged precedence."""
from __future__ import annotations

from itertools import combinations

from .matching import normalized
from .model import SIDES, read_parts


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


def move_groups(model: dict) -> list[list[str]]:
    """Maximal runs moved together: consecutive in both full source orders."""
    moved = (set(model["order"]["A"]) & set(model["order"]["B"])) - set(model["backbone"])
    a, b = (model["order"][s] for s in SIDES)
    bp = {p: i for i, p in enumerate(b)}
    groups: list[list[str]] = []
    previous = None
    for p in a:
        if p in moved:
            if previous in moved and bp[p] == bp[previous] + 1:
                groups[-1].append(p)
            else:
                groups.append([p])
        previous = p
    return groups


def presentation_scores(model: dict, groups: list[list[str]]) -> dict[str, int]:
    """Vote for shorter-before-longer only on reversed move/backbone pairs.

    Use symmetric summed normalized lengths; score a contiguous moved group
    as one section. No one-sided passages or unchanged order influence this.
    """
    lookup = {p["pid"]: p for p in model["passages"]}
    weights = {
        pid: sum(len(normalized(read_parts(p["parts"], lambda _: s))) for s in SIDES)
        for pid, p in lookup.items()
    }
    pos = {s: {p: i for i, p in enumerate(model["order"][s])} for s in SIDES}
    scores = dict.fromkeys(SIDES, 0)
    for group in groups:
        weight = sum(weights[p] for p in group)
        for anchor in model["backbone"]:
            a_first = pos["A"][group[0]] < pos["A"][anchor]
            b_first = pos["B"][group[0]] < pos["B"][anchor]
            if a_first == b_first:
                continue
            for side, moved_first in zip(SIDES, (a_first, b_first)):
                scores[side] += max(0, weights[anchor] - weight if moved_first else weight - weights[anchor])
    return scores


def choose_presentation(model: dict, scores: dict[str, int], mode: str) -> str:
    if mode in SIDES:
        return mode
    if mode == "lexical":
        return model["canonical_side"]
    if mode != "auto":
        raise ValueError("presentation order must be auto, lexical, A or B")
    if scores["A"] == scores["B"]:
        return model["canonical_side"]
    return max(SIDES, key=scores.__getitem__)


def group_location(order: list[str], group: list[str], backbone: list[str]) -> str:
    start, end = order.index(group[0]), order.index(group[-1])
    stable = set(backbone)
    before = next((p for p in reversed(order[:start]) if p in stable), "START")
    after = next((p for p in order[end + 1:] if p in stable), "END")
    label = "+".join(group)
    return f"{before} < {label} < {after}; positions {start + 1}-{end + 1}/{len(order)}"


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


def merge_order(model: dict, active: set[str], picks: dict[str, str]) -> tuple[list[str], list[str]]:
    """Build pairwise precedence constraints and drop conflicting ones explicitly.

    Priority: invariant order > selected move > one-sided placement. Equal
    priorities are broken by canonical passage IDs (not by A/B). For a direct
    contradiction between two move choices, canonical ID order breaks the tie.
    """
    positions = {s: {p: i for i, p in enumerate(model["order"][s])} for s in SIDES}
    moved = {p: m["id"] for m in model["moves"] for p in m["passages"]}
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
