"""Measure real-source pairwise matching and cluster reconciliation separately."""
import argparse
from pathlib import Path
from statistics import median
from time import perf_counter

from modules.comparison import compare
from modules.model import read_text, changes, reconstruct

ROOT = Path(__file__).resolve().parent


def cases():
    directory = ROOT / "examples"
    prefixes = ("Jin2023", "nist")
    for prefix in prefixes:
        reads = {label: directory / f"{prefix}-{label}.txt"
                 for label in ("gemma", "granite", "ornith", "quark")}
        order = ("gemma", "ornith", "quark", "granite")
        for count in (2, 3, 4):
            labels = order[:count] if count < 4 else sorted(reads)
            paths = [reads[label] for label in labels]
            yield f"{prefix}-{count}", paths, "min"
            if count == 4:
                yield f"{prefix}-{count}-mean", paths, "mean"
    editions = sorted(directory.glob("frankenstein-*.txt"))
    yield "frankenstein", editions, "min"


def benchmark_full_books():
    paths = sorted((ROOT / "benchmark_inputs").glob("frankenstein-*.txt"))
    texts = [read_text(path) for path in paths]
    start = perf_counter()
    timings = {}
    model = compare(*texts, timings=timings)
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
    if parser.parse_args().full_books:
        benchmark_full_books()
        return
    print("case,clusters,text_and_structural_decisions,presence,moves,rejected_links,review_passages,weak_pairs,pairwise_s,reconcile_s,total_s")
    for name, paths, mode in cases():
        texts = [read_text(p) for p in paths]
        measurements = []
        for _ in range(3):
            timings = {}
            start = perf_counter()
            model = compare(*texts, cluster_similarity_mode=mode, timings=timings)
            measurements.append((timings["pairwise"], timings["reconciliation"], perf_counter() - start))
        weak = sum(note.startswith("Mean accepted weak pair") for p in model["passages"] for note in p["review"])
        review = {p["pid"] for p in model["passages"] if p["review"]}
        review.update(p for r in model["rejected_links"] for p in r["passages"])
        times = ",".join(f"{median(col):.4f}" for col in zip(*measurements))
        print(f"{name},{len(model['passages'])},{len(changes(model))},{len(model['presence'])},"
              f"{len(model['moves'])},{len(model['rejected_links'])},{len(review)},{weak},{times}")


if __name__ == "__main__":
    main()
