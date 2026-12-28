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


def test_backbone_and_moves_against_exhaustive_subsequences():
    from itertools import combinations, permutations
    from modules.ordering import move_groups
    common = ("a", "b", "c", "d", "e")
    for right in permutations(common):
        orders = {"A": ["left", *common], "B": [*right, "right"]}
        increasing = [seq for n in range(1, len(common)+1)
                      for seq in combinations(common, n)
                      if tuple(sorted(seq, key=right.index)) == seq]
        for values in ((1, 1, 1, 1, 1), (1, 2, 5, 2, 1)):
            weights = dict(zip(common, values))
            expected = min(increasing, key=lambda seq: (-sum(map(weights.get, seq)), seq))
            actual, demoted = stable_backbone(orders, weights, "AB")
            assert tuple(actual) == expected and not demoted
            inverted = {p for pair in combinations(common, 2)
                        if right.index(pair[0]) > right.index(pair[1]) for p in pair}
            groups = move_groups({"order": orders, "backbone": actual})
            assert {p for g in groups for p in g} == inverted.difference(expected)
