"""pycomerge ordering."""
from __future__ import annotations

from itertools import combinations

from .model import SIDES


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
