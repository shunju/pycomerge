import json
from html.parser import HTMLParser
from pycomerge import main
from modules.compact_format import compact
from modules.comparison import compare
from modules.html_viewer import render_html,aligned_layout,column_sequence
import pytest


class Inspect(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids=set()
        self.links=[]
        self.tags=[]
        self.connectors=[]
        self.panes=[]
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        self.tags.append(tag)
        if "id" in attrs:
            assert attrs["id"] not in self.ids
            self.ids.add(attrs["id"])
        if attrs.get("href","").startswith("#"):
            self.links.append(attrs["href"][1:])
        if "data-left" in attrs:
            self.connectors.append((attrs["data-left"],attrs["data-right"]))
        if attrs.get("class")=="pane":
            self.panes.append(attrs["aria-label"])


def test_abca_and_escape():
    m=compare("Unique <script>x</script> & A.\n","Unique <script>x</script> & B.\n","Unique <script>x</script> & C.\n")
    h=render_html(m,javascript=False)
    p=Inspect()
    p.feed(h)
    assert p.panes==["Version A","Version B","Version C","Version A"]
    assert set(p.links)<=p.ids and len(p.connectors)==3
    assert all(a in p.ids and b in p.ids for a,b in p.connectors)
    assert "script" not in p.tags and "svg" not in p.tags and "&lt;script&gt;" in h
    assert "Fit width" in render_html(m)
    with pytest.raises(ValueError):
        column_sequence(m,"AD")


def test_layout_anchor_alignment_and_positive_spacers():
    order={"A":["P1","P2","P3"],"B":["P1","P3"],"C":["P2","P3","P1"]}
    heights={(s,p):3+i for s,o in order.items() for i,p in enumerate(o)}
    starts,spaces=aligned_layout(order,heights,["P2","P3"])
    assert starts["A","P2"]==starts["C","P2"]
    assert len({starts[s,"P3"] for s in order})==1
    assert all(v>=0 for v in spaces.values()) and max(spaces.values())>0
    for s,o in order.items():
        assert all(starts[s,a]+heights[s,a]<=starts[s,b] for a,b in zip(o,o[1:]))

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


@pytest.mark.parametrize("options", ([], ["--no-js"]))
def test_viewer_escapes_text_metadata_from_json(tmp_path, options):
    from html import escape

    comparison = tmp_path / "comparison.json"
    viewer = tmp_path / "comparison.html"
    name = 'Reading <A> & "notes"'
    review = 'Review <A> & "notes"'
    model = compare("One reading.\n", "A different reading.\n")
    model["source_names"] = {"A": name}
    model["passages"][0]["review"].append(review)
    comparison.write_text(json.dumps(model), encoding="utf-8")
    assert main(["render", str(comparison), "-o", str(viewer), *options]) == 0
    html = viewer.read_text(encoding="utf-8")
    assert escape(name, quote=True) in html
    assert escape(review, quote=True) in html
    assert ("<script>" in html) == (not options)

