from __future__ import annotations

import json
import pytest

from html.parser import HTMLParser

from pycomerge import main
from modules.compact_format import compact
from modules.comparison import compare
from modules.model import changes
from modules.html_viewer import render_html, display_lines


class InspectHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids=set()
        self.links=[]
        self.tags=[]
        self.marks=[]
    def handle_starttag(self,tag,attrs):
        self.tags.append(tag)
        attrs=dict(attrs)
        if "id" in attrs:
            assert attrs["id"] not in self.ids
            self.ids.add(attrs["id"])
        if tag=="a" and attrs.get("href","").startswith("#"):
            self.links.append(attrs["href"][1:])
        if tag=="mark":
            self.marks.append(attrs["data-change"])


def test_html_and_escaping():
    m=compare("Unique <script>alert(1)</script> & x.\n",
              "Unique <script>alert(1)</script> & y.\n")
    html=render_html(m,javascript=False)
    parser=InspectHTML()
    parser.feed(html)
    assert "script" not in parser.tags and "svg" not in parser.tags
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html
    assert set(parser.links)<=parser.ids
    assert set(parser.marks)==set(changes(m))
    assert "connector" in html
    assert "Fit width" in render_html(m,javascript=True)
    assert "fit" not in parser.ids
    assert display_lines([{"id":"7","A":" ","B":""}],"B")==[[("∅","7")]]

@pytest.mark.parametrize("storage", ("json", "compact"))
@pytest.mark.parametrize("options", ([], ["--no-js"]))
def test_render_rejects_invalid_presentation_source(tmp_path, capsys, storage, options):
    comparison = tmp_path / "comparison"
    viewer = tmp_path / "comparison.html"
    model = compare("One reading.\n", "A different reading.\n")
    model["presentation_side"] = "unknown<&>"
    if storage == "json":
        comparison.write_text(json.dumps(model), encoding="utf-8")
    else:
        comparison.write_bytes(compact(model).encode("utf-8"))
    with pytest.raises(SystemExit) as exc:
        main(["render", str(comparison), "-o", str(viewer), *options])
    assert exc.value.code == 2
    assert "Invalid presentation source" in capsys.readouterr().err
    assert not viewer.exists()


@pytest.mark.parametrize("javascript", (True, False))
def test_direct_viewer_validates_presentation_source(javascript):
    model = compare("One reading.\n", "A different reading.\n")
    model["presentation_side"] = "C"
    with pytest.raises(ValueError, match="Invalid presentation source"):
        render_html(model, javascript=javascript)

