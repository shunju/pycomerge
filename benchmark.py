"""Measure real-source pairwise matching and cluster reconciliation separately."""
import argparse
import json
import sys
from itertools import combinations
from rapidfuzz.distance import Levenshtein
from modules.matching import segment_text
from pathlib import Path
from statistics import median
from time import perf_counter

from modules.comparison import compare
from modules.model import read_text, changes, reconstruct, read_parts

ROOT = Path(__file__).resolve().parent


def cases():
    directory = ROOT / "examples"
    prefixes = ("Jin2023", "nist")
    for prefix in prefixes:
        reads = {label: directory / prefix.lower() / f"{prefix}-{label}.txt"
                 for label in ("gemma", "granite", "ornith", "quark")}
        order = ("gemma", "ornith", "quark", "granite")
        for count in (2, 3, 4):
            labels = order[:count] if count < 4 else sorted(reads)
            paths = [reads[label] for label in labels]
            yield f"{prefix}-{count}", paths, "min"
            if count == 4:
                yield f"{prefix}-{count}-mean", paths, "mean"
    editions = [directory / "frankenstein" / f"frankenstein-{edition}.txt"
                for edition in ("1818-ch4", "1831-ch5")]
    yield "frankenstein", editions, "min"


def coverage(model):
    """Count each source character once per pair, including whitespace."""
    anchors = set(model["backbone"])
    moved = {pid for group in model["moves"] for pid in group["passages"]}
    for a, b in combinations(model["sources"], 2):
        counts = dict(backbone=0, moved=0, other=0, unmatched_left=0, unmatched_right=0)
        for p in [dict(pid=None, parts=model["prefix"])] + model["passages"]:
            x, y = (read_parts(p["parts"], lambda _: s) if p["pid"] is None or p["lines"][s] else ""
                    for s in (a, b))
            equal = sum(i2-i for op,i,i2,_,_ in Levenshtein.opcodes(x,y) if op == "equal")
            pid = p["pid"]
            bucket = "moved" if pid in moved else "backbone" if pid in anchors else "other"
            counts[bucket] += equal
            counts["unmatched_left"] += len(x)-equal
            counts["unmatched_right"] += len(y)-equal
        shared = counts["backbone"] + counts["moved"] + counts["other"]
        for side in ("left", "right"):
            length = shared + counts["unmatched_" + side]
            counts[side + "_matched_pct"] = round(100 * shared / length, 2) if length else None
        yield a+b, counts


def peak_kib():
    """Process high-water mark, including earlier cases, on Linux or macOS."""
    if sys.platform not in ("linux", "darwin"):
        return None
    import resource
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak // 1024 if sys.platform == "darwin" else peak


def profile(texts, segmentation, mode="min", adaptive=False, markdown_tables=False):
    timings = {}
    start = perf_counter()
    model = compare(*texts, timings=timings, segmentation=segmentation, cluster_similarity_mode=mode, adaptive=adaptive, markdown_tables=markdown_tables)
    timings["total"] = perf_counter()-start
    blocks = [segment_text(t, segmentation, markdown_tables=markdown_tables)[1] for t in texts]
    result = dict(segmentation=segmentation, segments=list(map(len, blocks)),
                  longest=[max((len(s.raw) for s in group), default=0) for group in blocks],
                  timings=timings, coverage=dict(coverage(model)),
                  rejected=len(model["rejected_links"]), decisions=len(changes(model)))
    result.update(markdown_tables=markdown_tables, peak_kib=peak_kib(), adaptive=adaptive, passages=len(model["passages"]))
    return result


def full_books():
    paths = [ROOT / "examples" / "frankenstein" / f"frankenstein-{year}.txt"
             for year in (1818, 1831)]
    texts = [read_text(path) for path in paths]
    return texts


def benchmark_full_books(segmentation="line", detailed=False, adaptive=False, markdown_tables=False):
    texts = full_books()
    if detailed:
        print(json.dumps(profile(texts, segmentation, adaptive=adaptive, markdown_tables=markdown_tables)))
        return
    start = perf_counter()
    timings = {}
    model = compare(*texts, timings=timings, segmentation=segmentation, adaptive=adaptive, markdown_tables=markdown_tables)
    assert all(reconstruct(model, side) == text for side, text in zip("AB", texts))
    print("Physical lines per source:", [len(text.splitlines()) for text in texts])
    print(f"Pairwise: {timings['pairwise']:.3f}s")
    print(f"Reconciliation: {timings['reconciliation']:.3f}s")
    print(f"Total including reconstruction check: {perf_counter() - start:.3f}s")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--full-books", action="store_true",
        help="Compare the full historical editions (computationally costly)",
    )
    parser.add_argument("--markdown-tables", action="store_true",
                        help="Recognise Markdown pipe tables and preserve row boundaries")
    parser.add_argument("--segmentation", choices=("line", "paragraph"), default="line")
    parser.add_argument("--adaptive", action="store_true", help="Enable fragment matching")
    parser.add_argument("--profile", action="store_true", help="One JSON record per case")
    parser.add_argument("--config", type=Path, help="Full-book paragraph retry experiment")
    parser.add_argument("--hints", type=Path, help="Source-bound local anchors")
    args = parser.parse_args()
    if args.hints and not args.config:
        parser.error("--hints requires --config")
    if args.config:
        from benchmarks.local import config, run
        if not args.full_books or args.segmentation != "paragraph" or args.adaptive or args.markdown_tables or args.profile:
            parser.error("--config requires --full-books --segmentation paragraph alone")
        try:
            steps, limits = config(json.loads(read_text(args.config)))
            hints = json.loads(read_text(args.hints)) if args.hints else None
            if args.hints and hints is None:
                raise ValueError("Expected a hint object")
            print(json.dumps(run(full_books(), steps, hints, limits=limits)))
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        return
    if args.full_books:
        benchmark_full_books(args.segmentation, args.profile, args.adaptive, args.markdown_tables)
        return
    if args.profile:
        for name, paths, mode in cases():
            print(json.dumps(dict(case=name, **profile([read_text(p) for p in paths], args.segmentation, mode, args.adaptive, args.markdown_tables))))
        return
    print("case,clusters,text_and_structural_decisions,presence,moves,rejected_links,review_passages,weak_pairs,pairwise_s,reconcile_s,total_s")
    for name, paths, mode in cases():
        texts = [read_text(p) for p in paths]
        measurements = []
        for _ in range(3):
            timings = {}
            start = perf_counter()
            model = compare(*texts, cluster_similarity_mode=mode, segmentation=args.segmentation, adaptive=args.adaptive, markdown_tables=args.markdown_tables, timings=timings)
            measurements.append((timings["pairwise"], timings["reconciliation"], perf_counter() - start))
        weak = sum(note.startswith("Mean accepted weak pair") for p in model["passages"] for note in p["review"])
        review = {p["pid"] for p in model["passages"] if p["review"]}
        review.update(p for r in model["rejected_links"] for p in r["passages"])
        times = ",".join(f"{median(col):.4f}" for col in zip(*measurements))
        print(f"{name},{len(model['passages'])},{len(changes(model))},{len(model['presence'])},"
              f"{len(model['moves'])},{len(model['rejected_links'])},{len(review)},{weak},{times}")


if __name__ == "__main__":
    main()
