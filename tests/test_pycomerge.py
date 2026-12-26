"""Losslessness, known correspondences, independent choices and regressions."""
from __future__ import annotations

from itertools import product
from pathlib import Path
import json
import random

import pytest

from pycomerge import (
    Settings, Candidate, ambiguity_notes, changes, compact, compare, digest,
    diff_parts, generate_candidates, maximum_weight_backbone, merge, 
    optimize_candidates, parse_decisions, read_text, reconstruct, segment_text,
    counter, main,
)

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def complete(model, side):
    return [[i, side, change[side]] for i, change in sorted(changes(model).items())]


def assert_roundtrip(a, b, model=None):
    model = compare(a, b) if model is None else model
    for side, expected in (("A", a), ("B", b)):
        assert reconstruct(model, side).encode("utf-8") == expected.encode("utf-8")
        result, warnings = merge(model, complete(model, side))
        assert result == expected
        assert warnings == []
    return model


@pytest.mark.parametrize("a,b", [
    ("", ""),
    ("", "word\n"),
    ("\t\n\r\n", "   "),
    ("\n\t\nA\r\n\r\nB", "A\nB\n"),
    ("\ufeffTitle\r\nCu²+\r\n", "Title\nCu₂+"),
    ("The same\n", "The same\n"),
    ("Curly {braces} | pipes \\ backslash\n", 'Curly {"braces"} | pipes \\ backslash\n'),
    ("a\rb\r", "b\ra"),
])
def test_roundtrip_edges(a, b):
    assert_roundtrip(a, b)


def test_blank_lines_excluded():
    prefix, segments = segment_text("\n \t\r\nThis\n \nThat\r\n")
    assert prefix == "\n \t\r\n"
    assert len(segments) == 2
    assert (segments[0].first, segments[0].last) == (3, 4)
    assert segments[0].raw == "This\n \n"
    assert segments[1].raw == "That\r\n"


def test_number_grouping_and_unicode_independence():
    parts = diff_parts("The value 21.5 and Cu²(H₂).", "The value 23.8 and Cu₂(H³).", counter())
    variants = [p for p in parts if isinstance(p, dict)]
    assert [(p["A"], p["B"]) for p in variants] == [
        ("21.5", "23.8"), ("²", "₂"), ("₂", "³")
    ]


def test_global_optimizer_not_greedy():
    candidates = [
        Candidate((0,), (0,), .98, 98, 100),
        Candidate((0,), (1,), .96, 96, 100),
        Candidate((1,), (0,), .97, 97, 100),
        Candidate((1,), (1,), .60, 60, 100),
    ]
    got = optimize_candidates(candidates, 2, 2)
    assert {(c.a, c.b) for c in got} == {((0,), (1,)), ((1,), (0,))}


def test_similarity_cutoff_and_weight_cutoff():
    a, b = [segment_text(x)[1] for x in ("abcdef\n", "abcdeX\n")]
    assert not generate_candidates(a, b, Settings(min_similarity=.9))
    assert generate_candidates(a, b, Settings(min_similarity=.8))
    assert not generate_candidates(a, b, Settings(min_similarity=.8, min_weight=10))


def test_ambiguous_match_flag():
    selected = Candidate((0,), (0,), .98, 98, 100)
    other = Candidate((0,), (1,), .96, 96, 100)
    assert ambiguity_notes(selected, [selected, other], .05)
    assert not ambiguity_notes(selected, [selected, other], .01)


def test_backbone_prefers_long_text():
    assert maximum_weight_backbone(["P1", "P2", "P3"], ["P2", "P3", "P1"],
                                   {"P1": 500, "P2": 10, "P3": 15}) == ["P1"]


def test_split_join_and_move_combined():
    a = "Leading paragraph with uniquely identifiable context.\n\n"
    b = "The compound was tested. The sample was prepared by heating.\n\n"
    c = "The different concluding paragraph contains a great deal of distinctive content.\n"
    x = a + b + c
    y = a + c + "The compound was tested.\nThe sample was prepared by cooling.\n"
    model = assert_roundtrip(x, y)
    group = next(p for p in model["passages"] if p["lines"]["A"][0] == 3)
    assert group["lines"]["B"] == [4, 5]
    assert group["pid"] in {m["passage"] for m in model["moves"]}


