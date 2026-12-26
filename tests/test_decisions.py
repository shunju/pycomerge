from __future__ import annotations

import pytest

from modules.comparison import compare
from modules.model import changes, reconstruct, fingerprint
from modules.decisions import merge, parse_decisions, decision_options
from .helpers import complete, check_roundtrip


def test_repeated_group_defaults_and_overrides():
    a = "The item ( x ) and ( y ) and ( z ).\n"
    b = "The item (x ) and (y ) and (z ).\n"
    # Different right contexts; must not artificially group these.
    m = compare(a,b,group_repeated=True)
    assert not m["groups"]
    a = "Alpha word[ 1] and word[ 2] and word[ 3].\n"
    b = "Alpha word[1] and word[2] and word[3].\n"
    # Following char differs. Construct repeated identical neighbour contexts.
    a = "Alpha word [1] and word [2] and word [3].\n"
    b = "Alpha word[1] and word[2] and word[3].\n"
    m = check_roundtrip(a,b,group_repeated=True)
    group,members = next(iter(m["groups"].items()))
    assert len(members) == 3
    opts=decision_options(m)
    records = [[group,"B",opts[group]["B"]],[members[1],"A",opts[members[1]]["A"]]]
    output,warnings = merge(m,records)
    assert output == "Alpha word[1] and word [2] and word[3].\n"
    assert not warnings
    assert merge(m,list(reversed(records)))[0] == output
    assert not compare(a,b)["groups"]
    with pytest.raises(ValueError,match="Duplicate"):
        merge(m,records+[records[0]])
    with pytest.raises(ValueError,match="Missing"):
        merge(m,[[members[1],"A",opts[members[1]]["A"]]])
    # Group-level context is valid at at least one member.
    records = [[group,"B","","word[1]"],[members[1],"A"," ","word [2]"]]
    assert merge(m,records,context_required=True)[0] == output


def test_custom_exact_scope_and_provenance():
    a,b = "The structure has *Cₛ* symmetry.\n","The structure has Cs symmetry.\n"
    m = check_roundtrip(a,b)
    options = changes(m)
    first = next(i for i,p in options.items() if p["A"]=="*")
    second = next(i for i,p in options.items() if p["A"]=="ₛ*")
    records = [[first,"B",""],[second,"X","ₛ","Cₛ symmetry"]]
    with pytest.raises(ValueError,match="--allow-custom"):
        merge(m,records)
    out,warnings = merge(m,records,allow_custom=True)
    assert out == "The structure has Cₛ symmetry.\n"
    assert any("Custom change" in w and "ₛ" in w for w in warnings)
    # Strict source reconstruction is independent of custom edits.
    assert reconstruct(m,"A") == a and reconstruct(m,"B") == b


def test_wrong_text_and_context():
    m = compare("The value is 21.5 degrees.\n","The value is 23.8 degrees.\n")
    cid = next(iter(changes(m)))
    for bad in ([[cid,"A"]], [[cid,"A","23.8"]], [[cid,"B",None]]):
        with pytest.raises(ValueError):
            merge(m,bad)
    assert merge(m,[[cid,"B","23.8"]]) == ("The value is 23.8 degrees.\n",[])
    assert merge(m,[[cid,"B","23.8","23.8 degrees"]],context_required=True)[1] == []
    assert merge(m,[[cid,"B","23.8","wrong phrase"]])[1]
    for context in (None,"wrong phrase","23.8",""):
        record=[cid,"B","23.8"] + ([] if context is None else [context])
        with pytest.raises(ValueError,match="context"):
            merge(m,[record],context_required=True)
    with pytest.raises(ValueError,match="Missing"):
        merge(m,[],default="B",context_required=True)


def test_empty_context_junction():
    m=compare("abc de[f]\n","abc de [f]\n")
    cid=next(iter(changes(m)))
    assert merge(m,[[cid,"A","","de[f]"]],context_required=True)[1] == []
    with pytest.raises(ValueError,match="context"):
        merge(m,[[cid,"A","","abc de"]],context_required=True)


def test_markup_warning():
    m=compare("**_Research Article_**\n","**Research Article**\n")
    a,b=m["dependencies"][0]["ids"]
    out,warnings=merge(m,[[a,"A","_"],[b,"B",""]])
    assert out=="**_Research Article**\n"
    assert any("Paired markup" in w for w in warnings)


def test_fingerprint_envelope():
    m=compare("word A\n","word B\n")
    records=complete(m,"A")
    assert merge(m,{"fingerprint":fingerprint(m),"decisions":records})[0]=="word A\n"
    with pytest.raises(ValueError,match="fingerprint"):
        merge(m,{"fingerprint":"bad","decisions":records})


def test_decision_validation():
    model = compare("value 1\n", "value 2\n")
    i = next(iter(changes(model)))
    with pytest.raises(ValueError, match="Missing"):
        parse_decisions(model, [])
    with pytest.raises(ValueError, match="Duplicate"):
        parse_decisions(model, [[i, "A", changes(model)[i]["A"]], [i, "B", changes(model)[i]["B"]]])
    with pytest.raises(ValueError, match="Invalid"):
        parse_decisions(model, [[999, "A", ""]])
    with pytest.raises(ValueError, match="does not match"):
        parse_decisions(model, [[i, "A", "wrong"]])
    assert parse_decisions(model, [], "A")[1]


def test_one_sided_placement_ambiguity():
    a = "Stable opening.\nA unique one-sided note.\nStable conclusion.\n"
    b = "Stable opening.\nEntirely different other line.\nStable conclusion.\n"
    model = compare(a, b)
    picks = []
    for i, c in changes(model).items():
        side = "A" if c["A"] else "B"
        picks.append([i, side, c[side]])
    output, warnings = merge(model, picks)
    assert "A unique one-sided note." in output and "Entirely different other line." in output
    assert any("Placement ambiguous" in w for w in warnings)
