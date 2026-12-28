from water_report import readings, score
from modules.comparison import compare


def test_water_answer_key():
    a, key = readings()["A"]
    report = {n for n,_ in key.values()}
    assert len(report) == 10
    for n in report:
        assert 8 <= sum(t == n for t,_ in key.values()) <= 30
    assert len(key) == len(set(key.values()))
    assert score(compare(a, a), {"A": key, "B": key}) == dict(
        correct=len(key), missed=0, wrong_table=0, wrong_row=0)


def test_table_matching_disambiguates_seasonal_rows():
    from .helpers import roundtrip
    data = readings()
    keys = {s:k for s,(_,k) in data.items()}
    model = roundtrip(*(t for t,_ in data.values()), segmentation="table")
    stats = score(model, keys)
    assert stats["wrong_table"] == stats["wrong_row"] == 0
    assert stats["missed"] == 30  # ten prose rows vs three tables


def test_repeated_caption_keeps_uncertainty_visible():
    t = "Table 1\n\n| key | name |\n| --- | --- |\n| x | y |\n\n"
    m = compare(t+t, t, segmentation="table")
    assert any("Table identity uncertain" in note for p in m["passages"] for note in p["review"])
