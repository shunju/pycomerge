from water_report import reading, tables, score
from modules.comparison import compare


def test_water_answer_key():
    report = list(tables())
    assert len(report) == 10
    for _, header, rows in report:
        assert 8 <= len(rows) <= 30
        assert all(len(row) == len(header) for row in rows)
    a, key = reading("A")
    assert len(key) == sum(len(rows) for _, _, rows in report)
    assert score(compare(a, a), {"A": key, "B": key}) == dict(
        correct=len(key), missed=0, wrong_table=0, wrong_row=0)


def test_table_matching_disambiguates_seasonal_rows():
    from .helpers import roundtrip
    data = {s: reading(s) for s in "ABCD"}
    keys = {s:k for s,(_,k) in data.items()}
    model = roundtrip(*(t for t,_ in data.values()), segmentation="table")
    stats = score(model, keys)
    assert stats["wrong_table"] == stats["wrong_row"] == 0
    assert stats["missed"] == 30  # ten prose rows vs three tables


def test_repeated_caption_keeps_uncertainty_visible():
    t = "Table 1\n\n| key | name |\n| --- | --- |\n| x | y |\n\n"
    m = compare(t+t, t, segmentation="table")
    assert any("Table identity uncertain" in note for p in m["passages"] for note in p["review"])
