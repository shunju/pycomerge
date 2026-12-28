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
    if (not isinstance(data, dict) or set(data) != {"version", "passes"}
            or type(data["version"]) is not int or data["version"] != 1
            or not isinstance(data["passes"], list)):
        raise ValueError("Expected version 1 and passes")
    try:
        return [Retry(**item) for item in data["passes"]]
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
        for x,y in links(local):
            proposed.append(dict(A=absolute(x,0), B=absolute(y,1), review=True))
        if not links(local):
            remaining.append(region)
            continue
        # The original outer anchors still bound the first and last subgaps.
        end = tuple([len(PHYSICAL_LINES.findall(t))+1]*2 for t in chunks)
        bounds = [([0,0],[0,0])] + links(local) + [end]
        bounds[1:-1] = sorted(bounds[1:-1])
        if any(x[1][1] >= y[1][0] for x,y in pairwise(bounds)):
            continue
        for lo,hi in pairwise(bounds):
            sub = [[r for r in group if absolute(lo[i],i)[1] < r[0]
                    and r[1] < absolute(hi[i],i)[0]] for i,group in enumerate(region)]
            if all(sub):
                remaining.append(sub)
    return remaining, proposed


def run(texts, steps):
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
    alternatives = list(proposals(model))
    # Replace incident edges in a diagnostic copy only.
    touched = {s:{tuple(p[s]) for p in alternatives} for s in "AB"}
    revised = [(a,b) for a,b in pairs if tuple(a) not in touched["A"] and tuple(b) not in touched["B"]]
    revised.extend((p["A"],p["B"]) for p in alternatives)
    result["context"] = dict(candidates=alternatives, scores=assess(revised,key))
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
