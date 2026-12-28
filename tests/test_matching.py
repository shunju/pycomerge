from __future__ import annotations

import pytest

from modules.matching import (
    Settings, Candidate, segment_text, generate_candidates, optimize_candidates, ambiguity_notes,
)


def test_blank_lines_excluded():
    prefix, segments = segment_text("\n \t\r\nThis\n \nThat\r\n")
    assert prefix == "\n \t\r\n"
    assert len(segments) == 2
    assert (segments[0].first, segments[0].last) == (3, 4)
    assert segments[0].raw == "This\n \n"
    assert segments[1].raw == "That\r\n"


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


def test_positional_ties_with_duplicate_candidates():
    candidates = [
        Candidate((i,), (j,), 1.0, 10.0, 10)
        for i in range(3) for j in range(3)
    ]
    got = optimize_candidates(candidates, 3, 3)
    assert {(c.a, c.b) for c in got} == {((i,), (i,)) for i in range(3)}


@pytest.mark.parametrize("setting", ["min_weight", "group_penalty"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_rejects_nonfinite_matching_settings(setting, value):
    """Reject non-finite objectives and penalties at settings construction."""
    with pytest.raises(ValueError, match=setting + " must be a finite number"):
        Settings(**{setting: value})


def test_closings_follow_unique_neighbours_despite_crossed_commas():
    from modules.comparison import compare
    closing = "Your affectionate brother"
    north = ["The northern entrance is beside the old clock.", closing,
             "A red lantern hangs above the eastern windows."]
    south = ["The southern exit leads into the covered market.", closing + ",",
             "A little bridge passes over the deep canal."]
    a = "\n".join(north + south)
    for remaining, expected in [(north + south, [(2, 2), (5, 5)]), (south, [(5, 2)])]:
        b = "\n".join(closing if t.endswith(",") else t + "," if t == closing else t
                      for t in remaining)
        m = compare(a, b, settings=Settings(max_group=1))
        assert [(p["lines"]["A"][0], p["lines"]["B"][0]) for p in m["passages"]
                if p["lines"]["A"] and p["lines"]["B"]
                and p["lines"]["A"][0] in (2, 5)] == expected


def test_scoring_pools_keep_duplicate_candidates_and_shapes():
    rows = segment_text("aa\naa\naa\naa\n")[1]
    result = generate_candidates(rows, rows, Settings(min_similarity=.1, group_penalty=0))
    assert [(c.a[0], c.b[0]) for c in result if len(c.a) == len(c.b) == 1] == [
        (i,j) for i in range(4) for j in range(4)]
    assert {(len(c.a), len(c.b)) for c in result} == {
        (1,1), (1,2), (1,3), (2,1), (3,1), (2,2)}
