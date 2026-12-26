import json

from pycomerge import main


def test_compare_and_reconstruct(tmp_path):
    a, b, model, view, out = [tmp_path / name for name in ("a", "b", "model", "view", "out")]
    a.write_bytes(b"Title\r\nThe red folder.\r\n")
    b.write_bytes(b"Title\nThe blue folder.\n")
    assert main(["compare", str(a), str(b), "--json", str(model), "-o", str(view)]) == 0
    assert json.loads(model.read_bytes())["schema"] == 1
    assert view.stat().st_size
    for side, original in zip("AB", (a, b)):
        assert main(["reconstruct", str(model), side, "-o", str(out)]) == 0
        assert out.read_bytes() == original.read_bytes()

def test_editorial_merge(tmp_path):
    a, b, model, picks, out = [tmp_path / name for name in ("a", "b", "model", "picks", "out")]
    a.write_bytes(b"Archive note.\nThe red folder.\n")
    b.write_bytes(b"Archive note.\nThe blue folder.\n")
    assert main(["compare", str(a), str(b), "--json", str(model)]) == 0
    picks.write_text("[]")
    assert main(["merge", str(model), str(picks), "--default", "B", "-o", str(out)]) == 0
    assert out.read_bytes() == b.read_bytes()
