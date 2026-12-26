import json
from pycomerge import main
from modules.compact_format import load_model
from .helpers import decisions_for


def test_cli(tmp_path):
    a,b,c=[tmp_path/s for s in "ABC"]
    for p,t in zip((a,b,c),("Value 21.5\r\n","Value 23.8\n","Value 22.7\n")):
        p.write_bytes(t.encode())
    view=tmp_path/"comp.txt"
    h=tmp_path/"comp.html"
    out=tmp_path/"out"
    dec=tmp_path/"dec.json"
    j=tmp_path/"comp.json"
    assert main(["compare",*map(str,(a,b,c)),"-o",str(view),"--html",str(h),"--html-columns","ABCA"])==0
    model=load_model(view)
    dec.write_text(json.dumps(decisions_for(model,"C")))
    assert main(["merge",str(view),str(dec),"-o",str(out)])==0 and out.read_bytes()==c.read_bytes()
    assert main(["reconstruct",str(view),"A","-o",str(out)])==0 and out.read_bytes()==a.read_bytes()
    assert main(["convert",str(view),"-o",str(j),"--format","json"])==0 and load_model(j)==model
    assert main(["render",str(view),"-o",str(h),"--html-columns","CA","--no-js"])==0
    assert "<script>" not in h.read_text()

def test_compare_json_only(tmp_path):
    a, b, output = [tmp_path / name for name in ("a.txt", "b.txt", "comparison.json")]
    a.write_text("First reading.\n")
    b.write_text("Second reading.\n")
    assert main(["compare", str(a), str(b), "--json", str(output)]) == 0
    assert json.loads(output.read_text())["schema"] == 3
