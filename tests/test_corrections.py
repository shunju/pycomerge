import pytest
from modules.comparison import compare
from modules.corrections import PendingReview
from modules.decisions import merge
from modules.model import fingerprint, digest

TEXT = "aaa C_s and C_s.\nNext page."
MODEL = compare(TEXT,TEXT)


def edit(old,new,scope="P001"):
    return dict(scope=scope,find=old,replace=new,evidence="notation")


def envelope(*edits, **extra):
    return dict(fingerprint=fingerprint(MODEL),decisions=[],corrections=list(edits),**extra)


def test_overlapping_context_and_duplicate():
    a = edit("aaa C_s and","aaa Cₛ and")
    b = edit("C_s and C_s.","C_s and Cₛ.")
    report = {}
    records = envelope(b,a,a)
    with pytest.raises(ValueError,match="allow-custom"):
        merge(MODEL,records)
    assert merge(MODEL,records,allow_custom=True,report=report)[0] == TEXT.replace("C_s","Cₛ")
    assert len(report["edits"]) == 2 and report["merge_digest"] == digest(TEXT)
    with pytest.raises(ValueError,match="fingerprint"):
        merge(MODEL,dict(records,merge_digest="stale"),allow_custom=True)


@pytest.mark.parametrize("edits", [
    [edit("aa","a")], [edit("C_s","Cₛ")], [edit("missing","new")],
    [edit("aaa","aaaX"),edit("aaa","aaaY")],
    [edit("aaa","abc"),edit("aaa","ax")],
    [edit("aaa","a",["P002","P001"])], [edit("aaa","a","P003")]])
def test_pending(edits):
    with pytest.raises(PendingReview) as info:
        merge(MODEL,envelope(*edits),allow_custom=True)
    assert info.value.report["provisional"] == TEXT


def test_join_and_challenge_without_variants():
    change = edit(".\nNext","!\nNext",["P001","P002"])
    assert merge(MODEL,envelope(change),allow_custom=True)[0] == TEXT.replace(".\n","!\n")
    item = dict(passage="P001", quotes={"A":"aaa","B":"C_s"}, reason="wrong pairing")
    with pytest.raises(PendingReview,match="wrong pairing"):
        merge(MODEL,envelope(objections=[item]))
    with pytest.raises(ValueError,match="evidence"):
        merge(MODEL,envelope(objections=[dict(item,quotes={"B":"invented"})]))


def test_unflagged_model_can_still_trigger_triage():
    from modules.review import signals
    model = compare("Sample: >77 K\n", "Sample: 77 K\n")
    flags = signals(model,{"P001":"Sample: 77 °C\n"})
    assert flags == {"P001":["inequality","unit"]}
    rows = "| W2 | 10 |\n| W2 | 11 |\n"
    assert signals(compare(rows,rows),{}) == {
        "P001":["repeated first cell"],"P002":["repeated first cell"]}


def test_misspelt_objection_cannot_silently_finalise():
    with pytest.raises(ValueError,match="Unknown decision envelope"):
        merge(MODEL,envelope(objection=[]))
