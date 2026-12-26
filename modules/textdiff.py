"""Lossless character/number diff and lightweight markup dependencies."""
from __future__ import annotations

from difflib import SequenceMatcher
import re
from typing import Iterator

from itertools import combinations
from rapidfuzz.distance import Levenshtein

# ASCII digits intentionally exclude Unicode superscripts/subscripts.
ATOMS = re.compile(r"[0-9]+(?:[.,][0-9]+)*|[\s\S]")


def pair_parts(a: str, b: str, next_id: Iterator[int]) -> list:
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


def _overlap(a, b):
    """Insertions at the edge of a consuming edit stay independently selectable."""
    i,j = a
    k,l = b
    if i == j and k == l:
        return i == k
    if i == j:
        return k < i < l
    if k == l:
        return i < k < j
    return max(i,k) < min(j,l)


def _edit_groups(edits):
    """Connected components of truly intersecting pivot edit intervals."""
    groups = []
    for edit in sorted(edits, key=lambda e: (e[0], e[1], e[2])):
        i,j = edit[:2]
        touching = [g for g in groups if any(_overlap((i,j), e[:2]) for e in g)]
        combined = [edit]
        for g in touching:
            groups.remove(g)
            combined.extend(g)
        groups.append(combined)
    return sorted(groups, key=lambda g: (min(e[0] for e in g), max(e[1] for e in g)))


def diff_parts(readings: dict[str, str], sides: list[str], next_id: Iterator[int]) -> list:
    """Medoid-centered exact multiway diff; absent sources have null slots.

    A pair uses the original lexical orientation. Insertion boundaries remain
    separately editable, unless inside a consuming edit in another reading.
    """
    if not readings:
        return []
    present = sorted(readings, key=lambda s: readings[s].encode("utf-8"))
    if len(present) == 1:
        s = present[0]
        return [{"id": next(next_id), **{t: readings[s] if t == s else "" for t in sides}}]
    if len(present) == 2:
        a,b = present
        return [p if isinstance(p,str) else {"id":p["id"], **{
            s: p["A"] if s == a else p["B"] if s == b else None for s in sides}}
            for p in pair_parts(readings[a], readings[b], next_id)]
    tokens = {s: ATOMS.findall(readings[s]) for s in present}
    pivot = min(present, key=lambda s: (
        sum(Levenshtein.distance(tokens[s], tokens[t]) for t in present),
        readings[s].encode("utf-8")))
    x = tokens[pivot]
    edits = []
    for s in present:
        if s == pivot:
            continue
        y = tokens[s]
        for op,i,j,k,l in SequenceMatcher(None,x,y,autojunk=False).get_opcodes():
            if op != "equal":
                edits.append((i,j,s,y[k:l]))
    result = []
    def shared(value):
        if value:
            if result and isinstance(result[-1],str):
                result[-1] += value
            else:
                result.append(value)
    cursor = 0
    for group in _edit_groups(edits):
        start,end = min(e[0] for e in group),max(e[1] for e in group)
        shared("".join(x[cursor:start]))
        alternatives = {}
        for s in sides:
            if s not in readings:
                alternatives[s] = None
                continue
            at = start
            chunks = []
            for i,j,_,replacement in sorted((e for e in group if e[2] == s),key=lambda e:e[:2]):
                chunks.extend(x[at:i])
                chunks.extend(replacement)
                at=j
            chunks.extend(x[at:end])
            alternatives[s] = "".join(chunks)
        if len({alternatives[s] for s in present}) == 1:
            shared(alternatives[pivot])
        else:
            result.append({"id":next(next_id), **alternatives})
        cursor=end
    shared("".join(x[cursor:]))
    for s in present:
        assert "".join(p if isinstance(p,str) else p[s] for p in result) == readings[s]
    return result


def markup_dependencies(parts: list, present: list[str]) -> list[tuple[int,int]]:
    """Warn about separately edited matching Markdown delimiters, not a parser."""
    pairs=set()
    for side in present:
        reading="".join(p if isinstance(p,str) else p[side] for p in parts)
        offsets=[]
        at=0
        for p in parts:
            chunk=p if isinstance(p,str) else p[side]
            if isinstance(p,dict):
                offsets.append((at,at+len(chunk),p))
            at+=len(chunk)
        for marker in ("_","*","**","***","__","___"):
            for start,end,left in offsets:
                if left[side]!=marker:
                    continue
                for s2,e2,right in offsets:
                    if s2<=end or right[side]!=marker:
                        continue
                    if not any(left[t]==right[t]=="" for t in present if t!=side):
                        continue
                    body=reading[end:s2]
                    if body and "\n" not in body and marker not in body and not (body[0].isspace() or body[-1].isspace()):
                        pairs.add(tuple(sorted((left["id"],right["id"]))))
                        break
    return sorted(pairs)
