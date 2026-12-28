import pytest
from modules.comparison import compare
from modules.decisions import merge,decision_options
from modules.model import changes,fingerprint
from .helpers import roundtrip,decisions_for


def test_conditional_presence_and_unused_warning():
    a="The spectrum is weak and the sample is stable.\n"
    b="The spectrum is broad and the sample is stable.\n"
    m=roundtrip(a,b,"")
    gate=m["presence"][0]["id"]
    inner=next(i for i,v in changes(m).items() if v["C"] is None)
    assert merge(m,[[gate,"C","absent"]])==("",[])
    result,warnings=merge(m,[[gate,"C","absent"],[inner,"A",changes(m)[inner]["A"]]])
    assert result=="" and any("Unused decisions for omitted passage" in w for w in warnings)
    with pytest.raises(ValueError,match="Missing"):
        merge(m,[[gate,"A","present"]])
    with pytest.raises(ValueError,match="does not match"):
        merge(m,[[gate,"C","absent"],[inner,"C",""]])


def test_custom_and_context():
    m=compare("The value is 21.5 degrees.\n","The value is 23.8 degrees.\n","The value is 22.7 degrees.\n")
    cid=next(iter(changes(m)))
    with pytest.raises(ValueError,match="--allow-custom"):
        merge(m,[[cid,"X","22.1"]])
    result,warnings=merge(m,[[cid,"X","22.1","22.1 degrees"]],allow_custom=True,context_required=True)
    assert result=="The value is 22.1 degrees.\n" and any("Custom change" in w for w in warnings)
    with pytest.raises(ValueError,match="context"):
        merge(m,[[cid,"B","23.8"]],context_required=True)
    with pytest.raises(ValueError,match="does not match"):
        merge(m,[[cid,"A","23.8"]])
    with pytest.raises(ValueError,match="fingerprint"):
        merge(m,{"fingerprint":"bad","decisions":[]})
    assert merge(m,{"fingerprint":fingerprint(m),"decisions":decisions_for(m,"C")})[0]=="The value is 22.7 degrees.\n"


def test_repeated_group_override():
    a="Alpha word [1] and word [2] and word [3].\n"
    b="Alpha word[1] and word[2] and word[3].\n"
    m=roundtrip(a,b,b,group_repeated=True)
    gid,members=next(iter(m["groups"].items()))
    opts=decision_options(m)
    records=[[gid,"B",opts[gid]["B"]],[members[1],"A",opts[members[1]]["A"]]]
    assert merge(m,records)[0]=="Alpha word[1] and word [2] and word[3].\n"
    assert merge(m,records[::-1])[0]==merge(m,records)[0]
    with pytest.raises(ValueError,match="Duplicate"):
        merge(m,records+records)


def test_unused_move():
    long="Long anchor paragraph of distinct content. "*8+"\n"
    a="Short note.\n"+long
    b=long+"Short note.\n"
    m=roundtrip(a,b,long)
    move=m["moves"][0]
    gate=next(g for g in m["presence"] if g["passage"] in move["passages"])
    out,w=merge(m,[[gate["id"],"C","absent"],[move["id"],"A",move["A"]]])
    assert out==long and any("Unused move" in x for x in w)


def test_strict_context_optional_omitted_decision():
    m=compare("The spectrum is weak and sample is stable.\n",
              "The spectrum is broad and sample is stable.\n","")
    gate=m["presence"][0]["id"]
    inner=next(i for i,v in changes(m).items() if v["C"] is None)
    records=[[gate,"C","absent","absent"],[inner,"A",changes(m)[inner]["A"]]]
    out,warnings=merge(m,records,context_required=True)
    assert out=="" and any("Unused" in w for w in warnings)
    with pytest.raises(ValueError,match="context"):
        merge(m,[records[0],records[1]+["bogus"]],context_required=True)
    with pytest.raises(ValueError,match="Missing"):
        merge(m,[[gate,"A","present"]],default="C")


def test_markup_dependency_warning_uses_readings_not_labels():
    a="**_Research Article_**\n"
    b="**Research Article**\n"
    m=compare(a,b,b)
    i,j=m["dependencies"][0]["ids"]
    assert merge(m,[[i,"B",""],[j,"C",""]])==(b,[])
    out,w=merge(m,[[i,"A","_"],[j,"B",""]])
    assert out=="**_Research Article**\n" and any("Paired markup" in x for x in w)


def test_strict_whole_passage_deletion():
    m = compare("unique note\n", "")
    assert merge(m, [["1", "B", "", "unique note\n"]], context_required=True) == ("", [])
    for quote in ("unique", "", "invented"):
        with pytest.raises(ValueError, match="context"):
            merge(m, [["1", "B", "", quote]], context_required=True)


@pytest.mark.parametrize("mode", ["line", "paragraph", "adaptive-line", "adaptive-paragraph"])
def test_mock_review(mode):
    import json
    from pathlib import Path
    from modules.compact_format import compact, parse_compact
    from modules.model import read_text
    root = Path(__file__).resolve().parents[1] / "examples"
    paths = sorted(root.glob("jin2023/Jin2023-*.txt"))
    m = compare(*map(read_text, paths), segmentation=mode.removeprefix("adaptive-"),
                adaptive=mode.startswith("adaptive-"))
    m["source_names"] = dict(zip("ABCD", (p.name for p in paths)))
    review = root / "jin-review"
    records = json.loads(read_text(review / f"{mode}.json"))
    result, warnings = merge(parse_compact(compact(m)), records,
                             allow_custom=True, context_required=True)
    assert result == read_text(review / "merged.md")
    assert warnings == json.loads(read_text(review / f"{mode}-warnings.json"))
