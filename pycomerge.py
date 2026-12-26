"""pycomerge entry."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from modules.matching import Candidate, PHYSICAL_LINES, Segment, Settings, _solve_packing, ambiguity_notes, generate_candidates, group_text, normalized, optimize_candidates, optimize_candidates_index_tiebreak_legacy, physical_range, ranges, segment_text
from modules.model import SCHEMA_VERSION, SIDES, changes, counter, digest, read_parts, read_text, reconstruct, write_json
from modules.textdiff import ATOMS, diff_parts, markup_dependencies
from modules.ordering import location, location_immediate_neighbors_legacy, maximum_weight_backbone, merge_order, reachable
from modules.comparison import compare, swap_versions
from modules.decisions import merge, parse_decisions
from modules.compact_format import compact, compact_parts, load_model


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    compare_cmd = sub.add_parser("compare", help="Generate compact text and/or a reversible JSON model")
    compare_cmd.add_argument("a", type=Path)
    compare_cmd.add_argument("b", type=Path)
    compare_cmd.add_argument("-o", dest="output", type=Path, help="Compact text output")
    compare_cmd.add_argument("--json", type=Path, help="JSON output")
    for name in ("min_similarity", "min_weight", "max_group", "group_penalty", "ambiguity_margin", "review_similarity"):
        value = getattr(Settings(), name)
        compare_cmd.add_argument("--" + name.replace("_", "-"), type=type(value), default=value)
    reconstruct_cmd = sub.add_parser("reconstruct", help="Recover one original exactly")
    reconstruct_cmd.add_argument("model", type=Path)
    reconstruct_cmd.add_argument("side", choices=SIDES)
    reconstruct_cmd.add_argument("-o", "--output", type=Path, required=True)
    merge_cmd = sub.add_parser("merge", help="Apply numbered A/B decisions")
    merge_cmd.add_argument("model", type=Path)
    merge_cmd.add_argument("decisions", type=Path)
    merge_cmd.add_argument("-o", "--output", type=Path, required=True)
    merge_cmd.add_argument("--default", choices=SIDES)
    merge_cmd.add_argument("--warnings", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "compare":
            if not (args.output or args.json):
                raise ValueError("Supply at least one of -o or --json")
            settings = Settings(**{key: getattr(args, key) for key in vars(Settings())})
            model = compare(read_text(args.a), read_text(args.b), settings)
            if args.output:
                args.output.write_bytes(compact(model).encode("utf-8"))
            if args.json:
                write_json(args.json, model)
            print(f"{len(model['passages'])} passages; {len(changes(model))} changes; "
                  f"{len(model['moves'])} moves; "
                  f"{sum(bool(p['review']) for p in model['passages'])} flagged matches")
        elif args.command == "reconstruct":
            args.output.write_bytes(reconstruct(load_model(args.model), args.side).encode("utf-8"))
        else:
            model = load_model(args.model)
            text, warnings = merge(model, json.loads(read_text(args.decisions)), args.default)
            args.output.write_bytes(text.encode("utf-8"))
            if args.warnings:
                write_json(args.warnings, warnings)
            for warning in warnings:
                print(f"WARNING: {warning}", file=sys.stderr)
    except (ValueError, RuntimeError, OSError) as exc:
        parser.exit(2, f"error: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
