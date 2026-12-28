import pytest
from benchmarks.local import Retry, config, assess, run


@pytest.mark.parametrize("data", [{"version":True,"passes":[]},
    {"version":1,"passes":[{"min_similarity":.5,"limit":1}]},
    {"version":1,"passes":[{"min_similarity":.5,"repeat":0}]}])
def test_bad_plan(data):
    with pytest.raises(ValueError):
        config(data)


def test_closed_gaps_and_stability():
    texts = [f"outside {x}\n\nA unique beginning\n\ninside {x}\n\nA unique end"
             for x in ("11111","22222")]
    result = run(texts,[Retry(.55,repeat=4)])
    first,last = result["runs"]
    assert first["candidates"] == [dict(A=[5,6],B=[5,6],review=True)]
    assert last["candidates"] == []


def test_partial_is_not_exact():
    result = assess([([1,3],[2,5])], {"sample":[[[1,2],[2,3]], [None,[4,5]]]})
    assert result["sample"]["partial"] == result["sample"]["wrong"] == 1


def test_context_checks_same_interval_without_number_rules():
    first = "Before the first section. "*8
    second = "Between the two sections. "*8
    last = "Epilogue and references. "*8
    texts = ["\n\n".join([first,x,second,y,last]) for x,y in
             [("Section Alpha","Section Beta"),("Section Beta","Section Gamma")]]
    result = run(texts,[])
    pairs = [(p["A"],p["B"]) for p in result["context"]["candidates"]]
    assert ([3,4],[3,4]) in pairs and ([7,8],[7,8]) in pairs


def test_script_hints_cannot_overwrite_or_cross():
    from benchmarks.local import seeded
    region = [[[i,i] for i in range(1,5)] for _ in range(2)]
    hints = dict(sources=["a","b"], anchors=[[[2,2],[3,3]]])
    assert seeded([region],["a","b"],hints) == [[[[1,1]],[[1,1],[2,2]]], [[[3,3],[4,4]],[[4,4]]]]
    with pytest.raises(ValueError,match="digest"):
        seeded([region],["b","a"],hints)
    hints["anchors"].append([[3,3],[2,2]])
    with pytest.raises(ValueError,match="conflicting"):
        seeded([region],["a","b"],hints)


def test_context_configuration():
    data = dict(version=1,passes=[],context={"long":80})
    assert config(data) == ([],{"short":48,"long":80})
    for invalid in ({"short":120},{"extra":1},{"long":True}):
        with pytest.raises(ValueError):
            config(dict(data,context=invalid))
