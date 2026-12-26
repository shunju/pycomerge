"""Build the checked-in demo comparisons from the supplied source files."""
from pathlib import Path

from modules.comparison import compare
from modules.compact_format import compact
from modules.decisions import merge
from modules.model import changes, read_text, reconstruct, write_json
from modules.html_viewer import render_html

ROOT = Path(__file__).resolve().parent
EXAMPLES = ROOT / "examples"
OUT = ROOT / "example_output"


def cases():
    readings = ('gemma', 'granite', 'ornith', 'quark')
    return [("Jin2023", [EXAMPLES / f"Jin2023-{label}.txt" for label in readings])]


def main():
    OUT.mkdir(exist_ok=True)
    for name, paths in cases():
        texts = [read_text(path) for path in paths]
        model = compare(*texts)
        model["source_names"] = dict(zip(model["sources"], (path.name for path in paths)))
        assert all(reconstruct(model, side) == text for side, text in zip("ABCD", texts))
        write_json(OUT / f"{name}.json", model)
        (OUT / f"{name}.txt").write_bytes(compact(model).encode("utf-8"))
        (OUT / f"{name}.html").write_bytes(render_html(model).encode("utf-8"))
        if name == "Jin2023":
            body_edit = next(
                part["id"]
                for passage in model["passages"]
                if all(passage["lines"].values()) and min(span[0] for span in passage["lines"].values()) >= 10
                for part in passage["parts"]
                if isinstance(part, dict) and part.get("A") and part.get("B") and part["A"] != part["B"]
            )
            decisions = []
            for cid, change in changes(model).items():
                if change.get("A") is not None:
                    side = "B" if cid == body_edit else "A"
                    decisions.append([cid, side, change[side]])
            merged, warnings = merge(model, decisions)
            write_json(OUT / "Jin2023-decisions.json", decisions)
            (OUT / "Jin2023-merged.txt").write_bytes(merged.encode("utf-8"))
            write_json(OUT / "Jin2023-warnings.json", warnings)


if __name__ == "__main__":
    main()
