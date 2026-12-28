"""Lossless schema 3/4 compact text grammar, independent of JSON file storage."""
from __future__ import annotations

import json
from math import isfinite
from pathlib import Path
import re

from .matching import Settings, segment_text
from .model import (SCHEMA_VERSION, presentation_source, read_parts, read_text,
                    reconstruct, source_labels)

FORMAT_NAME = "pycomerge"
HEADER_PREFIX = f"{FORMAT_NAME} "
MAGIC = f"{HEADER_PREFIX}{SCHEMA_VERSION}"
# First and latest released versions that read each schema. Update on release.
SCHEMA_RELEASES = {
    1: ("0.1.0", "0.1.0"),
    2: ("0.2.0", "0.2.0"),
    3: ("0.3.0", "0.3.0"),
}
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
    result=[HEADER_PREFIX + str(model["schema"]),"META "+j({k:v for k,v in model.items() if k not in omitted})]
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
    """Read compact comparison text and identify JSON errors as record errors."""
    try:
        return _parse_compact(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in compact record: {exc.msg}") from exc


def _require_supported_schema(version):
    """Reject unsupported schemas with release guidance where available."""
    if type(version) is not int or version < 1:
        raise ValueError("Invalid comparison schema: expected a positive integer")
    if version in (SCHEMA_VERSION, 4):
        return
    if version > 4:
        raise ValueError(
            f"Unsupported comparison schema {version}: this {FORMAT_NAME} supports schemas "
            f"3 and 4. Upgrade {FORMAT_NAME} to read newer comparisons."
        )
    if version in SCHEMA_RELEASES:
        first, latest = SCHEMA_RELEASES[version]
        releases = first if first == latest else f"{first}–{latest}"
        raise ValueError(
            f"Unsupported comparison schema {version}: open it with {FORMAT_NAME} "
            f"{releases}, or regenerate it from the original source files."
        )
    raise ValueError(f"Unsupported comparison schema {version}; this reader supports {SCHEMA_VERSION}")


def _parse_compact(text):
    """Decode compact records and validate the assembled comparison."""
    lines=text.split("\n")
    header = lines[0].removeprefix(HEADER_PREFIX)
    if not lines[0].startswith(HEADER_PREFIX) or not re.fullmatch(r"[1-9][0-9]*", header):
        raise ValueError("Invalid compact comparison header")
    _require_supported_schema(int(header))
    if len(lines)<6 or not lines[1].startswith("META "):
        raise ValueError("Missing or incomplete compact comparison metadata")
    model=json.loads(lines[1][5:])
    if not isinstance(model, dict) or type(model.get("schema")) is not int or model["schema"] != int(header):
        raise ValueError("Compact metadata schema does not match the header")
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
    """Check a decoded comparison and report structural errors as ValueError."""
    try:
        _validate_model(model)
    except KeyError as exc:
        raise ValueError(f"Missing comparison field or reference: {exc}") from exc
    except (AttributeError, IndexError, TypeError) as exc:
        raise ValueError(f"Malformed comparison record: {exc}") from exc


def _check_range(span, where):
    """Require two positive inclusive line endpoints in source order."""
    if (not isinstance(span, list) or len(span) != 2
            or any(type(value) is not int for value in span)
            or not 1 <= span[0] <= span[1]):
        raise ValueError(f"Invalid source range for {where}: expected two ordered positive integers")


def _check_source_geometry(model, passages, side):
    """Check that saved passages partition the reconstructed physical lines.

    Reconstruction checks the source digest, which covers the text but
    cannot detect incorrect range or line-count metadata. Derive those
    boundaries from the restored source, including blank separators.
    """
    prefix, segments = segment_text(reconstruct(model, side))
    choose = lambda _: side
    if prefix != read_parts(model["prefix"], choose):
        raise ValueError(f"Invalid leading whitespace for source {side}")
    offset = 0
    for pid in model["order"][side]:
        passage = passages[pid]
        end = offset + passage["line_counts"][side]
        where = f"passage {pid}, source {side}"
        if end > len(segments):
            raise ValueError(f"Invalid meaningful-line count for {where}")
        if passage["lines"][side] != [segments[offset].first, segments[end - 1].last]:
            raise ValueError(f"Source range for {where} does not match reconstructed lines")
        if read_parts(passage["parts"], choose) != "".join(seg.raw for seg in segments[offset:end]):
            raise ValueError(f"Meaningful-line count for {where} does not match the passage text")
        offset = end
    if offset != len(segments):
        raise ValueError(f"Passages do not cover all meaningful lines of source {side}")


def _validate_model(model):
    """Check model shape, source coverage, cross-references, and reconstruction."""
    from .ordering import conflict_pairs, group_location
    if not isinstance(model, dict):
        raise ValueError("Invalid comparison model: expected an object")
    _require_supported_schema(model.get("schema"))
    for key in ("order", "groups"):
        if not isinstance(model[key], dict):
            raise ValueError(f"Invalid {key}: expected an object")
    for key in ("prefix", "passages", "backbone", "presence", "moves", "dependencies", "rejected_links"):
        if not isinstance(model[key], list):
            raise ValueError(f"Invalid {key}: expected an array")
    sides=source_labels(model)
    presentation_source(model)
    if "settings" in model:
        settings = model["settings"]
        if not isinstance(settings, dict):
            raise ValueError("Invalid settings: expected an object")
        Settings(**{key: settings[key] for key in vars(Settings()) if key in settings})
    if "source_names" in model:
        names = model["source_names"]
        if not isinstance(names, dict) or any(
            s not in sides or not isinstance(name, str) for s, name in names.items()
        ):
            raise ValueError("Invalid source names")
    passages={p["pid"]:p for p in model["passages"]}
    if len(passages)!=len(model["passages"]) or any(not PID.fullmatch(p) for p in passages):
        raise ValueError("Invalid or duplicate passage IDs")
    for pid, passage in passages.items():
        if any(not isinstance(passage[key], dict) or set(passage[key]) != set(sides)
               for key in ("lines", "line_counts")):
            raise ValueError(f"Invalid source coverage for passage {pid}")
        for side in sides:
            where = f"passage {pid}, source {side}"
            span, count = passage["lines"][side], passage["line_counts"][side]
            if span is not None:
                _check_range(span, where)
            if type(count) is not int or count < 0 or (count > 0) != (span is not None):
                raise ValueError(f"Invalid meaningful-line count for {where}")
        if not isinstance(passage["review"], list) or any(
                not isinstance(note, str) for note in passage["review"]):
            raise ValueError(f"Invalid review notes for passage {pid}")
        for field in ("similarity", "weight"):
            value = passage[field]
            if value is not None and (type(value) not in (int, float)
                                      or (type(value) is float and not isfinite(value))):
                raise ValueError(f"Invalid {field} for passage {pid}: expected a finite number or null")
    if set(model["order"])!=set(sides):
        raise ValueError("Invalid order sources")
    for s in sides:
        order=model["order"][s]
        required={p for p,r in passages.items() if r["lines"][s] is not None}
        if not isinstance(order, list) or len(set(order))!=len(order) or set(order)!=required:
            raise ValueError(f"Invalid order {s}")
    support={pid:[s for s in sides if p["lines"][s] is not None] for pid,p in passages.items()}
    text_lookup={}
    def check_parts(parts,present):
        """Check inline alternatives against source presence and index their IDs."""
        if not isinstance(parts, list):
            raise ValueError("Invalid inline parts: expected an array")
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
        if not support[pid]:
            raise ValueError("Invalid source coverage")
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
        if not isinstance(r.get("reason"), str):
            raise ValueError("Invalid rejected-link reason: expected text")
        labels, ranges = r["sources"], r["ranges"]
        if (not isinstance(labels, list) or not isinstance(ranges, list)
                or len(labels) != 2 or len(set(labels)) != 2
                or not set(labels) <= set(sides) or len(ranges) != 2):
            raise ValueError("Invalid rejected-link sources or ranges")
        for side, span in zip(labels, ranges):
            _check_range(span, f"rejected link, source {side}")
    if model["schema"] == 4:
        from .model import character_spans
        spans = model.get("spans")
        if spans != character_spans(model) or any(
                type(x) is not int for row in spans.values() for span in row.values() for x in span):
            raise ValueError("Invalid source character spans")
    else:
        if "spans" in model:
            raise ValueError("Character spans require schema 4")
        for s in sides:
            _check_source_geometry(model, passages, s)


def load_model(path):
    """Load and validate a UTF-8 comparison in JSON or compact format."""
    text=read_text(path)
    if text.startswith(HEADER_PREFIX):
        return parse_compact(text)
    try:
        model=json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid comparison JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc
    validate_model(model)
    return model
