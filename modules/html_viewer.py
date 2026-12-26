"""Offline, HTML/CSS side-by-side source view with optional responsive JS."""
from __future__ import annotations

from html import escape
from itertools import groupby
from math import atan2, degrees, hypot
import unicodedata

from .model import presentation_source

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


def line_html(line):
    chunks = []
    for cid, group in groupby(line, key=lambda x: x[1]):
        text = escape("".join(c for c, _ in group))
        if cid is not None:
            escaped_id = escape(cid, quote=True)
            chunks.append(f'<mark data-change="{escaped_id}" title="Change {escaped_id}">{text}</mark>')
        else:
            chunks.append(text)
    return '<div class="line">' + "".join(chunks) + '</div>'


def range_text(span):
    if not span:
        return "—"
    return str(span[0]) if span[0] == span[1] else f"{span[0]}–{span[1]}"


def render_html(model: dict, *, javascript: bool = True) -> str:
    """Standalone HTML, with fixed-layout CSS connectors even without scripts."""
    presentation = presentation_source(model)
    records = {p["pid"]: p for p in model["passages"]}
    move_ids = {p: str(m["id"]) for m in model["moves"]
                for p in m["passages"]}
    positions = {}
    panes = []
    prefix = model["prefix"]
    both_prefix = [s for s in ("A", "B") if any(
        p if isinstance(p, str) else p[s] for p in prefix)]
    for side in ("A", "B"):
        other = "B" if side == "A" else "A"
        order = model["order"][side]
        y = 0.0
        sections = []
        items = [("PREFIX", prefix, None, side in both_prefix and other in both_prefix, [])] if side in both_prefix else []
        items += [(p, records[p]["parts"], records[p]["lines"][side],
                   p in model["order"][other], records[p]["review"]) for p in order]
        for pid, parts, span, matched, review in items:
            lines = display_lines(parts, side)
            height = (len(lines) + 2) * ROW_EM
            positions[(side, pid)] = y + ROW_EM + len(lines) * ROW_EM / 2
            y += height
            status = "moved" if pid in move_ids else "matched" if matched else "only"
            ids = [str(p["id"]) for p in parts if isinstance(p, dict)]
            meta = f"{pid} · lines {range_text(span)}"
            if pid in move_ids:
                meta += f" · move {move_ids[pid]}"
            if ids:
                meta += " · changes " + ", ".join(ids)
            if review:
                meta += " · REVIEW"
            title = escape(meta + ("; " + "; ".join(review) if review else ""), quote=True)
            label = escape(meta)
            if matched:
                label = f'<a href="#{other}-{escape(pid)}">{label}</a>'
            sections.append(
                f'<section class="block {status}" id="{side}-{escape(pid)}" '
                f'style="height:{height:.4f}em" data-pid="{escape(pid)}">'
                f'<div class="block-head" title="{title}">{label}</div>'
                + "".join(map(line_html, lines)) + '</section>'
            )
        panes.append(f'<div class="pane" aria-label="Version {side}">{"".join(sections)}</div>')
    connectors = []
    for p in ["PREFIX", *model["order"]["A"]]:
        if ("A", p) not in positions or ("B", p) not in positions:
            continue
        a, b = positions[("A", p)], positions[("B", p)]
        length, angle = hypot(GUTTER_EM, b - a), degrees(atan2(b - a, GUTTER_EM))
        status = "moved" if p in move_ids else "matched"
        connectors.append(f'<a href="#B-{escape(p)}" data-link="{escape(p)}" '
                          f'aria-label="Correspondence {escape(p)}" class="connector {status}" '
                          f'style="top:{a:.4f}em;width:{length:.4f}em;transform:rotate({angle:.6f}deg)"></a>')
    script = SCRIPT if javascript else ""
    controls = '<button id="fit" hidden type="button" aria-pressed="false">Fit width</button>' if javascript else ""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>pycomerge comparison</title><style>{CSS}</style></head>
