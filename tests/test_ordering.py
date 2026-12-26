from __future__ import annotations

from itertools import product

import pytest

from modules.model import changes
from modules.ordering import maximum_weight_backbone
from modules.decisions import merge
from .helpers import check_roundtrip, complete


def test_backbone_prefers_long_text():
    assert maximum_weight_backbone(["P1", "P2", "P3"], ["P2", "P3", "P1"],
                                   {"P1": 500, "P2": 10, "P3": 15}) == ["P1"]


def test_structural_conflicts():
    anchor="Anchor with considerable unique content. "*8+"\n"
    a,b="Short alpha\n","Different beta\n"
    m=check_roundtrip(a+b+anchor,anchor+b+a)
    assert len(m["moves"])==2
    for labels in product("AB",repeat=2):
        records=[[p["id"],side,p[side]] for p,side in zip(m["moves"],labels)]
        out,warnings=merge(m,records)
        assert sorted(out.splitlines())==sorted((a+b+anchor).splitlines())
        if labels[0]!=labels[1]:
            assert any("Contradictory" in w or "cycle" in w for w in warnings)
    move=m["moves"][0]
    records=complete(m,"A")
    records[0]=[move["id"],"X","custom move"]
    with pytest.raises(ValueError,match="textual"):
        merge(m,records,allow_custom=True)
