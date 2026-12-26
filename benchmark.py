"""Small reproducible stress benchmark; not a corpus accuracy evaluation."""
import random
import string
from time import perf_counter

from modules.comparison import compare
from modules.model import reconstruct


def main():
    rng = random.Random(137)
    a = ["".join(rng.choices(string.ascii_lowercase + " ", k=100)) for _ in range(100)]
    b = [x[:50] + ("z" if x[50] != "z" else "y") + x[51:] for x in a]
    identities = list(range(100))
    for _ in range(5):
        old = rng.randrange(len(b))
        new = rng.randrange(len(b))
        b.insert(new, b.pop(old))
        identities.insert(new, identities.pop(old))
    x, y = "\n".join(a) + "\n", "\n".join(b) + "\n"
    start = perf_counter()
    model = compare(x, y)
    elapsed = perf_counter() - start
    pairs = [p for p in model["passages"] if all(p["lines"].values())]
    correct = sum(
        p["lines"]["A"][0] - 1 == identities[p["lines"]["B"][0] - 1]
        and p["line_counts"] == {"A": 1, "B": 1}
        for p in pairs
    )
    assert reconstruct(model, "A") == x
    assert reconstruct(model, "B") == y
    print(f"100 lines per version, {len(x.encode())} and {len(y.encode())} bytes; "
          f"all 100 lines modified, five random relocation operations.")
    print(f"Correct 1:1 correspondences: {correct}/100; "
          f"move decisions: {len(model['moves'])}; elapsed: {elapsed:.3f} s")
    assert correct == 100


if __name__ == "__main__":
    main()
