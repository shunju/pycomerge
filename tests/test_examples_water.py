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
    model = roundtrip(*(t for t,_ in data.values()), markdown_tables=True)
    stats = score(model, keys)
    assert stats["wrong_table"] == stats["wrong_row"] == 0
    assert stats["missed"] == 30  # ten prose rows vs three tables


def test_repeated_caption_keeps_uncertainty_visible():
    t = "Table 1\n\n| key | name |\n| --- | --- |\n| x | y |\n\n"
    m = compare(t+t, t, markdown_tables=True)
    assert any("Table identity uncertain" in note for p in m["passages"] for note in p["review"])


def test_table_rows_with_paragraphs_and_adaptive():
    from .helpers import roundtrip
    text = "Prose\nwraps\n\nTable 1\n\n| x | y |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |\n"
    m = roundtrip(text, text, segmentation="paragraph", markdown_tables=True, adaptive=True)
    assert [p["line_counts"]["A"] for p in m["passages"]] == [2, 1, 1, 1, 1, 1]


def test_swapped_duplicate_samples_keep_station_identity():
    # Table 8 in C swaps two A samples across an intervening B sample.
    data = readings()
    texts = []
    for side,(text,key) in data.items():
        first = next(i for i,k in key.items() if k == (8,0))
        texts.append("\n".join(text.splitlines()[first-5:first+6])+"\n")
    model = compare(*texts,markdown_tables=True)
    for line,other in [(7,9),(9,7)]:
        row = next(p for p in model["passages"] if p["lines"]["A"] == [line,line])
        assert row["lines"] == {s:[n,n] for s,n in zip("ABCD",[line,line,other,line])}
