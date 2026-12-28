"""Offline, HTML/CSS side-by-side source view with optional responsive JS."""
from __future__ import annotations

from html import escape
from itertools import groupby
from math import atan2, degrees, hypot
import unicodedata

from .model import presentation_source, source_labels

WIDTH = 64
ROW_EM = 1.4
GUTTER_EM = 8.0


def cells(char: str) -> int:
    if unicodedata.combining(char) or unicodedata.category(char) in {"Cf", "Mn", "Me"}:
        return 0
    return 2 if unicodedata.east_asian_width(char) in {"W", "F"} else 1


def display_lines(parts: list, side: str, width: int = WIDTH) -> list[list[tuple[str, str | None]]]:
    """Wrap marked text into deterministic monospace display rows.

    Only the visual representation changes: changed whitespace is made visible,
    and empty choices use ∅. Original text remains in the reversible model.
    """
    stream = []
    for part in parts:
        if isinstance(part, str):
            stream.extend((c, None) for c in part)
        elif part[side]:
            stream.extend((c, str(part["id"])) for c in part[side])
        else:
            stream.append(("∅", str(part["id"])))
    lines, line, col = [], [], 0

    def append(char, cid):
        nonlocal col, line
        w = cells(char)
        if col and col + w > width:
            lines.append(line)
            line, col = [], 0
        line.append((char, cid))
        col += w

    i = 0
    while i < len(stream):
        c, cid = stream[i]
        if c in ("\r", "\n"):
            is_crlf = c == "\r" and i + 1 < len(stream) and stream[i + 1][0] == "\n"
            if cid is not None:
                append("␍" if c == "\r" else "↵", cid)
            if is_crlf:
                i += 1
                if stream[i][1] is not None:
                    append("↵", stream[i][1])
            lines.append(line)
            line, col = [], 0
        elif c == "\t":
            count = 4 - col % 4
            if cid is not None:
                append("⇥", cid)
                count -= 1
            for _ in range(count):
                append(" ", cid)
        elif c == " " and cid is not None:
            append("·", cid)
        elif ord(c) < 32 or ord(c) == 127:
            append("�", cid)
        else:
            append(c, cid)
        i += 1
    if line or not lines:
        lines.append(line)
    return lines


def line_html(line, variants, side, neighbors):
    chunks=[]
    for cid,group in groupby(line,key=lambda x:x[1]):
        text=escape("".join(c for c,_ in group))
        if cid is not None:
            v=variants[cid]
            note="; ".join(f"{s}: {v[s]!r}" for s in v if s!="id")
            differs=[s for s in neighbors if v.get(s)!=v[side]]
            cls="" if differs else ' class="same-neighbors"'
            chunks.append(f'<mark{cls} data-change="{escape(cid)}" title="{escape(f"Change {cid}; adjacent differences: {chr(44).join(differs) or chr(8212)}; {note}",quote=True)}">{text}</mark>')
        else: chunks.append(text)
    return '<div class="line">'+"".join(chunks)+'</div>'


def range_text(span):
    if not span:
        return "—"
    return str(span[0]) if span[0]==span[1] else f"{span[0]}–{span[1]}"


def column_sequence(model,columns=None):
    sides = source_labels(model)
    columns=columns or ("ABCA" if len(sides)==3 else "".join(sides))
    if len(columns)<2 or any(s not in sides for s in columns):
        raise ValueError("--html-columns must name at least two available source columns")
    return columns


def aligned_layout(orders, heights, backbone):
    """Align anchor starts via spacers. All units are wrapped text rows."""
    cursor=dict.fromkeys(orders,0)
    y=dict.fromkeys(orders,0)
    starts={}
    spaces={}
    def consume(side):
        pid=orders[side][cursor[side]]
        starts[side,pid]=y[side]
        y[side]+=heights[side,pid]
        cursor[side]+=1
    for anchor in backbone:
        present=[s for s,order in orders.items() if anchor in order]
        if not present:
            continue
        for s in present:
            while orders[s][cursor[s]]!=anchor:
                consume(s)
        start=max(y[s] for s in present)
        for s in present:
            spaces[s,anchor]=start-y[s]
            y[s]=start
            consume(s)
    for s,order in orders.items():
        while cursor[s]<len(order):
            consume(s)
    return starts,spaces


