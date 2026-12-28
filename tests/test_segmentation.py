import pytest
from modules.comparison import compare
from modules.model import reconstruct
from modules.compact_format import compact, parse_compact, validate_model


def test_paragraph_physical_lines():
    a = "\r\nThe same\r\nwords\r\n \t\r\nNext"
    b = "The same words\n\nNext"
    m = compare(a, b, segmentation="paragraph")
    validate_model(m)
    p = m["passages"][0]
    assert p["line_counts"] == {"A": 2, "B": 1}
    assert p["lines"]["A"] == [2, 4]
    restored = parse_compact(compact(m))
    assert [reconstruct(restored, s) for s in "AB"] == [a, b]
    with pytest.raises(ValueError, match="segmentation"):
        compare(a, b, segmentation="bad")


def test_pair_coverage():
    from benchmark import coverage
    texts = ["long stable paragraph\nshort\n", "short\nlong stable paragraph\n", "short\n"]
    stats = dict(coverage(compare(*texts)))
    assert stats["AB"]["moved"] == 6
    for pair, row in stats.items():
        shared = sum(row[k] for k in ("backbone", "moved", "other"))
        for side, key in zip(pair, ("unmatched_left", "unmatched_right")):
            assert shared + row[key] == len(texts["ABC".index(side)])


@pytest.mark.parametrize("mode", ["line", "paragraph"])
def test_interrupted_jin(mode):
    from pathlib import Path
    from modules.html_viewer import render_html
    from modules.model import read_text
    from .helpers import roundtrip
    root = Path(__file__).resolve().parents[1] / "examples"
    inputs = [read_text(p) for p in sorted(root.glob("jin2023/Jin2023-*.txt"))]
    m = roundtrip(*inputs, segmentation=mode, adaptive=True)
    assert m["schema"] == 4
    halves = [p for p in m["passages"] if (p["lines"]["A"] or [0])[0] == 14]
    assert [p["lines"]["B"][0] for p in halves] == [20, 28]
    assert all(all(p["lines"].values()) for p in halves)
    assert m["spans"]["B"] == {}
    assert len(m["spans"]["A"]) == 2
    x, y = [m["spans"]["A"][p["pid"]] for p in halves]
    assert x[1] == y[0] and inputs[0][y[0]:].startswith("to metal centers")
    assert f"chars [{x[0]}, {x[1]})" in render_html(m, javascript=False)
    x[1] += 1
    with pytest.raises(ValueError, match="character spans"):
        validate_model(m)


def test_fragment_coordinates_count_unicode_and_crlf():
    from .helpers import roundtrip
    left = "Échantillon α collected at the upper reservoir 🌊"
    right = "showed unusual concentrations near the southern intake."
    a = "\r\n" + left + " " + right
    b = left + "\r\nNote from the laboratory.\r\n" + right
    m = roundtrip(a, b, adaptive=True)
    assert list(m["spans"]["A"].values()) == [[2, len(left)+3], [len(left)+3, len(a)]]


def test_profile_reports_blocks_and_case_totals():
    from benchmark import profile
    result = profile(["\n", "a\nb\n"], "paragraph", adaptive=True)
    assert result["segments"] == [0, 1]
    assert result["longest"] == [0, 4]
    assert result["coverage"]["AB"]["unmatched_right"] == 4
    assert result["timings"]["candidates"] == 0
    assert result["peak_kib"] is None or result["peak_kib"] > 0
    assert result["coverage"]["AB"]["right_matched_pct"] == 0
    assert result["coverage"]["AB"]["left_matched_pct"] == 0


def test_rewrapped_bookkeeping_paragraph():
    from pathlib import Path
    from modules.model import read_text
    from .helpers import roundtrip
    root = Path(__file__).resolve().parents[1] / "examples"
    texts = [read_text(p) for p in sorted(root.glob("frankenstein/frankenstein-*-ch*.txt"))]
    m = roundtrip(*texts, segmentation="paragraph")
    p = next(p for p in m["passages"] if p["lines"]["A"] == [105, 122])
    assert p["lines"]["B"] == [112, 129]
    assert p["line_counts"] == {"A": 17, "B": 17}
    assert p["similarity"] > .94



def test_percentages_use_each_readings_own_length():
    from benchmark import coverage
    stats = dict(coverage(compare("abcdefghij", "abcdefghij!", "")))
    assert stats["AB"]["left_matched_pct"] == 100
    assert stats["AB"]["right_matched_pct"] == 90.91
    assert stats["AC"]["right_matched_pct"] is None


def test_no_fragment_keeps_whole_line_schema():
    from .helpers import roundtrip
    m = roundtrip("first\nsecond\n", "first\nthird\n", adaptive=True)
    assert m["schema"] == 3 and "spans" not in m


def test_review_stays_with_fragment_and_accepts_prior_layout():
    left = "A long sentence interrupted by a displaced caption"
    right = "continues on the second half of a printed manuscript."
    for adaptive in (False, True):
        m = compare(left+" "+right, left+"\nCaption\n"+right, adaptive=adaptive)
        p = m["passages"][0]
        p["review"] = ["check"]
        encoded = compact(m)
        note = 'REVIEW '+p["pid"]+' ["check"]'
        assert parse_compact(encoded) == m
        if adaptive:
            assert note+"\n"+p["pid"]+" " in encoded
            bare = encoded.replace(note+"\n", "")
            head, tail = bare.split("\n\n", 1)
            for separator in ("\n"+note+"\n\n", "\n\n"+note+"\n"):
                assert parse_compact(head+separator+tail) == m
            for bad in (encoded.replace(note, note+"\n"+note),
                        encoded.replace(note, 'REVIEW P999 []'), bare+'\nREVIEW P999 []\n'):
                with pytest.raises(ValueError, match="REVIEW"):
                    parse_compact(bad)
        else:
            assert "\n\n"+note in encoded


@pytest.mark.parametrize("mode", ["line","paragraph"])
def test_two_interruptions_edited_ends(mode):
    from .helpers import roundtrip
    parts = ["The first long reading describes a stream near the dam.",
             "At station two the observer found a very different result.",
             "The final observation recorded the temperature as 23 °C."]
    a = " ".join(parts)
    b = "\r\n\r\n".join(["A"+parts[0][3:], "Page 1", parts[1], "Fig. 2", parts[2].replace("23","24")])
    m = roundtrip(a,b,segmentation=mode,adaptive=True)
    assert len(m["spans"]["A"]) == 3
    assert [p["lines"]["B"][0] for p in m["passages"] if p["lines"]["A"]] == [1,5,9]
    m["spans"]["A"].popitem()
    with pytest.raises(ValueError,match="character spans"):
        validate_model(m)
