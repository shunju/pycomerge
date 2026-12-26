from __future__ import annotations

import json

from pycomerge import main
from modules.compact_format import compact, load_model
from .helpers import complete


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


def test_cli_compact_only_and_render(tmp_path):
    a,b,view,out,dec,html,model_json=[tmp_path/n for n in ("A","B","comp.txt","out","dec.json","view.html","comp.json")]
    a.write_bytes(b"Title\r\nValue 21.5\r\n")
    b.write_bytes(b"Title\nValue 23.8\n")
    assert main(["compare",str(a),str(b),"-o",str(view)])==0
    m=load_model(view)
    assert main(["reconstruct",str(view),"B","-o",str(out)])==0 and out.read_bytes()==b.read_bytes()
    dec.write_text(json.dumps(complete(m,"A")))
    assert main(["merge",str(view),str(dec),"-o",str(out)])==0 and out.read_bytes()==a.read_bytes()
    assert main(["render",str(view),"-o",str(html),"--no-js"])==0
    assert "<svg" not in html.read_text() and "<script>" not in html.read_text()
    assert main(["convert",str(view),"-o",str(model_json),"--format","json"])==0
    assert load_model(model_json)==m