def render_html(model, *, javascript=True, columns=None):
    presentation = presentation_source(model)
    columns=column_sequence(model,columns)
    records={p["pid"]:p for p in model["passages"]}
    moves={p:m["id"] for m in model["moves"] for p in m["passages"]}
    gates={r["passage"]:r["id"] for r in model["presence"]}
    items={}
    heights={}
    orders={}
    for s in dict.fromkeys(columns):
        prefix=model["prefix"]
        order=(["PREFIX"] if any(p if isinstance(p,str) else p[s] for p in prefix) else [])+model["order"][s]
        orders[s]=order
        for pid in order:
            parts=prefix if pid=="PREFIX" else records[pid]["parts"]
            lines=display_lines(parts,s)
            items[s,pid]=(parts,lines)
            heights[s,pid]=len(lines)+2
    starts,spaces=aligned_layout(orders,heights,model["backbone"])
    panes=[]
    labels=[]
    for index,s in enumerate(columns):
        if index:
            labels.append('<span class="gutter-label">↔</span>')
        name = model.get('source_names', {}).get(s, '')
        labels.append(f'<b title="{escape(name, quote=True)}">Version {s}{": " + escape(name) if name else ""}</b>')
        neighbors=columns[max(0,index-1):index]+columns[index+1:index+2]
        blocks=[]
        for pid in orders[s]:
            escaped_pid = escape(pid, quote=True)
            parts,lines=items[s,pid]
            variants={p["id"]:p for p in parts if isinstance(p,dict)}
            rec=records.get(pid)
            review=list(rec["review"]) if rec else []
            review.extend(f"Rejected link {r['sources']}: {r['reason']}" for r in model["rejected_links"] if pid in r["passages"])
            count=sum(pid in model["order"][t] for t in model["sources"]) if rec else sum(pid in o for o in orders.values())
            status="moved" if pid in moves else "only" if count==1 else "matched"
            meta=f"{pid} · lines {range_text(rec['lines'][s] if rec else None)}"
            if rec and model.get("schema") == 4 and pid in model["spans"][s]:
                start, end = model["spans"][s][pid]
                meta += f" · chars [{start}, {end})"
            if pid in gates:
                meta+=f" · presence {gates[pid]}"
            if pid in moves:
                meta+=f" · move {moves[pid]}"
            if variants:
                meta+=" · changes "+", ".join(variants)
            if review:
                meta+=" · REVIEW"
            title=escape(meta+("; "+"; ".join(review) if review else ""),quote=True)
            label=escape(meta)
            links=[]
            for j in (index-1,index+1):
                if 0<=j<len(columns) and pid in orders[columns[j]]:
                    links.append(f'<a href="#c{j}-{escaped_pid}" title="Correspondence in {columns[j]}">{"←" if j<index else "→"}</a>')
            if pid in model["backbone"]:
                blocks.append(f'<div class="spacer" data-anchor="{escaped_pid}" style="height:{spaces.get((s,pid),0)*ROW_EM:.4f}em" aria-hidden="true"></div>')
            blocks.append(f'<section class="block {status}" id="c{index}-{escaped_pid}" data-pid="{escaped_pid}" style="height:{heights[s,pid]*ROW_EM:.4f}em">'
                          f'<div class="block-head" title="{title}">{" ".join(links)} {label}</div>'
                          +"".join(line_html(line,variants,s,neighbors) for line in lines)+"</section>")
        if index:
            prev=columns[index-1]
            connectors=[]
            for pid in orders[prev]:
                escaped_pid = escape(pid, quote=True)
                if pid not in orders[s]:
                    continue
                a=(starts[prev,pid]+0.5)*ROW_EM
                b=(starts[s,pid]+0.5)*ROW_EM
                length,angle=hypot(GUTTER_EM,b-a),degrees(atan2(b-a,GUTTER_EM))
                status="moved" if pid in moves else "matched"
                connectors.append(f'<a href="#c{index}-{escaped_pid}" data-left="c{index-1}-{escaped_pid}" data-right="c{index}-{escaped_pid}" '
                    f'aria-label="{prev}/{s} correspondence {escaped_pid}" class="connector {status}" '
                    f'style="top:{a:.4f}em;width:{length:.4f}em;transform:rotate({angle:.6f}deg)"></a>')
            panes.append('<div class="gutter" aria-label="Passage correspondences">'+"".join(connectors)+'</div>')
        panes.append(f'<div class="pane" aria-label="Version {s}">'+"".join(blocks)+'</div>')
    script=SCRIPT if javascript else ""
    controls='<button id="fit" hidden type="button" aria-pressed="false">Fit width</button>' if javascript else ""
    backbone = escape(" ".join(model["backbone"]), quote=True)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>pycomerge comparison</title><style>{CSS}</style></head>
