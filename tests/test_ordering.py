from modules.ordering import maximum_weight_backbone,stable_backbone
from modules.model import changes
from modules.decisions import merge
from .helpers import roundtrip


def test_weighted_backbone():
    assert maximum_weight_backbone(["P1","P2","P3"],["P2","P3","P1"],{"P1":500,"P2":10,"P3":15})==["P1"]


def test_stable_cycle_demoted():
    order={"A":["P1","P2"],"B":["P2","P3"],"C":["P3","P1"]}
    stable,demoted=stable_backbone(order,{"P1":10,"P2":20,"P3":30},list(order))
    assert demoted==["P1"] and stable==["P2","P3"]


def test_joint_moves():
    long="Long anchor paragraph of distinct content. "*8+"\n"
    small="Short note.\nDifferent affiliation.\n"
    m=roundtrip(small+long,long+small,small+long)
    assert len(m["moves"])==1 and len(m["moves"][0]["passages"])==2


def test_mixed_precedence_cycle_warning():
    a="Alpha unique paragraph.\n"
    b="Beta distinct paragraph.\n"
    c="Gamma different paragraph.\n"
    m=roundtrip(a+b,b+c,c+a)
    records=[]
    for i,v in changes(m).items():
        s=next(s for s in m["sources"] if v[s]=="present")
        records.append([i,s,v[s]])
    text,w=merge(m,records)
    assert sorted(text.splitlines())==sorted((a+b+c).splitlines())
    assert any("cycle" in x for x in w)