def test_synthetic_example():
    a, b = (read_text(EXAMPLES / f"synthetic_{s}.txt") for s in ("A", "B"))
    model = assert_roundtrip(a, b)
    assert any(p["lines"] == {"A": [9, 10], "B": [5, 7]} for p in model["passages"])
    assert len(model["moves"]) == 2
    assert any(c["A"] == "21.5" and c["B"] == "23.8" for c in changes(model).values())
    assert model["dependencies"]


def test_swap_equivalence_and_repeatability():
    a, b = (read_text(EXAMPLES / f"synthetic_{s}.txt") for s in ("A", "B"))
    m, n = compare(a, b), compare(b, a)
    assert m == compare(a, b)
    assert m["order"]["A"] == n["order"]["B"]
    assert m["backbone"] == n["backbone"]
    assert {i: (c["A"], c["B"]) for i, c in changes(m).items()} == {
        i: (c["B"], c["A"]) for i, c in changes(n).items()
    }
    picks = [[i, "B" if i % 2 else "A"] for i in changes(m)]
    inverse = [[i, "A" if s == "B" else "B"] for i, s in picks]
    assert merge(m, picks)[0] == merge(n, inverse)[0]


def test_markup_conflict_best_effort():
    model = compare("**_Research Article_**\n", "**Research Article**\n")
    a, b = model["dependencies"][0]["ids"]
    picks = complete(model, "A")
    picks = [[i, "B", changes(model)[i]["B"]] if i == b else r for r in picks for i in [r[0]]]
    text, warnings = merge(model, picks)
    assert text == "**_Research Article**\n"
    assert any(f"change {a}=A, change {b}=B" in w for w in warnings)


def test_move_conflicts_and_cycle_best_effort():
    # Long anchor retains its position; two small passages cross each other
    # and the anchor. Mixed move selections can directly contradict.
    anchor = "Anchor with considerable unique content. " * 8 + "\n"
    a, b = "Short alpha\n", "Different beta\n"
    model = assert_roundtrip(a + b + anchor, anchor + b + a)
    assert len(model["moves"]) == 2
    picks = complete(model, "A")
    target = model["moves"][0]["id"]
    picks = [[r[0], "B", changes(model)[r[0]]["B"]] if r[0] == target else r for r in picks]
    output, warnings = merge(model, picks)
    assert sorted(output.splitlines()) == sorted((a + b + anchor).splitlines())
    assert any("Contradictory move choices" in w or "Ordering cycle" in w for w in warnings)


def test_all_mixed_choices_can_merge_with_warnings():
    a = "A large central anchor has much more text than the two short passages.\nFirst short.\nSecond short.\n"
    b = "Second short.\nFirst short.\nA large central anchor has much more text than the two short passages.\n"
    model = assert_roundtrip(a, b)
    ids = list(changes(model))
    for labels in product("AB", repeat=len(ids)):
        out, warnings = merge(model, list(map(list, zip(ids, labels))))
        assert sorted(out.splitlines()) == sorted(a.splitlines())
        assert isinstance(warnings, list)


def test_decision_validation():
    model = compare("value 1\n", "value 2\n")
    i = next(iter(changes(model)))
    with pytest.raises(ValueError, match="Missing"):
        parse_decisions(model, [])
    with pytest.raises(ValueError, match="Duplicate"):
        parse_decisions(model, [[i, "A"], [i, "B"]])
    with pytest.raises(ValueError, match="Invalid"):
        parse_decisions(model, [[999, "A"]])
    assert parse_decisions(model, [[i, "A", "wrong"]])[1]
    assert parse_decisions(model, [], "A")[1]


def test_reconstruction_detects_tampering():
    model = compare("hello\n", "hello\n")
    model["passages"][0]["parts"][0] = "tampered\n"
    with pytest.raises(ValueError, match="digest mismatch"):
        reconstruct(model, "A")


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
        model = assert_roundtrip(x, y)
        assert sum(all(p["lines"].values()) for p in model["passages"]) == 9
        for p in model["passages"]:
            if all(p["lines"].values()):
                assert a[p["lines"]["A"][0] - 1][1:] == b[p["lines"]["B"][0] - 1][1:]


