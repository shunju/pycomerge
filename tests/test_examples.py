"""Reproduce the included demonstration and verified source merges."""
import generate_examples


def test_shipped_outputs(tmp_path, monkeypatch):
    expected=generate_examples.OUT
    monkeypatch.setattr(generate_examples,"OUT",tmp_path)
    generate_examples.main()
    assert {p.name for p in expected.iterdir()}=={p.name for p in tmp_path.iterdir()}
    for path in expected.iterdir():
        assert path.read_bytes()==(tmp_path/path.name).read_bytes(),path.name


def test_jin_attribution_reconstructs_from_compact():
    from modules.compact_format import load_model
    from modules.model import read_text, reconstruct

    comparison = generate_examples.OUT / "Jin2023-4.txt"
    model = load_model(comparison)
    for side, filename in model["source_names"].items():
        original = read_text(generate_examples.ROOT / "examples" / "jin2023" / filename)
        header, _ = original.split("\n\n", 1)
        assert "https://doi.org/10.1039/D2CP05802B" in header
        assert "https://creativecommons.org/licenses/by/4.0/" in header
        assert "Jiaye Jin" in header and "Knut R. Asmis" in header
        assert "a language model (see SOURCES.md for details)" in header
        assert "llama.cpp" not in header and "SHA256:" not in header
        assert reconstruct(model, side) == original
