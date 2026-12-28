"""Stable backbone, moved groups, presentation and merged precedence."""
from __future__ import annotations

from itertools import combinations

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from .matching import normalized
from .model import read_parts


def maximum_weight_backbone(order_a: list[str], order_b: list[str],
                            weights: dict[str, int]) -> list[str]:
    """O(n²) maximum-weight increasing subsequence, with deterministic ties."""
    position = {p: i for i, p in enumerate(order_b)}
    common = [p for p in order_a if p in position]
    scores: list[int] = []
    chains: list[tuple[str, ...]] = []
    for i, p in enumerate(common):
        best = max((scores[j] for j in range(i) if position[common[j]] < position[p]), default=0)
        # Only materialize chains for tied best predecessors.
        chain = min((chains[j] + (p,) for j in range(i)
                     if scores[j] == best and position[common[j]] < position[p]), default=(p,))
        scores.append(best + weights[p])
        chains.append(chain)
    return list(min(zip(scores, chains), key=lambda x: (-x[0], x[1]))[1]) if common else []


def reachable(graph: dict[str, set[str]], start: str, goal: str) -> bool:
    pending, seen = [start], set()
    while pending:
        p = pending.pop()
        if p == goal:
            return True
        if p not in seen:
            seen.add(p)
            pending.extend(graph[p] - seen)
    return False


def positions(orders):
    return {s:{p:i for i,p in enumerate(order)} for s,order in orders.items()}


def observed(pos,p,q):
    return {s:(p,q) if mapping[p]<mapping[q] else (q,p)
            for s,mapping in pos.items() if p in mapping and q in mapping}


def conflict_pairs(orders):
    pos=positions(orders)
    ids=sorted(set().union(*map(set,orders.values())))
    return [(p,q) for p,q in combinations(ids,2) if len(set(observed(pos,p,q).values()))>1]


def topo(graph):
    incoming=dict.fromkeys(graph,0)
    for targets in graph.values():
        for q in targets:
            incoming[q]+=1
    order=[]
    while incoming:
        ready=[p for p,v in incoming.items() if v==0]
        if not ready:
            break
        p=min(ready)
        order.append(p)
        del incoming[p]
        for q in graph[p]:
            incoming[q]-=1
    return order,set(incoming)


def stable_graph(orders, stable):
    graph={p:set() for p in stable}
    for order in orders.values():
        chain=[p for p in order if p in stable]
        for p,q in zip(chain,chain[1:]):
            graph[p].add(q)
    return graph


def stable_backbone(orders, weights, orientation):
    """Maximum-weight independent set in the inversion graph; remove cycle anchors.

    Single-source passages cannot be alignment anchors. For two inputs use the
    equivalent weighted-subsequence algorithm, with the original lexical tie.
    """
    if len(orders)==2:
        a,b=orientation
        return maximum_weight_backbone(orders[a],orders[b],weights), []
    conflicts=conflict_pairs(orders)
    ids=sorted(weights)
    if not ids:
        return [],[]
    if conflicts:
        location={p:i for i,p in enumerate(ids)}
        rows=[]
        cols=[]
        for i,(p,q) in enumerate(conflicts):
            rows.extend([i,i])
            cols.extend([location[p],location[q]])
        matrix=coo_matrix((np.ones(len(rows)),(rows,cols)),shape=(len(conflicts),len(ids))).tocsc()
        # integer weights, bounded tie term; input independent IDs
        objective=np.array([weights[p] for p in ids],float)+0.49*(len(ids)-np.arange(len(ids)))/(len(ids)**2)
        r=milp(-objective,integrality=np.ones(len(ids)),bounds=Bounds(0,1),
               constraints=LinearConstraint(matrix,0,1),options={"mip_rel_gap":0.0})
        if not r.success or r.x is None:
            raise RuntimeError(f"Backbone optimizer failed: {r.message}")
        stable={p for p,x in zip(ids,r.x) if x>0.5}
    else: stable=set(ids)
    demoted=[]
    while True:
        graph=stable_graph(orders,stable)
        sequence,remaining=topo(graph)
        if not remaining:
            return sequence,demoted
        cyclic=[p for p in remaining if any(reachable(graph,q,p) for q in graph[p])]
        p=min(cyclic,key=lambda p:(weights[p],p))
        stable.remove(p)
        demoted.append(p)


