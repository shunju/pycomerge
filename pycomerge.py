"""pycomerge: version-neutral collation, reversible formats and editorial merge."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from modules.matching import Settings
from modules.comparison import compare
from modules.model import SIDES, read_text, write_json, reconstruct, changes
from modules.compact_format import compact, load_model
from modules.decisions import merge
from modules.html_viewer import render_html


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    compare_cmd = sub.add_parser("compare", help="Generate JSON and/or lossless compact comparison")
    compare_cmd.add_argument("inputs", nargs="+", type=Path)
    compare_cmd.add_argument("-o", dest="output", type=Path, help="Compact text output")
    compare_cmd.add_argument("--json", type=Path, help="JSON output")
    compare_cmd.add_argument("--html", type=Path, help="HTML viewer output")
    compare_cmd.add_argument("--presentation-order", choices=("auto", "lexical", *SIDES), default="auto")
    compare_cmd.add_argument("--group-repeated", action="store_true")
    compare_cmd.add_argument("--cluster-similarity-mode", choices=("min","mean"), default="min")
    compare_cmd.add_argument("--html-columns")
    for name in vars(Settings()):
        value = getattr(Settings(), name)
        compare_cmd.add_argument("--" + name.replace("_", "-"), type=type(value), default=value)
    reconstruct_cmd = sub.add_parser("reconstruct", help="Recover one original from JSON or compact")
    reconstruct_cmd.add_argument("model", type=Path)
    reconstruct_cmd.add_argument("side", choices=SIDES)
    reconstruct_cmd.add_argument("-o", "--output", type=Path, required=True)
    merge_cmd = sub.add_parser("merge", help="Apply decisions from a JSON array or envelope")
    merge_cmd.add_argument("model", type=Path)
    merge_cmd.add_argument("decisions", type=Path)
    merge_cmd.add_argument("-o", "--output", type=Path, required=True)
    merge_cmd.add_argument("--default", choices=SIDES)
    merge_cmd.add_argument("--warnings", type=Path)
    merge_cmd.add_argument("--allow-custom", action="store_true")
    merge_cmd.add_argument("--context-required", action="store_true")
    render_cmd = sub.add_parser("render", help="Generate independent HTML viewer")
    render_cmd.add_argument("model", type=Path)
    render_cmd.add_argument("-o", "--output", type=Path, required=True)
    render_cmd.add_argument("--no-js", action="store_true")
    render_cmd.add_argument("--html-columns")
    convert_cmd = sub.add_parser("convert", help="Convert between JSON and compact")
    convert_cmd.add_argument("model", type=Path)
    convert_cmd.add_argument("-o", "--output", type=Path, required=True)
    convert_cmd.add_argument("--format", choices=("json", "compact"), required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "compare":
            if not any((args.output, args.json, args.html)):
                raise ValueError("Supply at least one of -o, --json or --html")
            settings = Settings(**{k: getattr(args, k) for k in vars(Settings())})
            model = compare(*(read_text(p) for p in args.inputs), settings=settings,
                            cluster_similarity_mode=args.cluster_similarity_mode,
                            presentation_order=args.presentation_order, group_repeated=args.group_repeated)
            model["source_names"] = dict(zip(model["sources"], (p.name for p in args.inputs)))
            if args.output:
                args.output.write_bytes(compact(model).encode("utf-8"))
            if args.json:
                write_json(args.json, model)
            if args.html:
                args.html.write_bytes(render_html(model, columns=args.html_columns).encode("utf-8"))
            print(f"{len(model['passages'])} passages; {len(changes(model))} individual changes; "
                  f"{len(model['moves'])} move groups; {len(model['groups'])} repeated-change groups; "
                  f"presentation {model['presentation_side']}")
        elif args.command == "reconstruct":
            args.output.write_bytes(reconstruct(load_model(args.model), args.side).encode("utf-8"))
        elif args.command == "render":
            args.output.write_bytes(render_html(load_model(args.model), javascript=not args.no_js, columns=args.html_columns).encode("utf-8"))
        elif args.command == "convert":
            model = load_model(args.model)
            if args.format == "json":
                write_json(args.output, model)
            else:
                args.output.write_bytes(compact(model).encode("utf-8"))
        else:
            text, warnings = merge(load_model(args.model), json.loads(read_text(args.decisions)),
                                   args.default, allow_custom=args.allow_custom,
                                   context_required=args.context_required)
            args.output.write_bytes(text.encode("utf-8"))
            if args.warnings:
                write_json(args.warnings, warnings)
            for warning in warnings:
                print(f"WARNING: {warning}", file=sys.stderr)
    except (ValueError, RuntimeError, OSError, KeyError, TypeError) as exc:
        parser.exit(2, f"error: {exc}\n")
    return 0



if __name__ == "__main__":
    raise SystemExit(main())
