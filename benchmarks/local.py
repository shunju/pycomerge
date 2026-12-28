"""Experimental paragraph links. Never modify the underlying comparison."""
from dataclasses import dataclass, asdict
from itertools import pairwise
import json
from pathlib import Path
from time import perf_counter

from .context import proposals
from modules.comparison import compare
from modules.matching import Settings, PHYSICAL_LINES
from modules.model import read_text, reconstruct, digest

CONTEXT = {"short":48, "long":120}


@dataclass(frozen=True)
class Retry:
    min_similarity: float
    max_group: int = 1
    max_segments: int = 32
    repeat: int = 1

    def __post_init__(self):
        Settings(min_similarity=self.min_similarity, max_group=self.max_group)
        for value in (self.max_segments, self.repeat):
            if type(value) is not int or value < 1:
                raise ValueError("Expected positive integer limits")


def config(data):
    if (not isinstance(data, dict) or set(data) - {"version", "passes","context"}
            or type(data.get("version")) is not int or data["version"] != 1
            or not isinstance(data.get("passes"), list)):
        raise ValueError("Expected version 1 and passes")
    try:
        context = data.get("context", {})
        if not isinstance(context,dict) or set(context) - {"short","long"}:
            raise ValueError("Expected short and long context limits")
        limits = {**CONTEXT, **context}
        if not all(type(v) is int for v in limits.values()) or not 0 < limits["short"] < limits["long"]:
            raise ValueError("Expected positive context limits with short < long")
        return [Retry(**item) for item in data["passes"]], limits
    except TypeError as exc:
        raise ValueError(f"Invalid pass: {exc}") from exc


def links(model):
    return [(p["lines"]["A"], p["lines"]["B"]) for p in model["passages"]
            if all(p["lines"].values())]


def assess(pairs, key):
    report = {}
    for category, targets in key.items():
        counts = dict(exact=0, missing=0, wrong=0, partial=0, correctly_unpaired=0)
        for a, b in targets:
            hits = [(x,y) for x,y in pairs if y[0] <= b[1] and b[0] <= y[1]]
            if not hits:
                status = "missing" if a else "correctly_unpaired"
            elif hits == [(a,b)]:
                status = "exact"
            elif a and all(x[0] <= a[1] and a[0] <= x[1] for x,y in hits):
                status = "partial"
            else:
                status = "wrong"
            counts[status] += 1
        report[category] = counts
    return report


def gaps(model):
    """Keep only closed intervals with no moved or already paired passages."""
    by_id = {p["pid"]:p["lines"] for p in model["passages"]}
    orders = model["order"]
    indices = {s:{pid:i for i,pid in enumerate(order)} for s,order in orders.items()}
    for left,right in pairwise(model["backbone"]):
        groups = [orders[s][indices[s][left]+1:indices[s][right]] for s in "AB"]
        if all(groups) and not any(all(by_id[p].values()) for g in groups for p in g):
            yield [[by_id[p][s] for p in group] for s,group in zip("AB", groups)]


def subdivide(region, anchors):
    """Return open two-sided intervals between noncrossing absolute anchors."""
    anchors = sorted(anchors)
    if any(x[1][1] >= y[1][0] for x,y in pairwise(anchors)):
        return []
    remaining = []
    last = [0,0]
    for pair in anchors + [None]:
        sub = [[r for r in group if last[i] < r[0] and (not pair or r[1] < pair[i][0])]
               for i,group in enumerate(region)]
        if all(sub):
            remaining.append(sub)
        if pair:
            last = [r[1] for r in pair]
    return remaining


def seeded(regions, sources, hints):
    if (not isinstance(hints,dict) or set(hints) != {"sources","anchors"}
            or hints["sources"] != sources or not isinstance(hints["anchors"],list)):
        raise ValueError("Expected anchors bound to these source digests")
    for pair in hints["anchors"]:
        if (not isinstance(pair,list) or len(pair) != 2 or
                not all(isinstance(n,list) and len(n)==2 and all(type(i) is int for i in n)
                        for n in pair)):
            raise ValueError("Expected two inclusive line ranges")
        for region in regions:
            if all(r in g for r,g in zip(pair,region)):
                regions.remove(region)
                regions.extend(subdivide(region,[pair]))
                break
        else:
            raise ValueError("Anchor outside available gap or conflicting with another anchor")
    return regions


def retry(lines, regions, step):
    remaining, proposed = [], []
    for region in regions:
        if max(map(len, region)) > step.max_segments:
            remaining.append(region)
            continue
        chunks = ["".join(source[group[0][0]-1:group[-1][1]]) for source,group in zip(lines,region)]
        local = compare(*chunks, segmentation="paragraph",
                        settings=Settings(min_similarity=step.min_similarity, max_group=step.max_group))
        def absolute(r, i):
            return [n+region[i][0][0]-1 for n in r]
        anchors = [(absolute(x,0),absolute(y,1)) for x,y in links(local)]
        proposed.extend(dict(A=a,B=b,review=True) for a,b in anchors)
        remaining.extend(subdivide(region,anchors))
    return remaining, proposed


def run(texts, steps, hints=None, *, limits=None):
    start = perf_counter()
    model = compare(*texts, segmentation="paragraph")
    if any(reconstruct(model,s) != t for s,t in zip("AB", texts)):
        raise ValueError("Reconstruction failed")
    lines = [PHYSICAL_LINES.findall(t) for t in texts]
    regions = list(gaps(model))
    pairs = links(model)
    key = json.loads(read_text(Path(__file__).with_name("book-key.json")))
    result = dict(version=1, sources=list(map(digest,texts)), passes=list(map(asdict,steps)),
                  baseline=assess(pairs,key), baseline_seconds=perf_counter()-start, runs=[])
    if limits is None:
        limits = CONTEXT
    alternatives = list(proposals(model, **limits))
    # Replace incident edges in a diagnostic copy only.
    touched = {s:{tuple(p[s]) for p in alternatives} for s in "AB"}
    revised = [(a,b) for a,b in pairs if tuple(a) not in touched["A"] and tuple(b) not in touched["B"]]
    revised.extend((p["A"],p["B"]) for p in alternatives)
    result["context"] = dict(limits=limits, candidates=alternatives, scores=assess(revised,key))
    if hints is not None:
        regions = seeded(regions, result["sources"], hints)
        pairs.extend((a,b) for a,b in hints["anchors"])
        result["seeded"] = dict(anchors=hints["anchors"], scores=assess(pairs,key))
    for index,step in enumerate(steps):
        for _ in range(step.repeat):
            start = perf_counter()
            regions, new = retry(lines, regions, step)
            pairs.extend((p["A"],p["B"]) for p in new)
            result["runs"].append(dict(step=index, seconds=perf_counter()-start,
                                       candidates=new, scores=assess(pairs,key)))
            if not new:
                break
    return result
