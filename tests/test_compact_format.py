import json

import pytest
from modules.compact_format import (FORMAT_NAME, encode_parts, decode_parts, compact,
                                    load_model, parse_compact, validate_model)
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


@pytest.mark.parametrize(("field", "value", "message"), [
    ("lines", [1], "Invalid source range"),
    ("lines", [True, 1], "Invalid source range"),
    ("lines", [2, 1], "Invalid source range"),
    ("lines", [1, 2], "does not match reconstructed lines"),
    ("line_counts", 2, "Invalid meaningful-line count"),
    ("line_counts", True, "Invalid meaningful-line count"),
])
def test_source_geometry_checks_json_metadata(tmp_path, field, value, message):
    """Reject malformed or inaccurate geometry in an otherwise valid JSON model."""
    model = compare("Same text.\n", "Same text.\n")
    model["passages"][0][field]["A"] = value
    path = tmp_path / "comparison.json"
    path.write_text(json.dumps(model))
    with pytest.raises(ValueError, match=message):
        load_model(path)


def test_source_geometry_checks_compact_metadata():
    """Check that a compact range includes blank lines in its physical span."""
    model = compare("\r\nSame text.\r\n\r\n", "Same text.\n")
    encoded = compact(model)
    assert parse_compact(encoded) == model
    assert "A:2-3" in encoded
    with pytest.raises(ValueError, match="does not match reconstructed lines"):
        parse_compact(encoded.replace("A:2-3", "A:2"))


def test_multiline_passage_retains_physical_line_counts(tmp_path):
    """Accept a paragraph stored as one passage with multiple nonblank lines."""
    text = "\t\r\nFirst line.\r\nSecond line.\n \n"
    model = compare(text, text)
    first, second = model["passages"]
    # Represent the two source lines as one contiguous paragraph passage.
    first["parts"] = ["".join(first["parts"] + second["parts"])]
    model["passages"] = [first]
    model["backbone"] = [first["pid"]]
    for side in model["sources"]:
        first["lines"][side] = [2, 4]
        first["line_counts"][side] = 2
        model["order"][side] = [first["pid"]]

    path = tmp_path / "paragraph.json"
    path.write_text(json.dumps(model))
    assert load_model(path) == parse_compact(compact(model)) == model


def test_rejected_link_requires_a_reason(tmp_path):
    """Reject a missing diagnostic before the model can reach the viewer."""
    model = compare("Workshop details.\nBring a laptop.\n",
                    "Workshop details.\nBring a laptop.\n")
    model["rejected_links"] = [{
        "passages": [p["pid"] for p in model["passages"]],
        "sources": ["A", "B"],
        "ranges": [[1, 1], [2, 2]],
        "similarity": 0.8,
        "weight": 1.0,
    }]
    path = tmp_path / "comparison.json"
    path.write_text(json.dumps(model))
    with pytest.raises(ValueError, match="Invalid rejected-link reason"):
        load_model(path)
    with pytest.raises(ValueError, match="Invalid rejected-link reason"):
        parse_compact(compact(model))


@pytest.mark.parametrize(("text", "message"), [
    ('{"schema":', "Invalid comparison JSON at line 1"),
    ('pycomerge 3\nMETA {\n\n\n\n\n', "Invalid JSON in compact record"),
    ('{"schema": 3, "sources": {}}', "Missing comparison field or reference"),
])
def test_invalid_comparison_file_diagnostic(tmp_path, text, message):
    """Report where decoding or model validation failed."""
    path = tmp_path / "comparison"
    path.write_text(text)
    with pytest.raises(ValueError, match=message):
        load_model(path)


@pytest.mark.parametrize(("version", "message"), [
    (1, r"schema 1: open it with pycomerge 0\.1\.0"),
    (2, r"schema 2: open it with pycomerge 0\.2\.0"),
    (10, r"schema 10: .*Upgrade pycomerge"),
])
@pytest.mark.parametrize("storage", ["compact", "json"])
def test_unsupported_schema_explains_which_release_to_use(tmp_path, version, message, storage):
    """Use the full schema number and give equivalent guidance for both formats."""
    path = tmp_path / "comparison"
    path.write_text(f"{FORMAT_NAME} {version}\n" if storage == "compact"
                    else json.dumps({"schema": version}))
    with pytest.raises(ValueError, match=message):
        load_model(path)


def test_compact_header_and_metadata_must_agree():
    """Distinguish a corrupt version marker from a valid older comparison."""
    encoded = compact(compare("A\n", "A\n"))
    with pytest.raises(ValueError, match="schema does not match the header"):
        parse_compact(encoded.replace('"schema":3', '"schema":2', 1))
