from modules.comparison import compare
from modules.compact_format import compact,parse_compact
from modules.model import changes,reconstruct,fingerprint
from modules.decisions import merge


def decisions_for(model,side):
    return [[cid,side,v[side]] for cid,v in changes(model).items() if v[side] is not None]


def roundtrip(*texts,**kwargs):
    m=compare(*texts,**kwargs)
    parsed=parse_compact(compact(m))
    assert m==parsed and fingerprint(m)==fingerprint(parsed)
    for side,t in zip(m["sources"],texts):
        assert reconstruct(parsed,side)==t
        assert merge(parsed,decisions_for(parsed,side))[0]==t
        assert merge(parsed,[],default=side)[0]==t
    return m
