"""Nonblank segmentation, candidate scoring and global set packing."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from math import isfinite
import re
from typing import Iterator

import numpy as np
from rapidfuzz import process
from rapidfuzz.distance import Levenshtein
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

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
        """Reject invalid configuration before candidate scoring or optimisation."""
        for name in ("min_similarity", "min_weight", "group_penalty",
                     "ambiguity_margin", "review_similarity"):
            value = getattr(self, name)
            if type(value) not in (int, float) or (type(value) is float and not isfinite(value)):
                raise ValueError(f"{name} must be a finite number")
        if not 0 < self.min_similarity <= 1:
            raise ValueError("min_similarity must be in (0, 1]")
        if self.min_weight < 0 or self.group_penalty < 0:
            raise ValueError("weights and penalties must be nonnegative")
        if type(self.max_group) is not int or not 1 <= self.max_group <= 5:
            raise ValueError("max_group must be between 1 and 5")
        if not 0 <= self.ambiguity_margin <= 1 or not 0 <= self.review_similarity <= 1:
            raise ValueError("review thresholds must be between 0 and 1")


@dataclass(frozen=True)
class Segment:
    raw: str
    first: int  # 1-based inclusive physical line
    last: int
    table: tuple | None = None


@dataclass(frozen=True)
class Candidate:
    a: tuple[int, ...]  # 0-based meaningful-line indices
    b: tuple[int, ...]
    similarity: float
    weight: float
    length: int


def segment_text(text: str, mode="line", *, markdown_tables=False) -> tuple[str, list[Segment]]:
    """Attach blank lines to the preceding nonblank line; keep a leading prefix."""
    if mode not in ("line", "paragraph"):
        raise ValueError(f"Unknown segmentation: {mode}")
    lines = PHYSICAL_LINES.findall(text)
    starts = [i for i, line in enumerate(lines) if line.strip()]
    if not starts:
        return text, []
    prefix = "".join(lines[:starts[0]])
    segments = [
        Segment("".join(lines[i:j]), i + 1, j)
        for i, j in zip(starts, starts[1:] + [len(lines)])
    ]
    if markdown_tables:
        from .tables import table_rows
        segments = table_rows(segments)
    if mode == "paragraph":
        # Only join adjacent prose. A table row always keeps its own bounds.
        grouped = []
        start = 0
        for i, current in enumerate(segments):
            if (current.table is not None or current.first != current.last
                    or i+1 == len(segments) or segments[i+1].table is not None):
                if start == i:
                    grouped.append(current)
                else:
                    grouped.append(Segment("".join(s.raw for s in segments[start:i+1]),
                                           segments[start].first, current.last))
                start = i+1
        segments = grouped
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
    def groups(rows):
        for r in ranges(len(rows), settings.max_group):
            if len(r) == 1 or all(rows[i].table is None for i in r):
                yield r, normalized(group_text(rows, r))
    ga, gb = list(groups(a)), list(groups(b))
    paired = {s.table for s in a if s.table} & {s.table for s in b if s.table}
    # Keep insertion order so equal scores reach the optimizer as before.
    pools = {limit: {r: text for r, text in gb if len(r) <= limit}
             for limit in {1, 2, settings.max_group}}
    candidates = []
    for ia, x in ga:
        limit = settings.max_group if len(ia) == 1 else 2 if len(ia) == 2 else 1
        for y, similarity, ib in process.extract_iter(
                x, pools[limit], scorer=Levenshtein.normalized_similarity,
                score_cutoff=settings.min_similarity):
            if paired:
                xkey, ykey = a[ia[0]].table, b[ib[0]].table
                if xkey != ykey and (xkey in paired or ykey in paired):
                    continue
            short = min(len(x), len(y))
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


def optimize_candidates(candidates: list[Candidate], na: int, nb: int, bonuses=None) -> list[Candidate]:
    """Maximum-weight packing, secondarily preferring positional proximity.

    Each meaningful line can be used at most once. Primary scores are rounded
    to integer thousandths. The sum of fractional tie preferences is below
    0.5, so proximity cannot override any distinct integer primary optimum.
    No positional restriction is imposed on moves.
    """
    if not candidates:
        return []
    weights = np.array([round(c.weight * 1000) for c in candidates], dtype=float)
    if bonuses:
        weights += np.array([round(bonuses.get(c, 0) * 1000) for c in candidates])
    proximity = np.array([
        1 - abs((c.a[0] + c.a[-1] + 1) / (2 * na) -
                (c.b[0] + c.b[-1] + 1) / (2 * nb))
        for c in candidates
    ])
    tie = 0.49 * proximity / min(na, nb)
    return _solve_packing(candidates, na, nb, weights + tie)


def physical_range(segments: list[Segment], indices: tuple[int, ...]) -> list[int] | None:
    return [segments[indices[0]].first, segments[indices[-1]].last] if indices else None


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


def contextual_matches(a, b, candidates, selected):
    """Use unique exact first-pass neighbours to resolve competing singletons."""
    singles = [c for c in candidates if len(c.a) == len(c.b) == 1]
    left = Counter(c.a for c in singles)
    right = Counter(c.b for c in singles)
    contested = [c for c in singles if left[c.a] > 1 or right[c.b] > 1]
    if not contested:
        return selected
    counts = [Counter(normalized(s.raw) for s in side) for side in (a, b)]
    anchors = set()
    for c in selected:
        if c.similarity == 1 and len(c.a) == len(c.b) == 1:
            text = normalized(a[c.a[0]].raw)
            if all(count[text] == 1 for count in counts):
                anchors.add((c.a[0], c.b[0]))
    bonuses = {}
    for c in contested:
        support = sum(3 - abs(d) for d in (-2, -1, 1, 2)
                      if (c.a[0]+d, c.b[0]+d) in anchors)
        if support:
            bonuses[c] = min(5, .30 * c.length) * support / 6
    if not bonuses:
        return selected
    return optimize_candidates(candidates, len(a), len(b), bonuses)