<body><main><h1>pycomerge comparison</h1>
<p class="summary">Original reading order · presentation source {escape(presentation)} · {columns}<br>
<span class="sample change">changed text</span> · <span class="sample relocated">moved</span> ·
<span class="sample one">one-sided</span> · ∅ empty, · changed space, ↵ changed newline, ⇥ tab, ␍ CR. Arrows link adjacent counterparts.</p>
{controls}
<div class="viewport" style="--column-count:{len(columns)}"><div class="labels">{''.join(labels)}</div>
<div class="comparison" data-backbone="{backbone}">{''.join(panes)}</div></div>
</main>{script}</body></html>"""


CSS="""
:root {color-scheme:light dark; --fg:light-dark(#202934,#e8ebee); --bg:light-dark(#fff,#151a21);
--soft:light-dark(#f0f3f6,#252e38); --border:light-dark(#bac4d0,#485463);
--mark:light-dark(#ffe398,#684805); --move:light-dark(#1d6ec0,#84b7f4); --only:light-dark(#e2d9f4,#41335f);}
* {box-sizing:border-box} body {margin:0;background:var(--bg);color:var(--fg);font:14px system-ui,sans-serif}
main {padding:16px} h1 {font-size:1.35rem;margin:0 0 .4rem} .summary {margin:.3rem 0 1rem;line-height:1.5}
.sample {padding:.1em .3em;border-radius:3px}.change,mark {background:var(--mark);color:var(--fg)}
mark.same-neighbors {background:transparent;color:inherit;border-bottom:1px dotted currentColor}
.relocated {color:var(--move);border-bottom:2px solid var(--move)}.one {background:var(--only)}
.viewport {overflow:auto;padding-bottom:1em;font-family:ui-monospace,"DejaVu Sans Mono",monospace;font-size:13px}
.comparison,.labels {display:flex;align-items:flex-start;width:max-content}
.labels {background:var(--soft);position:sticky;top:0;z-index:2;line-height:2em}
.pane,.labels b {width:calc(64ch + 1.6em);flex:none;padding:0 .6em;min-width:0}
.labels b {white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.gutter-label,.gutter {width:8em;flex:none}.gutter-label{text-align:center}.gutter {position:relative;align-self:stretch}
.block {overflow:hidden;position:relative;line-height:1.4em;scroll-margin-top:2.5em}
.block-head {height:1.4em;line-height:1.4em;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;
font-weight:600;background:var(--soft);padding:0 .15em;border-left:3px solid var(--border)}
.block.moved .block-head {border-left-color:var(--move);color:var(--move)}
.block.only .block-head {background:var(--only)}.block:target {outline:2px solid var(--move);outline-offset:-2px}
.block a {color:inherit;text-decoration:underline;text-underline-offset:2px}
.line {height:1.4em;min-height:1.4em;white-space:pre;line-height:1.4em;padding:0 .15em;font-variant-ligatures:none}
mark {border-bottom:1px solid currentColor}.connector {position:absolute;height:2px;left:0;transform-origin:0 50%;
background:var(--border);opacity:.85;display:block}.connector.moved {background:var(--move)}
.connector:hover,.connector:focus {height:4px;opacity:1}.connector:focus {outline:2px solid var(--move)}
button {font:inherit;margin:0 0 .7em;padding:.35em .7em}
.fit .comparison,.fit .labels {width:100%;min-width:calc(var(--column-count)*30ch + (var(--column-count) - 1)*8em)}
.fit .pane,.fit .labels b {width:calc((100% - (var(--column-count) - 1)*8em)/var(--column-count))}
.fit .block {height:auto!important;min-height:2.8em;padding-bottom:1.4em}
.fit .line {white-space:pre-wrap;overflow-wrap:anywhere;height:auto}
"""

SCRIPT="""
<script>
(() => {
 const button=document.getElementById('fit'), viewport=document.querySelector('.viewport');
 const comparison=document.querySelector('.comparison');
 if(!button||!viewport||!comparison)return;
 button.hidden=false;
 function redraw(){
   const spaces=[...comparison.querySelectorAll('.spacer')];
   for(const sp of spaces) sp.style.height='0px';
   for(const anchor of comparison.dataset.backbone.split(' ').filter(Boolean)){
     const group=spaces.filter(sp=>sp.dataset.anchor===anchor);
     if(!group.length)continue;
     const tops=group.map(sp=>sp.getBoundingClientRect().top);
     const target=Math.max(...tops);
     group.forEach((sp,i)=>sp.style.height=(target-tops[i])+'px');
   }
   for(const gutter of comparison.querySelectorAll('.gutter')){
     const g=gutter.getBoundingClientRect();
     for(const line of gutter.querySelectorAll('[data-left]')){
       const a=document.getElementById(line.dataset.left),b=document.getElementById(line.dataset.right);
       if(!a||!b)continue;
       const row=parseFloat(getComputedStyle(a).lineHeight);
       const y1=a.getBoundingClientRect().top-g.top+row/2;
       const y2=b.getBoundingClientRect().top-g.top+row/2;
       const dx=g.width,dy=y2-y1;
       line.style.top=y1+'px';line.style.width=Math.hypot(dx,dy)+'px';
       line.style.transform='rotate('+Math.atan2(dy,dx)+'rad)';
     }
   }
 }
 button.addEventListener('click',()=>{
   const fit=viewport.classList.toggle('fit');
   button.setAttribute('aria-pressed',String(fit));button.textContent=fit?'Fixed width':'Fit width';
   requestAnimationFrame(redraw);
 });
 window.addEventListener('resize',()=>requestAnimationFrame(redraw));
 if(document.fonts)document.fonts.ready.then(redraw);
 requestAnimationFrame(redraw);
})();
</script>
"""
