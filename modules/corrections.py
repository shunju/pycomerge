"""Resolve literal proposals against a single immutable editorial reading."""
from os.path import commonprefix

from .model import digest, read_parts, fingerprint
from .review import signals


class PendingReview(ValueError):
    def __init__(self, report):
        self.report = report
        super().__init__("Editorial review pending: " + "; ".join(
            item["reason"] for item in report["pending"]))


def target(text, bounds, edit):
    if not isinstance(edit, dict) or set(edit) != {"scope", "find", "replace", "evidence"}:
        raise ValueError("Expected scope, find, replace and evidence")
    scope = edit["scope"]
    if isinstance(scope, str):
        scope = [scope]
    if not isinstance(scope, list) or not scope or not all(isinstance(p,str) and p in bounds for p in scope):
        raise ValueError("Unknown or omitted scope")
    start = bounds[scope[0]][0]
    end = start
    for pid in scope:
        if bounds[pid][0] != end:
            raise ValueError("Scope must be contiguous in merge order")
        end = bounds[pid][1]
    old, new = edit["find"], edit["replace"]
    if not all(isinstance(edit[k],str) for k in ("find","replace","evidence")) or not edit["evidence"].strip():
        raise ValueError("Expected literal strings and nonempty evidence")
    if not old or old == new:
        raise ValueError("Expected a nonempty search and a change")
    pos = text.find(old, start, end)
    if pos < 0 or text.find(old, pos+1, end) >= 0:
        raise ValueError("Expected one literal occurrence")
    left = len(commonprefix([old,new]))
    right = len(commonprefix([old[left:][::-1],new[left:][::-1]]))
    return pos+left, pos+len(old)-right, new[left:len(new)-right]


def conflicts(x,y):
    a,b,_ = x
    c,d,_ = y
    return max(a,c) < min(b,d) or a == b == c == d or a < c == d < b or c < a == b < d


def review(model, envelope, prefix, passages):
    text = prefix + "".join(passages.values())
    bounds = {}
    offset = len(prefix)
    for pid, raw in passages.items():
        bounds[pid] = (offset, offset+len(raw))
        offset += len(raw)
    report = dict(fingerprint=fingerprint(model), merge_digest=digest(text), pending=[], edits=[], signals=signals(model,passages))
    if "merge_digest" in envelope and envelope["merge_digest"] != report["merge_digest"]:
        raise ValueError("Provisional merge fingerprint mismatch")
    edits = envelope.get("corrections", [])
    objections = envelope.get("objections", [])
    if not isinstance(edits,list) or not isinstance(objections,list):
        raise ValueError("Corrections and objections must be arrays")
    by_id = {p["pid"]:p for p in model["passages"]}
    for item in objections:
        if not isinstance(item,dict) or set(item) != {"passage","quotes","reason"}:
            raise ValueError("Expected passage, quotes and reason")
        p = by_id.get(item["passage"])
        quotes = item["quotes"]
        if (not p or not isinstance(quotes,dict) or not quotes
                or not isinstance(item["reason"],str) or not item["reason"].strip()):
            raise ValueError("Invalid objection")
        for side,quote in quotes.items():
            if (not p["lines"].get(side) or not isinstance(quote,str) or not quote.strip()
                    or quote not in read_parts(p["parts"], lambda _:side)):
                raise ValueError("Invalid objection evidence")
        report["pending"].append(item)
    unique = {}
    for edit in edits:
        try:
            change = target(text,bounds,edit)
        except ValueError as exc:
            entry = dict(reason=str(exc), proposal=edit)
            if isinstance(edit,dict):
                scope = edit.get("scope")
                ids = scope if isinstance(scope,list) else [scope]
                entry["excerpt"] = {p:passages[p] for p in ids if isinstance(p,str) and p in passages}
            report["pending"].append(entry)
        else:
            unique.setdefault(change,[]).append(edit)
    for change in sorted(unique):
        start,end,replacement = change
        record = dict(start=start, original=text[start:end], replacement=replacement,
                      proposals=unique[change])
        if any(other != change and conflicts(change,other) for other in unique):
            report["pending"].append(dict(record, reason="Conflicting corrections"))
        else:
            report["edits"].append(record)
    if report["pending"]:
        report["provisional"] = text
        raise PendingReview(report)
    for start,end,replacement in sorted(unique, reverse=True):
        text = text[:start]+replacement+text[end:]
    return text, report
