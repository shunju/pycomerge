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
