"""Lossless character/number diff and lightweight markup dependencies."""
from __future__ import annotations

from difflib import SequenceMatcher
import re
from typing import Iterator

from .model import SIDES

# ASCII digits intentionally exclude Unicode superscripts/subscripts.
ATOMS = re.compile(r"[0-9]+(?:[.,][0-9]+)*|[\s\S]")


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
