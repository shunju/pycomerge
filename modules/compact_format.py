"""Lossless version-3 compact text grammar, independent of JSON file storage."""
from __future__ import annotations

import json
from pathlib import Path
import re

from .model import SCHEMA_VERSION, presentation_source, read_text, reconstruct, source_labels

MAGIC = "pycomerge 3"
ID = re.compile(r"[1-9][0-9]*(?:\.[1-9][0-9]*)?")
PID = re.compile(r"P[0-9]{3,}")
DECODER = json.JSONDecoder()
ESCAPES = {"\\": "\\", "{": "{", "}": "}", "n": "\n", "r": "\r", "t": "\t"}


def j(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def escape_shared(text: str) -> str:
    reverse = {value: key for key, value in ESCAPES.items()}
    return "".join("\\" + reverse[c] if c in reverse else
                   f"\\u{ord(c):04x}" if ord(c) < 32 or ord(c) == 127 else c
                   for c in text)


def encode_parts(parts: list, sides) -> str:
    return "".join(escape_shared(p) if isinstance(p, str) else
                   "{" + p["id"] + ":" + "|".join(j(p[s]) for s in sides) + "}"
                   for p in parts)


def decode_parts(raw: str, sides) -> list:
    """Scan inline variants with JSON string decoding, not delimiter splitting."""
    result, shared = [], []
    i = 0
    while i < len(raw):
        c = raw[i]
        if c == "\\":
            i += 1
            if i >= len(raw):
                raise ValueError("Trailing escape")
            if raw[i] == "u":
                code = raw[i + 1:i + 5]
                if not re.fullmatch(r"[0-9a-fA-F]{4}", code):
                    raise ValueError("Invalid Unicode escape")
                shared.append(chr(int(code, 16)))
                i += 5
            else:
                if raw[i] not in ESCAPES:
                    raise ValueError(f"Unknown escape \\{raw[i]}")
                shared.append(ESCAPES[raw[i]])
                i += 1
        elif c == "{":
            if shared:
                result.append("".join(shared))
                shared = []
            match = ID.match(raw, i + 1)
            if not match or raw[match.end():match.end() + 1] != ":":
                raise ValueError("Invalid inline change ID")
            end=match.end()+1
            readings={}
            for n,side in enumerate(sides):
                value,end=DECODER.raw_decode(raw,end)
                if value is not None and not isinstance(value,str):
                    raise ValueError("Invalid inline reading")
                readings[side]=value
                if n<len(sides)-1:
                    if raw[end:end+1]!="|":
                        raise ValueError("Expected | between readings")
                    end+=1
            if raw[end:end+1]!="}":
                raise ValueError("Wrong number of readings")
            result.append({"id":match.group(),**readings})
            i = end + 1
        elif c == "}":
            raise ValueError("Unescaped closing brace")
        else:
            shared.append(c)
            i += 1
    if shared:
        result.append("".join(shared))
    return result


def fmt_range(span):
    if span is None:
        return "-"
    a, b = span
    return str(a) if a == b else f"{a}-{b}"


def parse_range(text):
    if text == "-":
        return None
    if not re.fullmatch(r"[1-9][0-9]*(?:-[1-9][0-9]*)?", text):
        raise ValueError(f"Invalid source range {text!r}")
    values = list(map(int, text.split("-")))
    if values[0] > values[-1]:
        raise ValueError("Reversed range")
    return [values[0], values[-1]]


def compact(model):
    sides=list(model["sources"])
    omitted={"prefix","passages","order","backbone","moves","presence","dependencies","groups","rejected_links"}
    result=[MAGIC,"META "+j({k:v for k,v in model.items() if k not in omitted})]
    for s in sides:
        result.append(f"ORDER {s}: "+" ".join(model["order"][s]))
    result+=["BACKBONE: "+" ".join(model["backbone"]),"PREFIX\t"+encode_parts(model["prefix"],sides)]
    presence={r["passage"]:r for r in model["presence"]}
    for p in model["passages"]:
        pid=p["pid"]
        if pid in presence:
            result.append("PRESENCE "+pid+"\t"+encode_parts([presence[pid]],sides))
        ranges=" ".join(f"{s}:{fmt_range(p['lines'][s])}" for s in sides)
        counts=":".join(str(p["line_counts"][s]) for s in sides)
        result.extend((
            f"{pid} {ranges} {counts} {j(p['similarity'])} {j(p['weight'])}",
            encode_parts(p["parts"], sides),
            "",
        ))
        if p["review"]:
            result.append(f"REVIEW {pid} "+j(p["review"]))
    for r in model["rejected_links"]:
        result.append("REJECTED "+j(r))
    for m in model["moves"]:
        result.append("MOVE "+"+".join(m["passages"])+"\t"+encode_parts([m],sides))
    for d in model["dependencies"]:
        result.append("RELATED "+d["passage"]+" "+" ".join(d["ids"]))
    for g,members in model["groups"].items():
        result.append("GROUP "+g+" "+" ".join(members))
    return "\n".join(result)+"\n"


def parse_compact(text):
    lines=text.split("\n")
    if len(lines)<6 or lines[0]!=MAGIC or not lines[1].startswith("META "):
        raise ValueError("Not a schema 3 compact comparison")
    model=json.loads(lines[1][5:])
    if not isinstance(model,dict) or model.get("schema")!=SCHEMA_VERSION:
        raise ValueError("Invalid compact metadata")
    sides=source_labels(model)
    model.update(prefix=[],passages=[],order={},backbone=[],moves=[],presence=[],dependencies=[],groups={},rejected_links=[])
    lookup={}
    seen=set()
    records = iter(lines[2:])
    for line in records:
        if not line:
            continue
        if line.startswith("ORDER "):
            label,sep,body=line.partition(":")
            if not sep or label not in {f"ORDER {s}" for s in sides} or label in seen:
                raise ValueError("Invalid or duplicate ORDER")
            seen.add(label)
            model["order"][label[-1]]=body.split()
        elif line.startswith("BACKBONE:"):
            if "BACKBONE" in seen:
                raise ValueError("Duplicate BACKBONE")
            seen.add("BACKBONE")
            model["backbone"]=line[9:].split()
        elif line.startswith("PREFIX\t"):
            if "PREFIX" in seen:
                raise ValueError("Duplicate PREFIX")
            seen.add("PREFIX")
            model["prefix"]=decode_parts(line.split("\t",1)[1],sides)
        elif line.startswith("REVIEW "):
            _,pid,notes=line.split(" ",2)
            if pid not in lookup or ("REVIEW",pid) in seen:
                raise ValueError("Duplicate or unknown REVIEW passage")
            seen.add(("REVIEW",pid))
            lookup[pid]["review"]=json.loads(notes)
        elif line.startswith("REJECTED "):
            model["rejected_links"].append(json.loads(line[9:]))
        elif line.startswith(("MOVE ","PRESENCE ")):
            header,sep,raw=line.partition("\t")
            parts=decode_parts(raw,sides)
            if not sep or len(parts)!=1 or not isinstance(parts[0],dict):
                raise ValueError("Invalid structural record")
            if header.startswith("MOVE "):
                model["moves"].append(dict(parts[0],passages=header[5:].split("+")))
            else: model["presence"].append(dict(parts[0],passage=header[9:]))
        elif line.startswith("RELATED "):
            _,pid,a,b=line.split()
            model["dependencies"].append({"passage":pid,"ids":[a,b]})
        elif line.startswith("GROUP "):
            _,group,*members=line.split()
            if group in model["groups"]:
                raise ValueError("Duplicate GROUP")
            model["groups"][group]=members
        else:
            header,sep,raw=line.partition("\t")
            fields=header.split()
            if len(fields)!=len(sides)+4:
                raise ValueError("Invalid passage header")
            pid=fields[0]
            ranges=fields[1:1+len(sides)]
            counts,similarity,weight=fields[-3:]
            if not PID.fullmatch(pid) or pid in lookup or any(not r.startswith(s+":") for s,r in zip(sides,ranges)):
                raise ValueError("Invalid or duplicate passage")
            if not sep:
                # A passage body occupies exactly one encoded line.
                raw = next(records, None)
                if raw is None or next(records, None) != "":
                    raise ValueError("Expected passage body followed by a blank line")
            counts=list(map(int,counts.split(":")))
            if len(counts)!=len(sides):
                raise ValueError("Invalid line counts")
            passage={"pid":pid,"lines":{s:parse_range(r[2:]) for s,r in zip(sides,ranges)},
                     "line_counts":dict(zip(sides,counts)),"similarity":json.loads(similarity),"weight":json.loads(weight),
                     "review":[],"parts":decode_parts(raw,sides)}
            model["passages"].append(passage)
            lookup[pid]=passage
    if not ({"BACKBONE","PREFIX"}|{f"ORDER {s}" for s in sides})<=seen:
        raise ValueError("Missing compulsory compact record")
    validate_model(model)
    return model


def validate_model(model):
    from .ordering import conflict_pairs, group_location
    if not isinstance(model,dict) or model.get("schema")!=SCHEMA_VERSION:
        raise ValueError("Unsupported model schema")
    sides=source_labels(model)
    presentation_source(model)
    if "source_names" in model:
        names = model["source_names"]
        if not isinstance(names, dict) or any(
            s not in sides or not isinstance(name, str) for s, name in names.items()
        ):
            raise ValueError("Invalid source names")
    passages={p["pid"]:p for p in model["passages"]}
    if len(passages)!=len(model["passages"]) or any(not PID.fullmatch(p) for p in passages):
        raise ValueError("Invalid or duplicate passage IDs")
    if set(model["order"])!=set(sides):
        raise ValueError("Invalid order sources")
    for s in sides:
        order=model["order"][s]
        required={p for p,r in passages.items() if r["lines"][s] is not None}
        if len(set(order))!=len(order) or set(order)!=required:
            raise ValueError(f"Invalid order {s}")
        ranges=[passages[p]["lines"][s] for p in order]
        if any(a[1]>=b[0] for a,b in zip(ranges,ranges[1:])):
            raise ValueError("Overlapping source ranges")
    support={pid:[s for s in sides if p["lines"][s] is not None] for pid,p in passages.items()}
    text_lookup={}
    def check_parts(parts,present):
        for part in parts:
            if isinstance(part,str):
                continue
            if not isinstance(part,dict) or set(part)!={"id",*sides}:
                raise ValueError("Invalid variant")
            cid=part["id"]
            if cid in text_lookup:
                raise ValueError("Duplicate change IDs")
            for s in sides:
                if s in present or len(present)==1:
                    if not isinstance(part[s],str):
                        raise ValueError("Invalid available reading")
                    if s not in present and part[s]!="":
                        raise ValueError("Absent singleton reading must be empty")
                elif part[s] is not None:
                    raise ValueError("Unavailable reading must be null")
            text_lookup[cid]=part
        if len(present)==1 and (len(parts)!=1 or not isinstance(parts[0],dict)):
            raise ValueError("Singleton passage needs whole-text variant")
    check_parts(model["prefix"],sides)
    for pid,p in passages.items():
        if not support[pid] or set(p["lines"])!=set(sides) or set(p["line_counts"])!=set(sides):
            raise ValueError("Invalid source coverage")
        if any((p["line_counts"][s]>0)!=(s in support[pid]) for s in sides):
            raise ValueError("Invalid line counts")
        check_parts(p["parts"],support[pid])
    presence={}
    for r in model["presence"]:
        p=r["passage"]
        if p not in support or p in presence:
            raise ValueError("Invalid presence record")
        if any(r[s]!=("present" if s in support[p] else "absent") for s in sides):
            raise ValueError("Invalid presence reading")
        presence[p]=r
    if set(presence)!={p for p,v in support.items() if 1<len(v)<len(sides)}:
        raise ValueError("Invalid presence coverage")
    backbone=model["backbone"]
    stable=set(backbone)
    if len(stable)!=len(backbone) or not stable<={p for p,v in support.items() if len(v)>1}:
        raise ValueError("Invalid backbone")
    for s in sides:
        if [p for p in model["order"][s] if p in stable]!=[p for p in backbone if s in support[p]]:
            raise ValueError("Backbone order mismatch")
    moved=[]
    for move in model["moves"]:
        g=move["passages"]
        if not g or any(p not in support or support[p]!=support[g[0]] for p in g):
            raise ValueError("Invalid move group")
        for s in sides:
            order=model["order"][s]
            if s in support[g[0]]:
                i=order.index(g[0])
                if order[i:i+len(g)]!=g:
                    raise ValueError("Noncontiguous move group")
            if move[s]!=group_location(order,g,backbone):
                raise ValueError("Invalid move placement")
        moved.extend(g)
    expected={p for pair in conflict_pairs(model["order"]) for p in pair}-stable
    if set(moved)!=expected or len(moved)!=len(set(moved)) or any(set(pair)<=stable for pair in conflict_pairs(model["order"])):
        raise ValueError("Invalid move coverage")
    all_ids=list(text_lookup)+[r["id"] for r in model["presence"]+model["moves"]]
    ids=set(all_ids)
    if len(ids)!=len(all_ids) or not all(isinstance(i,str) and ID.fullmatch(i) for i in ids):
        raise ValueError("Invalid or duplicate change IDs")
    seen=set()
    for group,members in model["groups"].items():
        if not ID.fullmatch(group) or "." in group or group in ids or len(members)<2:
            raise ValueError("Invalid group ID")
        if members!=[f"{group}.{i}" for i in range(1,len(members)+1)] or not set(members)<=text_lookup.keys() or seen&set(members):
            raise ValueError("Invalid group members")
        if len({tuple(text_lookup[m][s] for s in sides) for m in members})!=1:
            raise ValueError("Group alternatives differ")
        seen.update(members)
    if {i for i in ids if "." in i}!=seen:
        raise ValueError("Unregistered group member")
    for d in model["dependencies"]:
        if d["passage"] not in passages or not set(d["ids"])<={p["id"] for p in passages[d["passage"]]["parts"] if isinstance(p,dict)}:
            raise ValueError("Invalid dependency")
    for r in model["rejected_links"]:
        if not set(r["passages"])<=passages.keys() or len(r["passages"])<2:
            raise ValueError("Invalid rejected-link reference")
    for s in sides:
        reconstruct(model,s)


def load_model(path):
    text=read_text(path)
    if text.startswith(MAGIC+"\n"):
        return parse_compact(text)
    model=json.loads(text)
    validate_model(model)
    return model
