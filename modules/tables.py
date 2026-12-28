"""Conservative Markdown pipe table recognition for row matching."""
from collections import Counter
from dataclasses import replace
import re

from .matching import normalized

SEPARATOR = re.compile(r"\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?")
CAPTION = re.compile(r"table\s+\w+", re.I)


def table_rows(lines):
    """Identify blocks by unique caption and unordered column labels.

    Leave uncertain blocks unbound. Preserve physical wraps inside rows.
    """
    raw = [s.raw.strip() for s in lines]
    starts = [i-1 for i in range(1, len(lines))
              if "|" in raw[i-1] and SEPARATOR.fullmatch(raw[i])]
    blocks = {}
    continuations = set()
    for start in starts:
        end = start+2
        while end < len(lines) and end not in starts and "|" in raw[end]:
            end += 1
        caption = next((raw[j] for j in (start-1, end)
                        if 0 <= j < len(lines) and CAPTION.match(raw[j])), "")
        header = tuple(sorted(normalized(cell).casefold()
                              for cell in re.split(r"(?<!\\)\|", raw[start].strip("|"))))
        key = normalized(caption).casefold(), header
        if blocks:
            previous_end, previous = blocks[next(reversed(blocks))]
            if (previous_end == start-1 and header == previous[1]
                    and re.search(r"\bpage +[0-9]+$", raw[start-1], re.I)):
                key = previous
                continuations.add(start)
        blocks[start] = end, key
    counts = Counter(key for i, (_, key) in blocks.items() if i not in continuations)
    result = []
    end = 0
    for i, line in enumerate(lines):
        if i in blocks:
            end, key = blocks[i]
        if i >= end:
            result.append(line)
            continue
        block = key if key[0] and counts[key] == 1 else ()
        if (i > 0 and not raw[i].startswith("|") and raw[i-1].startswith("|")
                and not raw[i-1].endswith("|") and i not in blocks):
            prev = result.pop()
            line = replace(line, raw=prev.raw + line.raw, first=prev.first)
        result.append(replace(line, table=block))
    return result
