"""Pairwise set packing followed by conservative multi-source cluster reconciliation."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations
from time import perf_counter
from rapidfuzz.distance import Levenshtein

from .matching import (
    Candidate, contextual_matches, Settings, Segment, generate_candidates, optimize_candidates,
    normalized, group_text, physical_range, ambiguity_notes,
)

Node = tuple[str, int]


@dataclass(frozen=True)
class Link:
    a: str
    b: str
    candidate: Candidate
    notes: tuple[str, ...] = ()

    @property
    def nodes(self) -> frozenset[Node]:
        return frozenset([(self.a, i) for i in self.candidate.a] +
                         [(self.b, i) for i in self.candidate.b])


def pairwise_links(texts: dict[str, str], segments: dict[str, list[Segment]],
                   orientation: list[str], settings: Settings, timings=None) -> list[Link]:
    links = []
    for a, b in combinations(orientation, 2):
        sa, sb = segments[a], segments[b]
        if texts[a] == texts[b]:
            selected = [Candidate((i,), (i,), 1.0, len(normalized(seg.raw)),
                                  len(normalized(seg.raw))) for i, seg in enumerate(sa)]
            candidates = []
        else:
            start = perf_counter()
            candidates = generate_candidates(sa, sb, settings)
            middle = perf_counter()
            selected = optimize_candidates(candidates, len(sa), len(sb))
            selected = contextual_matches(sa, sb, candidates, selected)
            if timings is not None:
                timings["solver"] += perf_counter() - middle
                timings["generation"] += middle - start
                timings["candidates"] += len(candidates)
        by_left, by_right = defaultdict(list), defaultdict(list)
        for option in candidates:
            by_left[option.a].append(option)
            by_right[option.b].append(option)
        for c in selected:
            options = by_left[c.a] + by_right[c.b]
            notes = ambiguity_notes(c, options, settings.ambiguity_margin,
                                    {"a": sa, "b": sb})
            # Replace local pair labels, not arbitrary letters in diagnostic text.
            notes = [f"Pair {a}/{b}: Alternative {a if n.startswith('Alternative A ') else b} "
                     + n.split(" ", 2)[2] for n in notes]
            links.append(Link(a, b, c, tuple(notes)))
    return links


def intervals(nodes: frozenset[Node], orientation: list[str]) -> dict[str, tuple[int, ...]]:
    return {s: tuple(sorted(i for side, i in nodes if side == s)) for s in orientation}


def pair_scores(spans: dict[str, tuple[int, ...]], segments: dict[str, list[Segment]]) -> dict[tuple[str, str], float]:
    readings = {s: normalized(group_text(segments[s], inds)) for s, inds in spans.items() if inds}
    return {(a, b): Levenshtein.normalized_similarity(x, y)
            for (a, x), (b, y) in combinations(readings.items(), 2)}


def aggregate(scores: dict, mode: str) -> float | None:
    if not scores:
        return None
    return min(scores.values()) if mode == "min" else sum(scores.values()) / len(scores)


def reconcile(segments: dict[str, list[Segment]], orientation: list[str],
              links: list[Link], settings: Settings, mode: str):
    """Rank links, merge all touched clusters only if their full union is admissible.

    Singletons partition all segments even when no link survives. Every extension
    has a concrete pairwise link touching the clusters it joins. No gap filling.
    """
    if mode not in ("min", "mean"):
        raise ValueError("cluster similarity mode must be min or mean")
    rank = {s: i for i, s in enumerate(orientation)}
    owner = {(s, i): frozenset({(s, i)}) for s in orientation for i in range(len(segments[s]))}
    rejected = []
    ordered = sorted(links, key=lambda l: (-l.candidate.weight, -l.candidate.similarity,
        rank[l.a], rank[l.b], l.candidate.a, l.candidate.b))
    for link in ordered:
        touched = {owner[n] for n in link.nodes}
        if len(touched) == 1:
            continue
        union = frozenset().union(*touched)
        spans = intervals(union, orientation)
        reason = None
        for s, inds in spans.items():
            if inds and (len(inds) > settings.max_group or inds[-1]-inds[0]+1 != len(inds)):
                reason = f"{s} interval noncontiguous or exceeds max_group"
                break
        if reason is None:
            scores = pair_scores(spans, segments)
            score = aggregate(scores, mode)
            if score is not None and score < settings.min_similarity:
                detail = ", ".join(f"{a}/{b}={v:.3f}" for (a,b),v in scores.items())
                reason = f"cluster {mode}={score:.3f} below threshold ({detail})"
        if reason is not None:
            rejected.append((link, reason))
            continue
        for n in union:
            owner[n] = union
    clusters = sorted(set(owner.values()), key=lambda c: tuple(
        min((i for side,i in c if side == s), default=len(segments[s])) for s in orientation))
    # Previous rejection no longer relevant if all endpoints eventually coalesce.
    rejected = [(l, r) for l,r in rejected if len({owner[n] for n in l.nodes}) > 1]
    return clusters, owner, rejected


def cluster_sources(texts, segments, orientation, settings, mode, timings=None):
    start = perf_counter()
    if timings is not None:
        timings.update(generation=0., solver=0., candidates=0)
    links = pairwise_links(texts, segments, orientation, settings, timings)
    middle = perf_counter()
    clusters, owner, rejected = reconcile(segments, orientation, links, settings, mode)
    if timings is not None:
        timings.update(pairwise=middle-start, reconciliation=perf_counter()-middle)
    return clusters, owner, links, rejected
