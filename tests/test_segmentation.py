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