def move_groups(model):
    """Group inverted off-backbone passages adjacent in all containing sources."""
    order=model["order"]
    pos=positions(order)
    if len(order) == 2:
        # Positive weights imply every excluded common passage crosses an anchor.
        left, right = order.values()
        conflict_nodes = set(left).intersection(right)
    else:
        conflict_nodes = {p for pair in conflict_pairs(order) for p in pair}
    moved=conflict_nodes-set(model["backbone"])
    groups=[]
    while moved:
        p=min(moved)
        support=[s for s in order if p in pos[s]]
        def neighbor(pid,offset):
            ns=[]
            for s in support:
                i=pos[s][pid]+offset
                if not 0<=i<len(order[s]):
                    return None
                ns.append(order[s][i])
            q=ns[0]
            if len(set(ns))!=1 or q not in moved or q==pid:
                return None
            if [s for s in order if q in pos[s]]!=support:
                return None
            return q
        while (q:=neighbor(p,-1)) is not None:
            p=q
        group=[p]
        while (q:=neighbor(group[-1],1)) is not None:
            group.append(q)
        moved.difference_update(group)
        groups.append(group)
    return groups


def presentation_scores(model,groups):
    weights={}
    for p in model["passages"]:
        lengths=[len(normalized(read_parts(p["parts"],lambda _:s))) for s in model["sources"] if p["lines"][s] is not None]
        # Same multiplier for each source count. Full-support 2-way scores unchanged.
        weights[p["pid"]]=sum(lengths)*len(model["sources"])/len(lengths)
    pos=positions(model["order"])
    scores=dict.fromkeys(model["sources"],0.0)
    for group in groups:
        weight=sum(weights[p] for p in group)
        for anchor in model["backbone"]:
            orders=observed(pos,group[0],anchor)
            if len(set(orders.values()))<2:
                continue
            for s,(p,q) in orders.items():
                scores[s]+=max(0,weights[anchor]-weight if p==group[0] else weight-weights[anchor])
    return {s:round(v,6) for s,v in scores.items()}


def choose_presentation(model,scores,mode,orientation):
    if mode in model["sources"]:
        return mode
    if mode=="lexical":
        return orientation[0]
    if mode!="auto":
        raise ValueError("Invalid presentation source")
    return max(orientation,key=scores.__getitem__)


def display_order(model,side):
    """Insert absent passages at unanimous adjacent stable anchors; else append."""
    display=list(model["order"][side])
    stable=set(model["backbone"])
    base_chain=[p for p in display if p in stable]
    missing=[p["pid"] for p in model["passages"] if p["pid"] not in display]
    unresolved=[]
    for p in missing:
        brackets=[]
        for order in model["order"].values():
            if p not in order:
                continue
            i=order.index(p)
            a=next((x for x in reversed(order[:i]) if x in stable),None)
            b=next((x for x in order[i+1:] if x in stable),None)
            brackets.append((a,b))
        if brackets and len(set(brackets))==1:
            a,b=brackets[0]
            if a in base_chain and b in base_chain and base_chain.index(b)==base_chain.index(a)+1:
                display.insert(display.index(b),p)
                continue
        display.append(p)
        if len(set(brackets))>1:
            unresolved.append(p)
    return display,unresolved


def group_location(order, group, backbone):
    if group[0] not in order:
        return None
    start,end=order.index(group[0]),order.index(group[-1])
    stable=set(backbone)
    before=next((p for p in reversed(order[:start]) if p in stable),"START")
    after=next((p for p in order[end+1:] if p in stable),"END")
    return f"{before} < {'+'.join(group)} < {after}; positions {start+1}-{end+1}/{len(order)}"


def merge_order(model,active,picks):
    pos=positions(model["order"])
    moved={p:m["id"] for m in model["moves"] for p in m["passages"]}
    graph={p:set() for p in active}
    warnings=[]
    edges=[]
    for p,q in combinations(sorted(active),2):
        orders=observed(pos,p,q)
        distinct=set(orders.values())
        if not distinct:
            continue
        if len(distinct)==1:
            edge=next(iter(distinct))
            edges.append((0 if len(orders)>1 else 2,*edge,"shared order" if len(orders)>1 else "single-source placement"))
        else:
            votes=[(moved[r],picks[moved[r]]) for r in (p,q) if r in moved and moved[r] in picks]
            chosen={orders[s] for _,s in votes if s in orders}
            desc=", ".join(f"change {i}={s}" for i,s in votes)
            if len(chosen)!=1:
                warnings.append(f"{'Contradictory move choices' if chosen else 'Unresolved move placement'} for {p}, {q} ({desc}); canonical ID fallback.")
                edge=(p,q)
            else: edge=chosen.pop()
            edges.append((1,*edge,desc))
    for _,p,q,reason in sorted(edges):
        if reachable(graph,q,p):
            warnings.append(f"Ordering cycle: dropped {p} before {q} ({reason}) because {q} already precedes {p}.")
        else: graph[p].add(q)
    for p,q in combinations(sorted(active),2):
        if not observed(pos,p,q) and not reachable(graph,p,q) and not reachable(graph,q,p):
            warnings.append(f"Placement ambiguous for {p}, {q}; canonical tie-breaking used where necessary.")
    return topo(graph)[0],warnings
