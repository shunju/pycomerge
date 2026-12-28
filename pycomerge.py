"""pycomerge: version-neutral collation, reversible formats and editorial merge."""
from __future__ import annotations

import argparse
from collections.abc import Callable
import json
from pathlib import Path
import stat
import sys
from tempfile import TemporaryDirectory

from modules.matching import Settings
from modules.comparison import compare
from modules.model import SIDES, read_text, write_json, json_bytes, reconstruct, changes, fingerprint
from modules.compact_format import compact, load_model
from modules.decisions import merge
from modules.corrections import PendingReview
from modules.html_viewer import render_html


def file_identity(path: Path) -> Path | tuple[int, int]:
    resolved = path.resolve()
    try:
        info = resolved.stat()
    except FileNotFoundError:
        return resolved
    return info.st_dev, info.st_ino


def check_output_paths(inputs, outputs, *, overwrite_input: bool) -> None:
    input_files = {} if overwrite_input else {file_identity(path): path for path in inputs}
    output_files = {}
    for path in outputs:
        if path is None:
            continue
        identity = file_identity(path)
        if identity in output_files:
            raise ValueError(f"outputs {output_files[identity]} and {path} refer to the same file")
        if identity in input_files:
            raise ValueError(f"output {path} would overwrite input {input_files[identity]}; "
                             "use --overwrite-input to allow this")
        output_files[identity] = path


