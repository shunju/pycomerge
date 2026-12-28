"""Orchestrate n-way passage alignment, exact variants and presentation numbering."""
from __future__ import annotations

from time import perf_counter
from collections import defaultdict
from .boundaries import split_interruptions
from .matching import PHYSICAL_LINES, Settings, normalized, segment_text, group_text, physical_range
from .clustering import cluster_sources, intervals, pair_scores, aggregate
from .model import SCHEMA_VERSION, FRAGMENT_SCHEMA, SIDES, counter, digest, part_lists, reconstruct
from .textdiff import diff_parts, markup_dependencies
from .ordering import stable_backbone, move_groups, presentation_scores, choose_presentation, display_order, group_location


def align_passages(texts, orientation, settings, mode, timings, segmentation, adaptive, markdown_tables):
    sides=list(texts)
    split={s:segment_text(t, segmentation, markdown_tables=markdown_tables) for s,t in texts.items()}
    segments={s:pair[1] for s,pair in split.items()}
    if adaptive:
        segments = split_interruptions(segments)
    clusters,owner,links,rejected=cluster_sources(texts,segments,orientation,settings,mode,timings)
    start = perf_counter()
    pid_by_cluster={c:f"P{i:03}" for i,c in enumerate(clusters,1)}
    ids=counter()
    prefix=diff_parts({s:split[s][0] for s in sides},sides,ids)
    passages=[]
    weights={}
    dependencies=[]
    presence=[]
    orders={s:[] for s in sides}
    accepted = defaultdict(list)
    for link in links:
        cluster = owner[link.a, link.candidate.a[0]]
        if link.nodes <= cluster:
            accepted[cluster].append(link)
    for cluster in clusters:
        pid=pid_by_cluster[cluster]
        spans=intervals(cluster,orientation)
        present=[s for s in sides if spans[s]]
        readings={s:group_text(segments[s],spans[s]) for s in present}
        parts=diff_parts(readings,sides,ids)
        scores=pair_scores(spans,segments)
        score=aggregate(scores,mode)
        notes=[]
        if any(segments[s][i].table == () for s in present for i in spans[s]):
            notes.append("Table identity uncertain: check row correspondence")
        valid_links=accepted[cluster]
        for link in valid_links:
            notes.extend(link.notes)
        if score is not None:
            for (a,b),v in scores.items():
                if v<settings.min_similarity:
                    notes.append(f"Mean accepted weak pair {a}/{b}: {v:.3f} below minimum {settings.min_similarity:.3f}")
                elif v<settings.review_similarity:
                    notes.append(f"Pair {a}/{b}: similarity {v:.3f} below review threshold {settings.review_similarity:.3f}")
        for s in present:
            orders[s].append((spans[s][0],pid))
        if len(present)>1:
            # Positive integer proportional to average length, neutral to coverage.
            weights[pid]=max(1,round(12*sum(len(normalized(t)) for t in readings.values())/len(present)))
        if 1<len(present)<len(sides):
            presence.append({"id":None,"passage":pid,**{s:"present" if s in present else "absent" for s in sides}})
        passages.append({"pid":pid,"lines":{s:physical_range(segments[s],spans[s]) for s in sides},
            "line_counts":{s:sum(bool(line.strip()) for line in PHYSICAL_LINES.findall(readings.get(s, ""))) for s in sides},"similarity":round(score,6) if score is not None else None,
            "weight":round(sum(l.candidate.weight for l in valid_links),3) if valid_links else None,
            "review":list(dict.fromkeys(notes)),"parts":parts})
        dependencies.extend({"passage":pid,"ids":list(pair)} for pair in markup_dependencies(parts,present))
    order={s:[p for _,p in sorted(v)] for s,v in orders.items()}
    middle = perf_counter()
    backbone,demoted=stable_backbone(order,weights,orientation)
    if timings is not None:
        timings.update(passages=middle-start, backbone=perf_counter()-middle)
    bypid={p["pid"]:p for p in passages}
    for p in demoted:
        bypid[p]["review"].append("Order ambiguity: cyclic stable precedence; excluded from alignment anchors")
    rejected_links=[]
    for link,reason in rejected:
        pids=sorted({pid_by_cluster[owner[n]] for n in link.nodes})
        c=link.candidate
        rejected_links.append({"passages":pids,"sources":[link.a,link.b],
            "ranges":[physical_range(segments[link.a],c.a),physical_range(segments[link.b],c.b)],
            "similarity":round(c.similarity,6),"weight":round(c.weight,3),"reason":reason})
    return {"schema":SCHEMA_VERSION,"canonical_side":orientation[0],
            "sources":{s:digest(texts[s]) for s in sides},"settings":dict(vars(settings)),
            "prefix":prefix,"passages":passages,"order":order,"backbone":backbone,
            "presence":presence,"moves":[],"dependencies":dependencies,"rejected_links":rejected_links}


