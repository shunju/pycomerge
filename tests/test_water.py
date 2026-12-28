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
