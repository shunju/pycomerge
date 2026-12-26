"""Golden regression: regenerate every shipped example without editing it."""
import generate_examples


def test_generated_examples_match(tmp_path, monkeypatch):
    expected = generate_examples.OUT
    monkeypatch.setattr(generate_examples, "OUT", tmp_path)
    generate_examples.main()
    assert {p.name for p in expected.iterdir()} == {p.name for p in tmp_path.iterdir()}
    for path in expected.iterdir():
        assert path.read_bytes() == (tmp_path / path.name).read_bytes(), path.name