<body><main><h1>pycomerge comparison</h1>
<p class="summary">Original order on each side · presentation source {escape(presentation)} ·
<span class="sample change">changed text</span> · <span class="sample relocated">moved</span> ·
<span class="sample one">one-sided</span> · ∅ empty, · changed space, ↵ changed newline, ⇥ tab, ␍ CR. Select a passage ID to jump to its counterpart.</p>
{controls}
<div class="viewport"><div class="labels"><b>Version A</b><span></span><b>Version B</b></div>
<div class="comparison">{panes[0]}<div class="gutter" aria-label="Passage correspondences">{"".join(connectors)}</div>{panes[1]}</div></div>
</main>{script}</body></html>"""


CSS = """
:root {color-scheme:light dark; --fg:light-dark(#202934,#e8ebee); --bg:light-dark(#fff,#151a21);
--soft:light-dark(#f0f3f6,#252e38); --border:light-dark(#bac4d0,#485463);
--mark:light-dark(#ffe398,#684805); --move:light-dark(#1d6ec0,#84b7f4);
--only:light-dark(#e2d9f4,#41335f);}
* {box-sizing:border-box} body {margin:0;background:var(--bg);color:var(--fg);font:14px system-ui,sans-serif}
main {padding:16px} h1 {font-size:1.35rem;margin:0 0 .4rem} .summary {margin:.3rem 0 1rem;line-height:1.5}
.sample {padding:.1em .3em;border-radius:3px}.change,mark {background:var(--mark);color:var(--fg)}
.relocated {color:var(--move);border-bottom:2px solid var(--move)}.one {background:var(--only)}
.viewport {overflow:auto;padding-bottom:1em;font-family:ui-monospace,"DejaVu Sans Mono",monospace;font-size:13px}
.comparison,.labels {display:flex;align-items:flex-start;width:max-content}
.labels {background:var(--soft);position:sticky;top:0;z-index:2;line-height:2em}
.pane,.labels b {width:calc(64ch + 1.6em);flex:none;padding:0 .6em;min-width:0}
.labels span,.gutter {width:8em;flex:none}.gutter {position:relative;align-self:stretch}
.block {overflow:hidden;position:relative;line-height:1.4em;scroll-margin-top:2.5em}
.block-head {height:1.4em;line-height:1.4em;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;
font-weight:600;background:var(--soft);padding:0 .15em;border-left:3px solid var(--border)}
.block.moved .block-head {border-left-color:var(--move);color:var(--move)}
.block.only .block-head {background:var(--only)}.block:target {outline:2px solid var(--move);outline-offset:-2px}
.block a {color:inherit;text-decoration:underline;text-underline-offset:2px}
.line {height:1.4em;min-height:1.4em;white-space:pre;line-height:1.4em;padding:0 .15em;font-variant-ligatures:none}
mark {border-bottom:1px solid currentColor}.connector {position:absolute;height:2px;left:0;transform-origin:0 50%;
background:var(--border);opacity:.85;display:block}.connector.moved {background:var(--move);height:2px}
.connector:hover,.connector:focus {height:4px;opacity:1}.connector:focus {outline:2px solid var(--move)}
button {font:inherit;margin:0 0 .7em;padding:.35em .7em}
.fit .comparison,.fit .labels {width:100%;min-width:580px}
.fit .pane,.fit .labels b {width:calc((100% - 8em)/2)}
.fit .block {height:auto!important;min-height:2.8em;padding-bottom:1.4em}
.fit .line {white-space:pre-wrap;overflow-wrap:anywhere;height:auto}
"""

SCRIPT = """
<script>
(() => {
 const button=document.getElementById('fit'), viewport=document.querySelector('.viewport');
 const gutter=document.querySelector('.gutter');
 if (!button || !viewport || !gutter) return;
 button.hidden=false;
 function redraw(){
   const g=gutter.getBoundingClientRect();
   for(const line of gutter.querySelectorAll('[data-link]')){
     const id=line.dataset.link;
     const a=document.getElementById('A-'+id), b=document.getElementById('B-'+id);
     if(!a||!b)continue;
     const ra=a.getBoundingClientRect(), rb=b.getBoundingClientRect();
     const row=parseFloat(getComputedStyle(a).lineHeight);
     const y1=ra.top-g.top+row+(ra.height-2*row)/2;
     const y2=rb.top-g.top+row+(rb.height-2*row)/2;
     const dx=g.width, dy=y2-y1;
     line.style.top=y1+'px';
     line.style.width=Math.hypot(dx,dy)+'px';
     line.style.transform='rotate('+Math.atan2(dy,dx)+'rad)';
   }
 }
 button.addEventListener('click',()=>{
   const fit=viewport.classList.toggle('fit');
   button.setAttribute('aria-pressed',String(fit));
   button.textContent=fit?'Fixed width':'Fit width';
   requestAnimationFrame(redraw);
 });
 window.addEventListener('resize',()=>requestAnimationFrame(redraw));
 if(document.fonts)document.fonts.ready.then(redraw);
 requestAnimationFrame(redraw);
})();
</script>
"""
