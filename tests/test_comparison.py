from __future__ import annotations

import random

import pytest

from modules.comparison import compare
from modules.matching import Settings
from modules.model import changes, read_text
from modules.decisions import merge
from .helpers import EXAMPLES, check_roundtrip


def test_split_join_and_move_combined():
    a = "Leading paragraph with uniquely identifiable context.\n\n"
    b = "The compound was tested. The sample was prepared by heating.\n\n"
    c = "The different concluding paragraph contains a great deal of distinctive content.\n"
    x = a + b + c
    y = a + c + "The compound was tested.\nThe sample was prepared by cooling.\n"
    model = check_roundtrip(x, y)
    group = next(p for p in model["passages"] if p["lines"]["A"][0] == 3)
    assert group["lines"]["B"] == [4, 5]
    assert group["pid"] in {p for m in model["moves"] for p in m["passages"]}


def test_synthetic_example():
    a, b = (read_text(EXAMPLES / f"synthetic_{s}.txt") for s in ("A", "B"))
    model = check_roundtrip(a, b)
    assert any(p["lines"] == {"A": [9, 10], "B": [5, 7]} for p in model["passages"])
    assert len(model["moves"]) == 2
    assert any(c["A"] == "21.5" and c["B"] == "23.8" for c in changes(model).values())
    assert model["dependencies"]


def test_reverse_and_settings():
    a, b = (read_text(EXAMPLES / f"Jin2023-{side}.txt") for side in ("gemma", "ornith"))
    m,n = [compare(x,y,group_repeated=True) for x,y in [(a,b),(b,a)]]
    assert m["presentation_side"] != n["presentation_side"]
    assert m["order"]["A"] == n["order"]["B"]
    assert m["order"]["B"] == n["order"]["A"]
    assert m["groups"] == n["groups"]
    assert m["backbone"] == n["backbone"]
    assert {i:(c["A"],c["B"]) for i,c in changes(m).items()} == {
        i:(c["B"],c["A"]) for i,c in changes(n).items()}
    assert m == compare(a,b,group_repeated=True)
    records = [[cid, "A" if n % 2 else "B", c["A" if n % 2 else "B"]]
               for n,(cid,c) in enumerate(changes(m).items())]
    inverse = [[cid, "B" if side=="A" else "A", text] for cid,side,text in records]
    assert merge(m,records)[0] == merge(n,inverse)[0]
    assert compare(a,b,presentation_order="A")["presentation_side"] == "A"
    assert compare(a,b,presentation_order="B")["presentation_side"] == "B"
    assert compare(a,b,presentation_order="lexical")["presentation_side"] == m["canonical_side"]


def test_heuristic_is_not_lexical():
    a = "Title\nShort note.\n" + "Long distinct paragraph " * 20 + "\n"
    b = "Title\n" + "Long distinct paragraph " * 20 + "\nShort note.\n"
    m = check_roundtrip(a,b)
    assert m["canonical_side"] == "B" and m["presentation_side"] == "A"


def test_random_unique_paragraph_permutations():
    rng = random.Random(42)
    # Distinct text, random ordering, one spelling change, one omission.
    vocab = ["".join(rng.choices("abcdefghijklmnopqrstuvwxyz", k=60)) for _ in range(10)]
    for _ in range(12):
        a = list(vocab)
        b = list(vocab)
        rng.shuffle(b)
        missing = b.pop()
        b[0] = "X" + b[0][1:]
        x, y = "\n".join(a) + "\n", "\n".join(b) + "\n"
        model = check_roundtrip(x, y)
        assert sum(all(p["lines"].values()) for p in model["passages"]) == 9
        for p in model["passages"]:
            if all(p["lines"].values()):
                assert a[p["lines"]["A"][0] - 1][1:] == b[p["lines"]["B"][0] - 1][1:]


def test_identical_repeated_lines_no_changes():
    text = "Repeated line.\n" * 10
    model = check_roundtrip(text, text)
    assert changes(model) == {}
    assert model["order"]["A"] == model["order"]["B"]


def test_low_similarity_review_without_rejection():
    model = compare("abcdefghij\n", "abcdefgXYZ\n", Settings(min_similarity=.65, review_similarity=.85))
    assert len(model["passages"]) == 1
    assert model["passages"][0]["review"]
    model = compare("abcdefghij\n", "abcdefgXYZ\n", Settings(min_similarity=.75))
    assert len(model["passages"]) == 2


def test_settings_are_not_mutated():
    settings = Settings()
    original = vars(settings).copy()
    compare("A\n", "B\n", settings, group_repeated=True)
    assert vars(settings) == original


@pytest.mark.parametrize("grouped", [False, True])
def test_known_correspondences_and_joint_moves(grouped):
    title = "Archive inventory.\n"
    moved = ["Cedar voucher.\n", "Copper tally.\n", "Parcel stamp.\n"]
    stable = [
        "The inventory records entries from the eastern gallery, including receipts for two framed landscapes.\n",
        "Renovation plans describe the skylight supports and the route to the temporary entrance.\n",
    ]
    a = title + "".join(moved + stable) + "Crimson ledger only.\n"
    b = title + "".join(stable + moved) + "Amber seal only.\n"
    model = check_roundtrip(a, b, group_repeated=grouped)
    actual = {
        passage["lines"]["A"][0]: passage["lines"]["B"][0]
        for passage in model["passages"] if all(passage["lines"].values())
    }
    assert actual == {1: 1, 2: 4, 3: 5, 4: 6, 5: 2, 6: 3}
    assert sorted(
        side for passage in model["passages"]
        for side in ("A", "B") if passage["lines"][side] is None
    ) == ["A", "B"]
    assert [len(move["passages"]) for move in model["moves"]] == [3]


def test_jin_pair_roundtrips():
    a, b = (read_text(EXAMPLES / f"Jin2023-{side}.txt") for side in ("gemma", "ornith"))
    check_roundtrip(a, b)


@pytest.mark.parametrize("grouped", [False, True])
def test_in_order_correspondences_with_distinct_omissions(grouped):
    start = "# Gallery register.\n"
    middle = "| Shelf | Ledger number |\n| Birch | 128 |\n"
    end = "Inventory completed before noon.\n"
    a = start + "Scarlet shipping tag.\n" + middle + end
    b = start + middle + "An extra bronze label.\n" + end
    model = check_roundtrip(a, b, group_repeated=grouped)
    assert {
        p["lines"]["A"][0]: p["lines"]["B"][0]
        for p in model["passages"] if all(p["lines"].values())
    } == {1: 1, 3: 2, 4: 3, 5: 5}
    assert sorted(
        side for p in model["passages"] for side in ("A", "B")
        if p["lines"][side] is None
    ) == ["A", "B"]
