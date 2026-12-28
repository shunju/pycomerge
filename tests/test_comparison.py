from itertools import permutations
from pathlib import Path
import pytest
from modules.comparison import compare
from modules.matching import Settings
from modules.model import changes,read_text
from .helpers import roundtrip

EXAMPLES=Path(__file__).resolve().parents[1]/"examples"


@pytest.mark.parametrize("texts",[
    ("",""),("","word\n","\t\n"),("\n\t\nA\r\n\r\nB","A\nB\n","A\rB"),
    ("\ufeffTitle\r\nCu²+\r\n","Title\nCu₂+","Title\nCu⁺\n"),
    ("same\n","same\n","same\n","same\n"),
    ("Curly {braces} | pipes \\ backslash\n","Curly {\"braces\"} | pipes \\ backslash\n","Curly {braces}"),
    ("prefix\x00\x1f\u2028\nP001 A:1 B:2\t","prefix\x01\x1f\u2028\nORDER B:\t","")
])
def test_lossless(texts):
    roundtrip(*texts,group_repeated=True)


def test_all_24_permutations():
    anchor="The long central paragraph contains several distinctive details. "*4+"\n"
    a="Title\nShort note.\n"+anchor+"End.\n"
    b="Title\n"+anchor.replace("details","facts")+"Short note.\nEnd.\n"
    c="Title\nShort note.\n"+anchor+"One-sided additional thought.\nEnd.\n"
    d="Title\n"+anchor+"End.\n"
    originals=(a,b,c,d)
    expected=roundtrip(*originals,group_repeated=True)
    for perm in permutations(range(4)):
        m=roundtrip(*(originals[i] for i in perm),group_repeated=True)
        remap=dict(zip("ABCD",["ABCD"[i] for i in perm]))
        assert {remap[s]:order for s,order in m["order"].items()}==expected["order"]
        assert m["backbone"]==expected["backbone"]
        assert remap[m["presentation_side"]]==expected["presentation_side"]
        assert {i:{remap[s]:v[s] for s in m["sources"]} for i,v in changes(m).items()}=={
            i:{s:v[s] for s in expected["sources"]} for i,v in changes(expected).items()}


def test_settings_are_not_mutated():
    settings=Settings()
    original=vars(settings).copy()
    compare("A\n","B\n","C\n",settings=settings,group_repeated=True)
    assert vars(settings)==original


def test_nist_reverse_permutation():
    paths=sorted(EXAMPLES.glob("nist/nist-*.txt"))
    texts=[read_text(p) for p in paths]
    a=roundtrip(*texts,group_repeated=True)
    b=roundtrip(*texts[::-1],group_repeated=True)
    relabel=dict(zip("ABCD","DCBA"))
    assert a["order"]=={relabel[s]:order for s,order in b["order"].items()}
    assert a["backbone"]==b["backbone"]
    assert a["presentation_side"]==relabel[b["presentation_side"]]
    assert {i:{s:v[s] for s in a["sources"]} for i,v in changes(a).items()}=={
        i:{relabel[s]:v[s] for s in b["sources"]} for i,v in changes(b).items()}


@pytest.mark.parametrize("n", [2, 3, 4])
@pytest.mark.parametrize("mode", ["min", "mean"])
def test_nist_readings(n, mode):
    paths = sorted(EXAMPLES.glob("nist/nist-*.txt"))
    texts = [read_text(p) for p in paths[:n]]
    model = roundtrip(*texts, cluster_similarity_mode=mode)
    assert len(model["sources"]) == n
    assert any(
        all(span and "Only SI units" in "".join(text.splitlines(keepends=True)[span[0]-1:span[1]])
            for span, text in zip((p["lines"][side] for side in model["sources"]), texts))
        for p in model["passages"]
    )


def test_four_source_joint_move():
    intro = "Archive inventory.\n"
    moved = "Cedar voucher.\nCopper tally.\nParcel stamp.\n"
    stable = (
        "The inventory records entries from the eastern gallery, including receipts for two framed landscapes.\n"
        "Renovation plans describe the skylight supports and the route to the temporary entrance.\n"
    )
    a = intro + moved + stable
    b = intro + stable + moved
    c = a.replace("eastern", "western")
    d = b.replace("temporary", "side")
    model = roundtrip(a, b, c, d)
    assert any(len(move["passages"]) == 3 for move in model["moves"])


def test_table_row_reconciliation_modes():
    row = "| Room | North shelf | Blue folder |"
    inputs = (row.replace("North", "South"), row, row.replace("Blue", "Rust"))
    texts = tuple(text + "\n" for text in inputs)
    settings = Settings(min_similarity=0.86)
    conservative = roundtrip(*texts, settings=settings, cluster_similarity_mode="min")
    flexible = roundtrip(*texts, settings=settings, cluster_similarity_mode="mean")
    assert conservative["rejected_links"]
    assert len(conservative["passages"]) == 2
    assert len(flexible["passages"]) == 1
    assert any("Mean accepted weak pair" in note for p in flexible["passages"] for note in p["review"])

def test_edition_chapters_align_story_lines():
    a, b = [read_text(path) for path in sorted(EXAMPLES.glob("frankenstein/frankenstein-*-ch*.txt"))]
    assert all(10_000 <= len(text.encode("utf-8")) <= 50_000 for text in (a, b))
    model = roundtrip(a, b)
    body = {
        side: text.splitlines(keepends=True)
        for side, text in zip("AB", (a, b))
    }
    paired = [
        p for p in model["passages"]
        if all(span and span[0] > 4 for span in p["lines"].values())
    ]
    assert len(paired) >= 40
    assert any(
        all("Morning, dismal and wet" in "".join(body[side][span[0]-1:span[1]])
            for side, span in p["lines"].items())
        for p in paired
    )


@pytest.mark.parametrize("count", (2, 3, 4))
@pytest.mark.parametrize("mode", ("min", "mean"))
def test_jin_readings_roundtrip(count, mode):
    files = sorted(EXAMPLES.glob("jin2023/Jin2023-*.txt"))
    assert len(files) == 4
    texts = [read_text(path) for path in files[:count]]
    model = roundtrip(*texts, cluster_similarity_mode=mode)
    assert len(model["sources"]) == count
    header_lengths = [text.split("\n\n", 1)[0].count("\n") + 2 for text in texts]
    assert any(
        all(span and span[0] > header_length
            for span, header_length in zip(passage["lines"].values(), header_lengths))
        for passage in model["passages"]
    )


def test_jin_reverse_permutation():
    texts = [read_text(p) for p in sorted(EXAMPLES.glob("jin2023/Jin2023-*.txt"))]
    a = roundtrip(*texts, group_repeated=True)
    b = roundtrip(*texts[::-1], group_repeated=True)
    labels = dict(zip("ABCD", "DCBA"))
    assert a["order"] == {labels[s]: order for s, order in b["order"].items()}
    assert a["backbone"] == b["backbone"]
    assert a["presentation_side"] == labels[b["presentation_side"]]
    assert {i: {s: v[s] for s in a["sources"]} for i, v in changes(a).items()} == {
        i: {labels[s]: v[s] for s in b["sources"]} for i, v in changes(b).items()
    }
