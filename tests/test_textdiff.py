import random
from modules.textdiff import diff_parts,pair_parts
from modules.model import counter,read_parts


def test_number_grouping_and_unicode_independence():
    parts=pair_parts("The value 21.5 and Cu²(H₂).","The value 23.8 and Cu₂(H³).",counter())
    assert [(p["A"],p["B"]) for p in parts if isinstance(p,dict)]==[("21.5","23.8"),("²","₂"),("₂","³")]


def test_nway_number_grouping():
    inputs={"A":"The value 21.5 and Cu²(H₂).","B":"The value 23.8 and Cu₂(H³).","C":"The value 22.7 and Cu²(H₃)."}
    parts=diff_parts(inputs,list(inputs),counter())
    assert any((p["A"],p["B"],p["C"])==("21.5","23.8","22.7") for p in parts if isinstance(p,dict))
    for s,t in inputs.items():
        assert read_parts(parts,lambda _:s)==t


def test_null_distinct_from_empty():
    parts=diff_parts({"A":"abc","C":"ab"},["A","B","C"],counter())
    assert parts[-1]=={"id":1,"A":"c","B":None,"C":""}


def test_random_overlapping_and_insertion_edits():
    r=random.Random(137)
    for _ in range(500):
        base="".join(r.choices("abc 123ₛ*",k=r.randrange(30)))
        readings={}
        for s in "ABCD":
            x=base
            for _ in range(4):
                i=r.randrange(len(x)+1)
                j=min(len(x),i+r.randrange(4))
                x=x[:i]+"".join(r.choices("abc 123ₛ*",k=r.randrange(4)))+x[j:]
            readings[s]=x
        parts=diff_parts(readings,list(readings),counter())
        for s,t in readings.items():
            assert read_parts(parts,lambda _:s)==t
