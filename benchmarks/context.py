"""Diagnostic alternatives for short labels between long shared passages."""
import re
from collections import defaultdict
from modules.model import read_parts


def proposals(model, *, short=48, long=120):
    rows = {p["pid"]:p for p in model["passages"]}
    def reading(pid,side):
        return read_parts(rows[pid]["parts"],lambda _:side).strip()

    anchors = {pid for pid in model["backbone"]
               if all(len(reading(pid,s)) >= long for s in "AB")}
    groups = defaultdict(lambda: {"A":[], "B":[]})
    for side in "AB":
        previous = None
        pending = []
        for pid in model["order"][side]:
            if pid in anchors:
                for key,item in pending:
                    groups[previous,pid,key][side].append(item)
                previous = pid
                pending = []
            else:
                value = reading(pid,side)
                if value and len(value) <= short:
                    words = re.findall(r"[^\W_]+",value.casefold())
                    if words:
                        pending.append((("first",words[0]),pid))
                        pending.append((("longest",max(words,key=len)),pid))
    candidates = {}
    alternatives = defaultdict(set)
    for (before,after,_),group in groups.items():
        if len(group["A"]) == len(group["B"]) == 1:
            a,b = group["A"][0],group["B"][0]
            alternatives["A",a].add(b)
            alternatives["B",b].add(a)
            candidates[a,b] = before,after
    for (a,b),(before,after) in candidates.items():
        if a != b and len(alternatives["A",a]) == len(alternatives["B",b]) == 1:
            yield dict(A=rows[a]["lines"]["A"],B=rows[b]["lines"]["B"],
                       before=before,after=after,review=True)
