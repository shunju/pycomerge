"""Measure table correspondences using checked-in readings and a separate key."""
import json
from itertools import combinations
from pathlib import Path
from time import perf_counter
from modules.comparison import compare
from modules.model import read_text, reconstruct

ROOT = Path(__file__).resolve().parent / "examples" / "water-report"


def readings():
    keys = json.loads(read_text(ROOT / "rows.json"))
    return {s: (read_text(ROOT / f"{s}.md"), {int(i): tuple(k) for i,k in rows.items()})
            for s,rows in keys.items()}


def score(m, keys):
    """Count all implied row links, penalising cross-products in coarse blocks."""
    actual = set()
    for p in m["passages"]:
        rows = {}
        for s, span in p["lines"].items():
            if span:
                rows[s] = {keys[s][i] for i in range(span[0], span[1]+1) if i in keys[s]}
        for a,b in combinations(rows, 2):
            actual.update((a,b,x,y) for x in rows[a] for y in rows[b])
    expected = {(a,b,x,x) for a,b in combinations(keys, 2)
                for x in set(keys[a].values()) & set(keys[b].values())}
    return dict(correct=len(actual & expected), missed=len(expected-actual),
                wrong_table=sum(x[0]!=y[0] for _,_,x,y in actual),
                wrong_row=sum(x[0]==y[0] and x!=y for _,_,x,y in actual))


def main():
    data = readings()
    for mode, tables in (("line", False), ("paragraph", False), ("line", True), ("paragraph", True)):
        start = perf_counter()
        m = compare(*(t for t,_ in data.values()), segmentation=mode, markdown_tables=tables)
        elapsed = perf_counter()-start
        assert all(reconstruct(m,s)==t for s,(t,_) in data.items())
        print(mode, "tables" if tables else "plain", round(elapsed,3), score(m,{s:k for s,(_,k) in data.items()}))


if __name__ == "__main__":
    main()
