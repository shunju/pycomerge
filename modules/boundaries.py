"""Find interrupted readings using internal word anchors and whole-flank checks."""
from collections import defaultdict
from dataclasses import dataclass
from itertools import pairwise
import re

from rapidfuzz.distance import Levenshtein

from .matching import Segment, normalized, PHYSICAL_LINES


@dataclass(frozen=True)
class BoundaryPolicy:
    words: int = 4
    min_chars: int = 40
    max_gap: int = 8
    similarity: float = .90


def runs(words, size):
    for i in range(len(words)-size+1):
        yield tuple(words[i:i+size]), i


def supported_cuts(words, hits, readings, policy):
    """A chain must explain the entire reading in order, including both ends."""
    chain = sorted(hits)
    if len(chain) < 2 or any(not 1 < b-a <= policy.max_gap+1 for a,b in pairwise(chain)):
        return ()
    start = 0
    cuts = []
    for i,j in pairwise(chain):
        # The next internal anchor predicts a start. Also try nearby sentence ends.
        end = min(pos for pos,_ in hits[j])
        candidates = {pos-offset for pos,offset in hits[j]}
        candidates.update(k for k in range(start+1,end+1) if words[k-1].endswith((".", "!", "?")))
        scored = [(Levenshtein.normalized_similarity(readings[i], " ".join(words[start:k])), k)
                  for k in candidates if start < k <= end]
        if not scored:
            return ()
        score, start = max(scored)
        if score < policy.similarity or sum(v == score for v,_ in scored) != 1:
            return ()
        cuts.append(start)
    if Levenshtein.normalized_similarity(readings[chain[-1]], " ".join(words[start:])) < policy.similarity:
        return ()
    return tuple(cuts)


def fragments(row, cuts):
    first = row.first
    for start,end in pairwise([0,*cuts,len(row.raw)]):
        raw = row.raw[start:end]
        last = first + len(PHYSICAL_LINES.findall(raw))-1
        yield Segment(raw, first, last)
        first = last + int(raw.endswith(("\r","\n")))


def split_interruptions(segments, policy=BoundaryPolicy()):
    readings = {side:[normalized(r.raw) for r in rows] for side,rows in segments.items()}
    # A word run repeated anywhere in one witness is not distinctive there.
    index = {side:{} for side in segments}
    for side, rows in segments.items():
        for i,row in enumerate(rows):
            text = readings[side][i]
            if row.table is None and len(text) >= policy.min_chars:
                for key,k in runs(text.split(), policy.words):
                    index[side][key] = None if key in index[side] else (i,k)
    result = {side:[] for side in segments}
    for side, rows in segments.items():
        for i,row in enumerate(rows):
            text = readings[side][i]
            proposals = set()
            if row.table is None and len(text) >= 2*policy.min_chars:
                words = text.split()
                for other in segments:
                    if other == side:
                        continue
                    hits = defaultdict(list)
                    for key,pos in runs(words, policy.words):
                        match = index[other].get(key)
                        if match and index[side].get(key):
                            j,offset = match
                            hits[j].append((pos,offset))
                    cuts = supported_cuts(words, hits, readings[other], policy)
                    if cuts:
                        proposals.add(cuts)
            if len(proposals) == 1:
                tokens = list(re.finditer(r"\S+",row.raw))
                offsets = [tokens[k].start() for k in proposals.pop()]
                result[side].extend(fragments(row, offsets))
            else:
                result[side].append(row)
    return result
