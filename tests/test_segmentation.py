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
        for side, key in zip(pair, ("left_only", "right_only")):
            assert shared + row[key] == len(texts["ABC".index(side)])
