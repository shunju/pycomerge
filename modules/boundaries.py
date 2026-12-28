"""Conservative word-level boundaries for paragraphs interrupted in another source."""
from collections import defaultdict
import re

from rapidfuzz.distance import Levenshtein

from .matching import Segment, normalized


def split_interruptions(segments):
    """Propose cuts from two long flanks separated by up to eight segments."""
    starts = defaultdict(list)
    for side, rows in segments.items():
        for i, row in enumerate(rows):
            text = normalized(row.raw)
            if row.table is None and len(text) >= 40:
                starts[text[:16]].append((side, i, text))
    result = {}
    for side, rows in segments.items():
        result[side] = []
        for row in rows:
            text = normalized(row.raw)
            cuts = set()
            if row.table is None and len(text) >= 80:
                for other, i, left in starts[text[:16]]:
                    if other == side or len(left) > len(text)-30:
                        continue
                    for tail in segments[other][i+2:i+10]:
                        right = normalized(tail.raw)
                        if tail.table is not None or len(right) < 40 or right[-16:] != text[-16:]:
                            continue
                        # Require a unique continuation, even in repetitive prose.
                        if text.count(right[:20]) != 1:
                            continue
                        n = text.index(right[:20])
                        if min(Levenshtein.normalized_similarity(left, text[:n].rstrip()),
                               Levenshtein.normalized_similarity(right, text[n:])) < .90:
                            continue
                        words = list(re.finditer(r"\S+", row.raw))
                        k = len(text[:n].split())
                        if 0 < k < len(words) and text[n-1] == " ":
                            cuts.add(words[k].start())
            if len(cuts) == 1:
                cut = cuts.pop()
                left, right = row.raw[:cut], row.raw[cut:]
                line = row.first + len(re.findall(r"\r\n?|\n", left))
                if not left.endswith(("\n", "\r")):
                    result[side].extend((Segment(left, row.first, line), Segment(right, line, row.last)))
                    continue
            result[side].append(row)
    return result
