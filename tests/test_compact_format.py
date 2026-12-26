import pytest
from modules.compact_format import encode_parts,decode_parts,compact,parse_compact,validate_model
from modules.comparison import compare


def test_codec_delimiters_and_null():
    parts=['{a}\\\n\t\r\x00|',{"id":"1.2","A":'"}|\n\\',"B":"","C":None},'quote" | }']
    assert decode_parts(encode_parts(parts,"ABC"),"ABC")==parts
    for bad in ['{x:"a"|"b"|null}','{1:4|"b"|null}','bad\\q','unescaped}','{1:"a"|"b"}']:
        with pytest.raises(ValueError):
            decode_parts(bad,"ABC")


def test_tampering():
    m=compare("word A\n","word B\n","word C\n")
    s=compact(m)
    with pytest.raises(ValueError,match="digest"):
        parse_compact(s.replace("word ","fake "))
    with pytest.raises(ValueError,match="Duplicate"):
        parse_compact(s+"PREFIX\t\n")
    with pytest.raises(ValueError):
        parse_compact(s.replace("ORDER A:","ORDER Z:"))
    with pytest.raises(ValueError,match="Unsupported"):
        validate_model({"schema":2})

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

