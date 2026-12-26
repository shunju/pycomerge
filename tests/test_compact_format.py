from __future__ import annotations

import pytest

from modules.comparison import compare
from modules.compact_format import compact, parse_compact, decode_parts, encode_parts
from .helpers import check_roundtrip


@pytest.mark.parametrize("a,b", [
    ("", ""), ("", "word\n"), ("\t\n\r\n", "   "),
    ("\n\t\nA\r\n\r\nB", "A\nB\n"),
    ("\ufeffTitle\r\nCu²+\r\n", "Title\nCu₂+"),
    ("The same\n", "The same\n"),
    ("Curly {braces} | pipes \\ backslash\n", 'Curly {"braces"} | pipes \\ backslash\n'),
    ("a\rb\r", "b\ra"),
    ("prefix\x00\x1f\u2028\nP001 A:1 B:2\t", "prefix\x01\x1f\u2028\nORDER B:\t"),
])
def test_lossless(a, b):
    check_roundtrip(a, b, group_repeated=True)


def test_codec_parse_escaped_delimiters():
    parts = ['{a}\\\n\t\r\x00|', {"id":"1.2", "A":'"}|\n\\', "B":""}, 'quote" | }']
    assert decode_parts(encode_parts(parts)) == parts
    for bad in ["{x:\"a\"|\"b\"}", "{1:4|\"b\"}", "bad\\q", "unescaped}"]:
        with pytest.raises(ValueError):
            decode_parts(bad)


def test_bad_compact_data():
    m=compare("word A\n","word B\n")
    text=compact(m)
    with pytest.raises(ValueError,match="digest"):
        parse_compact(text.replace("word ","fake "))
    with pytest.raises(ValueError,match="Duplicate"):
        parse_compact(text+"PREFIX\t\n")
    with pytest.raises(ValueError):
        parse_compact(text.replace("ORDER A:","ORDER Z:"))


def test_unsupported_schema_rejected():
    # Only the current comparison schema is supported.
    from modules.compact_format import validate_model
    with pytest.raises(ValueError, match="Unsupported"):
        validate_model({"schema": 1})

def test_two_line_passage_layout_and_tab_compatibility():
    text = "P002 A:2 looks like a header\r\n"
    model = compare(text, text)
    encoded = compact(model)
    lines = encoded.split("\n")
    index = next(i for i, line in enumerate(lines) if line.startswith("P001 A:"))
    header, body, spacer = lines[index:index + 3]
    assert "\t" not in header and body.startswith("P002 A:2")
    assert body.endswith(r"\r\n") and spacer == ""
    assert parse_compact(encoded) == model

    legacy = lines[:index] + [header + "\t" + body] + lines[index + 3:]
    assert parse_compact("\n".join(legacy)) == model
    with pytest.raises(ValueError, match="Expected passage body"):
        parse_compact("\n".join(lines[:index + 2]))

