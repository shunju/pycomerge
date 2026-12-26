from __future__ import annotations

import json

from pycomerge import main
from modules.compact_format import compact, load_model
from .helpers import complete


def test_cli(tmp_path):
    a, b, model, view, out, decisions, warnings = [
        tmp_path / name for name in ("a.txt", "b.txt", "diff.json", "view.txt", "out.txt", "picks.json", "warnings.json")
    ]
    a.write_bytes(b"Title\r\n\r\nvalue 21.5\r\n")
    b.write_bytes(b"Title\n\nvalue 23.8\n")
    assert main(["compare", str(a), str(b), "--json", str(model), "-o", str(view)]) == 0
    m = json.loads(model.read_text())
    assert compact(m) == view.read_text()
    assert main(["reconstruct", str(model), "A", "-o", str(out)]) == 0
    assert out.read_bytes() == a.read_bytes()
    decisions.write_text(json.dumps(complete(m, "B")))
    assert main(["merge", str(model), str(decisions), "-o", str(out), "--warnings", str(warnings)]) == 0
    assert out.read_bytes() == b.read_bytes()
    assert json.loads(warnings.read_text()) == []