def write_output(path: Path, label: str, write: Callable[[Path], object]) -> None:
    print(f"Writing {label} output to {path} …", file=sys.stderr, flush=True)
    target = path.resolve()
    try:
        mode = target.stat().st_mode
    except FileNotFoundError:
        mode = None
    if mode is not None and not stat.S_ISREG(mode):
        raise ValueError(f"{label} output is not a regular file: {path}")
    with TemporaryDirectory(dir=target.parent, prefix=".pycomerge-") as directory:
        staged = Path(directory) / "output"
        write(staged)
        if mode is not None:
            staged.chmod(mode & 0o777)
        staged.replace(target)
    print(f"    … Done writing {label} output.", file=sys.stderr, flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    compare_cmd = sub.add_parser("compare", help="Generate JSON and/or lossless compact comparison")
    compare_cmd.add_argument("inputs", nargs="+", type=Path,
                             help="Two to four UTF-8 input files. The program assigns source labels "
                                  "in the order given: first file A, second file B, and so on.")
    compare_cmd.add_argument("-o", dest="output", type=Path, help="Compact text output")
    compare_cmd.add_argument("--json", type=Path, help="JSON output")
    compare_cmd.add_argument("--html", type=Path, help="HTML viewer output")
    compare_cmd.add_argument("--presentation-order", choices=("auto", "lexical", *SIDES),
                             default="auto",
                             help="Choose the source whose passage order guides display and numbering. "
                                  "Use A–D for a specific source, auto to pick based on moved passages, "
                                  "or lexical to pick the source whose text sorts first "
                                  "(default: %(default)s).")
    compare_cmd.add_argument("--adaptive", action="store_true",
                             help="Split interrupted passages at supported word boundaries (schema 4 only for split lines)")
    compare_cmd.add_argument("--markdown-tables", action="store_true",
                        help="Recognise Markdown pipe tables and preserve row boundaries")
    compare_cmd.add_argument("--segmentation", choices=("line", "paragraph"), default="line",
                             help="Match physical lines or blank-line paragraphs")
    compare_cmd.add_argument("--group-repeated", action="store_true",
                             help="Allow one editorial decision for repeated text differences "
                                  "with the same alternatives and matching adjacent characters")
    compare_cmd.add_argument("--cluster-similarity-mode", choices=("min","mean"), default="min",
                             help="Use the minimum or mean pairwise similarity to accept "
                                  "multi-source clusters (default: %(default)s)")
    columns_help = ("HTML source columns in order, e.g. ABCA. Repeated labels are allowed. "
                    "Defaults to ABCA for three sources and input order otherwise.")
    compare_cmd.add_argument("--html-columns", help=columns_help)
    matching_help = {
        "min_similarity": "Minimum normalised similarity for a candidate match",
        "min_weight": "Minimum candidate weight for matching",
        "max_group": "Maximum number of segments in a matched group (1–5)",
        "group_penalty": "Weight subtracted for each extra segment in a grouped candidate",
        "ambiguity_margin": "Relative weight margin for flagging alternative candidates",
        "review_similarity": "Similarity below which an accepted pair is flagged for review",
    }
    for name, value in vars(Settings()).items():
        compare_cmd.add_argument("--" + name.replace("_", "-"), type=type(value), default=value,
                                 help=f"{matching_help[name]} (default: %(default)s)")
    model_help = "Input comparison file in JSON or compact format"
    reconstruct_cmd = sub.add_parser("reconstruct", help="Recover one original from JSON or compact")
    reconstruct_cmd.add_argument("model", type=Path, help=model_help)
    reconstruct_cmd.add_argument("side", choices=SIDES, help="Label of the source to reconstruct")
    reconstruct_cmd.add_argument("-o", "--output", type=Path, required=True,
                                 help="Destination for the reconstructed source text")
    merge_cmd = sub.add_parser("merge", help="Apply decisions from a JSON array or envelope")
    merge_cmd.add_argument("model", type=Path, help=model_help)
    merge_cmd.add_argument("decisions", type=Path, help="Input JSON file containing editorial decisions")
    merge_cmd.add_argument("-o", "--output", type=Path, required=True, help="Destination for merged text")
    merge_cmd.add_argument("--default", choices=SIDES,
                           help="Fill missing applicable decisions from this source where it has a "
                                "reading. Disabled by --context-required.")
    merge_cmd.add_argument("--review-report", type=Path, help="Write editorial audit or pending review JSON")
    merge_cmd.add_argument("--warnings", type=Path,
                           help="Also save the console warning messages as a JSON list")
    merge_cmd.add_argument("--allow-custom", action="store_true",
                           help="Allow custom wording (X) for text changes when the source "
                                "alternatives do not suffice")
    merge_cmd.add_argument("--context-required", action="store_true",
                           help="Require valid context for applicable decisions; defaults cannot satisfy it")
    render_cmd = sub.add_parser("render", help="Generate independent HTML viewer")
    render_cmd.add_argument("model", type=Path, help=model_help)
    render_cmd.add_argument("-o", "--output", type=Path, required=True,
                            help="Destination for the standalone HTML viewer")
    render_cmd.add_argument("--no-js", action="store_true",
                            help="Generate the fixed-width viewer without JavaScript")
    render_cmd.add_argument("--html-columns", help=columns_help)
    convert_cmd = sub.add_parser("convert", help="Convert between JSON and compact")
    convert_cmd.add_argument("model", type=Path, help=model_help)
    convert_cmd.add_argument("-o", "--output", type=Path, required=True,
                             help="Destination for the converted comparison")
    convert_cmd.add_argument("--format", choices=("json", "compact"), required=True,
                             help="Output comparison format")
    for command in (compare_cmd, reconstruct_cmd, merge_cmd, render_cmd, convert_cmd):
        command.add_argument("--overwrite-input", action="store_true",
                             help="Allow an output to overwrite an input file. Outputs must be distinct.")
    args = parser.parse_args(argv)
    failure_context = ""
    try:
        if args.command == "compare":
            inputs = args.inputs
            outputs = (args.output, args.json, args.html)
        elif args.command == "merge":
            inputs = (args.model, args.decisions)
            outputs = (args.output, args.warnings, args.review_report)
        else:
            inputs = (args.model,)
            outputs = (args.output,)
        check_output_paths(inputs, outputs, overwrite_input=args.overwrite_input)

        if args.command == "compare":
            if not any((args.output, args.json, args.html)):
                raise ValueError("Supply at least one of -o, --json or --html")
            settings = Settings(**{k: getattr(args, k) for k in vars(Settings())})
            model = compare(*(read_text(p) for p in args.inputs), settings=settings, segmentation=args.segmentation, adaptive=args.adaptive, markdown_tables=args.markdown_tables,
                            cluster_similarity_mode=args.cluster_similarity_mode,
                            presentation_order=args.presentation_order, group_repeated=args.group_repeated)
            model["source_names"] = dict(zip(model["sources"], (p.name for p in args.inputs)))
            print(f"{len(model['passages'])} passages; {len(changes(model))} individual changes; "
                  f"{len(model['moves'])} move groups; {len(model['groups'])} repeated-change groups; "
                  f"presentation {model['presentation_side']}", flush=True)
            if args.output:
                write_output(args.output, "compact",
                             lambda path: path.write_bytes(compact(model).encode("utf-8")))
            if args.json:
                write_output(args.json, "JSON", lambda path: write_json(path, model))
            if args.html:
                write_output(args.html, "HTML", lambda path: path.write_bytes(
                    render_html(model, columns=args.html_columns).encode("utf-8")))
            print(f"Comparison fingerprint: {fingerprint(model)}", flush=True)
        elif args.command == "reconstruct":
            model = load_model(args.model)
            failure_context = f"Loaded comparison but could not reconstruct source {args.side}: "
            data = reconstruct(model, args.side).encode("utf-8")
            failure_context = f"Reconstructed source {args.side} but could not save it to {args.output}: "
            write_output(args.output, "reconstructed text", lambda path: path.write_bytes(data))
        elif args.command == "render":
            model = load_model(args.model)
            failure_context = "Loaded comparison but could not generate HTML: "
            data = render_html(model, javascript=not args.no_js, columns=args.html_columns).encode("utf-8")
            failure_context = f"Generated HTML but could not save it to {args.output}: "
            write_output(args.output, "HTML", lambda path: path.write_bytes(data))
        elif args.command == "convert":
            model = load_model(args.model)
            label = "JSON" if args.format == "json" else "compact text"
            failure_context = f"Loaded comparison but could not encode it as {label}: "
            data = json_bytes(model) if args.format == "json" else compact(model).encode("utf-8")
            failure_context = f"Prepared {label} but could not save it to {args.output}: "
            write_output(args.output, label, lambda path: path.write_bytes(data))
        else:
            report = {} if args.review_report else None
            try:
                text, warnings = merge(load_model(args.model), json.loads(read_text(args.decisions)),
                                       args.default, allow_custom=args.allow_custom,
                                       context_required=args.context_required, report=report)
            except PendingReview as exc:
                if args.review_report:
                    write_output(args.review_report, "pending review", lambda path: write_json(path, exc.report))
                raise
            if args.review_report:
                write_output(args.review_report, "review", lambda path: write_json(path, report))
            for warning in warnings:
                print(f"WARNING: {warning}", file=sys.stderr)
            write_output(args.output, "merged text", lambda path: path.write_bytes(text.encode("utf-8")))
            if args.warnings:
                write_output(args.warnings, "warnings", lambda path: write_json(path, warnings))
    except (ValueError, RuntimeError, OSError, KeyError, TypeError) as exc:
        parser.exit(2, f"error: {failure_context}{exc}\n")
    return 0



if __name__ == "__main__":
    raise SystemExit(main())
