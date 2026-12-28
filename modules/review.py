"""Advisory triage signals. None of these establishes editorial correctness."""
from collections import defaultdict
import re

from .model import read_parts

INEQUALITY = re.compile(r"(?:[<>]=?|[≤≥])(?=\s*\d)")
UNIT = re.compile(r"\d\s*(°[CF]|K|[mµμnk]?g(?:/L)?|[mµμ]?mol(?:/L)?|[mk]?Pa|[mµμ]?L|%)" +
                  r"(?!\w)")


def signals(model, passages):
    reasons = defaultdict(set)
    labels = defaultdict(set)
    for p in model["passages"]:
        pid = p["pid"]
        readings = [read_parts(p["parts"], lambda _:s) for s in model["sources"] if p["lines"][s]]
        if pid in passages:
            readings.append(passages[pid])
        for pattern,name in ((INEQUALITY,"inequality"),(UNIT,"unit")):
            if len({tuple(pattern.findall(t)) for t in readings}) > 1:
                reasons[pid].add(name)
        for text in readings:
            for row in text.splitlines():
                if row.strip().startswith("|") and row.count("|") >= 3:
                    label = row.split("|")[1].strip()
                    if label and any(c.isalnum() for c in label):
                        labels[label].add(pid)
    for group in labels.values():
        if len(group) > 1:
            for pid in group:
                reasons[pid].add("repeated first cell")
    return {pid:sorted(items) for pid,items in sorted(reasons.items())}
