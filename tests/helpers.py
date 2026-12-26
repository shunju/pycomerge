from __future__ import annotations

from pathlib import Path

from modules.comparison import compare
from modules.model import changes, reconstruct, fingerprint
from modules.decisions import merge

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def complete(model, side):
    return [[cid, side, p[side]] for cid, p in changes(model).items()]


def check_roundtrip(a, b, **kwargs):
    model = compare(a, b, **kwargs)
    for side, expected in zip(("A", "B"), (a, b)):
        copy = model
        assert reconstruct(copy, side).encode("utf-8") == expected.encode("utf-8")
        assert merge(copy, complete(copy, side)) == (expected, [])
    return model