def number_changes(model,grouped):
    occurrences=[]
    repeated=defaultdict(list)
    for parts in part_lists(model):
        for i,part in enumerate(parts):
            if isinstance(part,str):
                continue
            key=None
            if grouped and 0<i<len(parts)-1 and isinstance(parts[i-1],str) and parts[i-1] and isinstance(parts[i+1],str) and parts[i+1]:
                key=tuple(part[s] for s in model["sources"])+(parts[i-1][-1],parts[i+1][0])
                repeated[key].append(part)
            occurrences.append((part,key))
    ids=counter()
    remap={}
    group_ids={}
    groups={}
    keyed={id(part):key for part,key in occurrences}
    presence={r["passage"]:r for r in model["presence"]}
    def number_parts(parts):
        for part in parts:
            if isinstance(part,str):
                continue
            key=keyed[id(part)]
            old=part["id"]
            if key is not None and len(repeated[key])>1:
                if key not in group_ids:
                    group_ids[key]=str(next(ids))
                    groups[group_ids[key]]=[]
                group=group_ids[key]
                new=f"{group}.{len(groups[group])+1}"
                groups[group].append(new)
            else: new=str(next(ids))
            remap[old]=new
            part["id"]=new
    number_parts(model["prefix"])
    for p in model["passages"]:
        if p["pid"] in presence:
            presence[p["pid"]]["id"]=str(next(ids))
        number_parts(p["parts"])
    for dep in model["dependencies"]:
        dep["ids"]=[remap[i] for i in dep["ids"]]
    model["groups"]=groups
    for record in model["moves"]:
        record["id"]=str(next(ids))


def compare(*inputs: str, settings: Settings=Settings(), presentation_order="auto",
            group_repeated=False, cluster_similarity_mode="min", timings=None, segmentation="line", adaptive=False,
            markdown_tables=False):
    """Compare two to four independent source texts. Labels follow argument order."""
    if not 2<=len(inputs)<=4:
        raise ValueError("Supply two to four sources")
    texts=dict(zip(SIDES,inputs))
    orientation=sorted(texts,key=lambda s:texts[s].encode("utf-8"))
    model=align_passages(texts,orientation,settings,cluster_similarity_mode,timings,segmentation,adaptive,markdown_tables)
    if markdown_tables:
        model["settings"]["markdown_tables"] = True
    if adaptive:
        model["settings"]["adaptive"] = True
    if segmentation != "line":
        model["settings"]["segmentation"] = segmentation
    start = perf_counter()
    groups=move_groups(model)
    scores=presentation_scores(model,groups)
    side=choose_presentation(model,scores,presentation_order,orientation)
    display,unresolved=display_order(model,side)
    mapping={old:f"P{i:03}" for i,old in enumerate(display,1)}
    lookup={p["pid"]:p for p in model["passages"]}
    for p in unresolved:
        lookup[p]["review"].append("Presentation placement not unanimous; appended for display")
    model["passages"]=[lookup[p] for p in display]
    for p in model["passages"]:
        p["pid"]=mapping[p["pid"]]
    model["order"]={s:[mapping[p] for p in order] for s,order in model["order"].items()}
    model["backbone"]=[mapping[p] for p in model["backbone"]]
    for record in model["dependencies"]+model["presence"]:
        record["passage"]=mapping[record["passage"]]
    for key in ("dependencies","presence"):
        model[key].sort(key=lambda r:r["passage"])
    for r in model["rejected_links"]:
        r["passages"]=sorted(mapping[p] for p in r["passages"])
    groups=sorted(([mapping[p] for p in g] for g in groups),key=lambda g:g[0])
    model["moves"]=[{"id":None,"passages":g,**{s:group_location(model["order"][s],g,model["backbone"]) for s in texts}} for g in groups]
    model.update(presentation_side=side,presentation_scores=scores)
    model["settings"].update(presentation_order=presentation_order,group_repeated=group_repeated,cluster_similarity_mode=cluster_similarity_mode)
    number_changes(model,group_repeated)
    if adaptive:
        from .model import character_spans
        spans = character_spans(model, fragments_only=True)
        if any(spans.values()):
            model.update(schema=FRAGMENT_SCHEMA, spans=spans)
    if timings is not None:
        timings["presentation"] = perf_counter()-start
    for s,t in texts.items():
        assert reconstruct(model,s)==t
    return model
