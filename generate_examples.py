"""Generate reproducible outputs for the genuine uploaded model transcriptions."""
from pathlib import Path
from benchmark import cases

from modules.comparison import compare
from modules.compact_format import compact, parse_compact
from modules.model import changes, fingerprint, read_text, reconstruct, write_json
from modules.decisions import merge
from modules.html_viewer import render_html

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "examples" / "output"


def main():
    OUT.mkdir(exist_ok=True)
    for name, paths, mode in cases():
        texts = [read_text(path) for path in paths]
        model = compare(*texts, cluster_similarity_mode=mode)
        model["source_names"] = dict(zip(model["sources"], (path.name for path in paths)))
        view = compact(model)
        assert parse_compact(view) == model
        write_json(OUT / f"{name}.json", model)
        (OUT / f"{name}.txt").write_bytes(view.encode("utf-8"))
        (OUT / f"{name}.html").write_bytes(render_html(model).encode("utf-8"))
        for side, original in zip(model["sources"], texts):
            choices = [[cid, side, v[side]] for cid, v in changes(model).items() if v[side] is not None]
            result, _ = merge(model, choices)
            assert result == original == reconstruct(model, side)
        if name == "Jin2023-3":
            (OUT / f"{name}-static.html").write_bytes(render_html(model, javascript=False).encode("utf-8"))
            # Demonstrate fully explicit selection of a source, not a scientific reconciliation.
            side = "C"
            choices = [[cid, side, v[side]] for cid, v in changes(model).items() if v[side] is not None]
            envelope = {"fingerprint": fingerprint(model), "decisions": choices}
            write_json(OUT / "Jin2023-3-source-C-decisions.json", envelope)
            merged, warnings = merge(model, envelope)
            (OUT / "Jin2023-3-source-C-merged.txt").write_bytes(merged.encode("utf-8"))
            write_json(OUT / "Jin2023-3-source-C-warnings.json", warnings)
        print(f"{name}: {len(model['passages'])} clusters, {len(changes(model))} decisions, "
              f"{len(model['rejected_links'])} rejected links")


if __name__ == "__main__":
    main()