def test_cli(tmp_path):
    a, b, model, view, out, decisions, warnings = [
        tmp_path / name for name in ("a.txt", "b.txt", "diff.json", "view.txt", "out.txt", "picks.json", "warnings.json")
    ]
    a.write_bytes(b"Title\r\n\r\nvalue 21.5\r\n")
    b.write_bytes(b"Title\n\nvalue 23.8\n")
    assert main(["compare", str(a), str(b), "--json", str(model), "-o", str(view)]) == 0
    m = json.loads(model.read_text())
    assert compact(m) == view.read_text()
    assert main(["reconstruct", str(model), "A", "-o", str(out)]) == 0
    assert out.read_bytes() == a.read_bytes()
    decisions.write_text(json.dumps(complete(m, "B")))
    assert main(["merge", str(model), str(decisions), "-o", str(out), "--warnings", str(warnings)]) == 0
    assert out.read_bytes() == b.read_bytes()
    assert json.loads(warnings.read_text()) == []


def test_identical_repeated_lines_no_changes():
    text = "Repeated line.\n" * 10
    model = assert_roundtrip(text, text)
    assert changes(model) == {}
    assert model["order"]["A"] == model["order"]["B"]


def test_positional_ties_with_duplicate_candidates():
    candidates = [
        Candidate((i,), (j,), 1.0, 10.0, 10)
        for i in range(3) for j in range(3)
    ]
    got = optimize_candidates(candidates, 3, 3)
    assert {(c.a, c.b) for c in got} == {((i,), (i,)) for i in range(3)}


def test_low_similarity_review_without_rejection():
    model = compare("abcdefghij\n", "abcdefgXYZ\n", Settings(min_similarity=.65, review_similarity=.85))
    assert len(model["passages"]) == 1
    assert model["passages"][0]["review"]
    model = compare("abcdefghij\n", "abcdefgXYZ\n", Settings(min_similarity=.75))
    assert len(model["passages"]) == 2


def test_one_sided_placement_ambiguity():
    a = "Stable opening.\nA unique one-sided note.\nStable conclusion.\n"
    b = "Stable opening.\nEntirely different other line.\nStable conclusion.\n"
    model = compare(a, b)
    picks = []
    for i, c in changes(model).items():
        picks.append([i, "A" if c["A"] else "B"])
    output, warnings = merge(model, picks)
    assert "A unique one-sided note." in output and "Entirely different other line." in output
    assert any("Placement ambiguous" in w for w in warnings)


def test_known_correspondences_and_joint_moves():
    title = "Archive inventory.\n"
    moved = ["Cedar voucher.\n", "Copper tally.\n", "Parcel stamp.\n"]
    stable = [
        "The inventory records entries from the eastern gallery, including receipts for two framed landscapes.\n",
        "Renovation plans describe the skylight supports and the route to the temporary entrance.\n",
    ]
    a = title + "".join(moved + stable) + "Crimson ledger only.\n"
    b = title + "".join(stable + moved) + "Amber seal only.\n"
    model = assert_roundtrip(a, b)
    actual = {
        passage["lines"]["A"][0]: passage["lines"]["B"][0]
        for passage in model["passages"] if all(passage["lines"].values())
    }
    assert actual == {1: 1, 2: 4, 3: 5, 4: 6, 5: 2, 6: 3}
    assert sorted(
        side for passage in model["passages"]
        for side in ("A", "B") if passage["lines"][side] is None
    ) == ["A", "B"]
    assert len(model["moves"]) == 3


def test_jin_pair_roundtrips():
    a, b = (read_text(EXAMPLES / f"Jin2023-{side}.txt") for side in ("gemma", "ornith"))
    assert_roundtrip(a, b)


def test_in_order_correspondences_with_distinct_omissions():
    start = "# Gallery register.\n"
    middle = "| Shelf | Ledger number |\n| Birch | 128 |\n"
    end = "Inventory completed before noon.\n"
    a = start + "Scarlet shipping tag.\n" + middle + end
    b = start + middle + "An extra bronze label.\n" + end
    model = assert_roundtrip(a, b)
    assert {
        p["lines"]["A"][0]: p["lines"]["B"][0]
        for p in model["passages"] if all(p["lines"].values())
    } == {1: 1, 3: 2, 4: 3, 5: 5}
    assert sorted(
        side for p in model["passages"] for side in ("A", "B")
        if p["lines"][side] is None
    ) == ["A", "B"]
