import json
import os
import sys

import pytest

import pycomerge
from pycomerge import main
from modules.compact_format import load_model
from .helpers import decisions_for


def test_cli(tmp_path):
    a,b,c=[tmp_path/s for s in "ABC"]
    for p,t in zip((a,b,c),("Value 21.5\r\n","Value 23.8\n","Value 22.7\n")):
        p.write_bytes(t.encode())
    view=tmp_path/"comp.txt"
    h=tmp_path/"comp.html"
    out=tmp_path/"out"
    dec=tmp_path/"dec.json"
    j=tmp_path/"comp.json"
    assert main(["compare",*map(str,(a,b,c)),"-o",str(view),"--html",str(h),"--html-columns","ABCA"])==0
    model=load_model(view)
    dec.write_text(json.dumps(decisions_for(model,"C")))
    assert main(["merge",str(view),str(dec),"-o",str(out)])==0 and out.read_bytes()==c.read_bytes()
    assert main(["reconstruct",str(view),"A","-o",str(out)])==0 and out.read_bytes()==a.read_bytes()
    assert main(["convert",str(view),"-o",str(j),"--format","json"])==0 and load_model(j)==model
    assert main(["render",str(view),"-o",str(h),"--html-columns","CA","--no-js"])==0
    assert "<script>" not in h.read_text()

def test_compare_json_only(tmp_path):
    a, b, output = [tmp_path / name for name in ("a.txt", "b.txt", "comparison.json")]
    a.write_text("First reading.\n")
    b.write_text("Second reading.\n")
    assert main(["compare", str(a), str(b), "--json", str(output)]) == 0
    assert json.loads(output.read_text())["schema"] == 3


@pytest.mark.parametrize("alias", ["same", "relative", "symlink", "hardlink"])
def test_compare_rejects_input_alias_before_writing(tmp_path, monkeypatch, capsys, alias):
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "source.txt"
    source.write_text("First reading.\n")
    other = tmp_path / "other.txt"
    other.write_text("Second reading.\n")
    output = {"same": str(source), "relative": "source.txt"}.get(alias, "alias.txt")
    if alias == "symlink":
        (tmp_path / output).symlink_to(source)
    elif alias == "hardlink":
        os.link(source, tmp_path / output)

    with pytest.raises(SystemExit) as exc:
        main(["compare", str(source), str(other), "-o", "new.txt", "--json", output])
    assert exc.value.code == 2
    assert "would overwrite input" in capsys.readouterr().err
    assert source.read_text() == "First reading.\n"
    assert not (tmp_path / "new.txt").exists()


@pytest.mark.parametrize("command", ["compare", "merge"])
def test_overwrite_input_opt_in_still_rejects_shared_outputs(tmp_path, capsys, command):
    output = str(tmp_path / "out")
    if command == "compare":
        args = ["compare", "A", "B", "-o", output, "--json", output]
    else:
        args = ["merge", "model", "decisions", "-o", output, "--warnings", output]
    with pytest.raises(SystemExit) as exc:
        main([*args, "--overwrite-input"])
    assert exc.value.code == 2
    assert "refer to the same file" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_convert_overwrite_input_opt_in(tmp_path, capsys):
    a, b, model = (tmp_path / name for name in ("A", "B", "comparison"))
    a.write_text("First reading.\n")
    b.write_text("Second reading.\n")
    assert main(["compare", str(a), str(b), "--json", str(model)]) == 0
    original = model.read_bytes()
    args = ["convert", str(model), "--format", "compact", "-o", str(model)]
    with pytest.raises(SystemExit) as exc:
        main(args)
    assert exc.value.code == 2
    assert "--overwrite-input" in capsys.readouterr().err
    assert model.read_bytes() == original
    assert main([*args, "--overwrite-input"]) == 0
    assert load_model(model) == json.loads(original)


def test_compare_reports_completed_outputs_when_html_fails(tmp_path, capsys, monkeypatch):
    a, b, text, model, html = (tmp_path / name for name in
                              ("A", "B", "out.txt", "out.json", "out.html"))
    a.write_text("First reading.\n")
    b.write_text("Second reading.\n")
    for path in (text, model, html):
        path.write_text("Old output.")
    monkeypatch.setattr(sys, "stderr", sys.stdout)

    with pytest.raises(SystemExit) as exc:
        main(["compare", str(a), str(b), "--html", str(html), "--html-columns", "Z",
              "--json", str(model), "-o", str(text)])

    assert exc.value.code == 2
    summary, *progress = capsys.readouterr().out.splitlines()
    assert "passages;" in summary and "presentation " in summary
    assert progress == [
        f"Writing compact output to {text} …",
        "    … Done writing compact output.",
        f"Writing JSON output to {model} …",
        "    … Done writing JSON output.",
        f"Writing HTML output to {html} …",
        "error: --html-columns must name at least two available source columns",
    ]
    assert load_model(text) == load_model(model)
    assert html.read_text() == "Old output."
    assert not list(tmp_path.glob(".pycomerge-*"))


def test_compare_preserves_destination_if_staging_write_fails(tmp_path, capsys, monkeypatch):
    a, b, output = (tmp_path / name for name in ("A", "B", "out.json"))
    a.write_text("First reading.\n")
    b.write_text("Second reading.\n")
    output.write_text("Old output.")

    def fail_after_partial_write(path, data):
        path.write_bytes(b"partial output")
        raise OSError("simulated write failure")

    monkeypatch.setattr(pycomerge, "write_json", fail_after_partial_write)
    with pytest.raises(SystemExit) as exc:
        main(["compare", str(a), str(b), "--json", str(output)])

    assert exc.value.code == 2
    error = capsys.readouterr().err
    assert "simulated write failure" in error
    assert "Done writing" not in error
    assert output.read_text() == "Old output."
    assert not list(tmp_path.glob(".pycomerge-*"))


@pytest.mark.parametrize(("command", "options", "label", "milestone", "existing"), [
    ("reconstruct", ["A"], "reconstructed text", "Reconstructed source A", True),
    ("render", ["--no-js"], "HTML", "Generated HTML", False),
    ("convert", ["--format", "json"], "JSON", "Prepared JSON", True),
    ("convert", ["--format", "compact"], "compact text", "Prepared compact text", False),
])
def test_single_output_save_failure_reports_milestone(
        tmp_path, capsys, monkeypatch, command, options, label, milestone, existing):
    a, b, model, output = (tmp_path / name for name in ("A", "B", "model.json", "output"))
    a.write_text("First reading.\n")
    b.write_text("Second reading.\n")
    assert main(["compare", str(a), str(b), "--json", str(model)]) == 0
    capsys.readouterr()
    if existing:
        output.write_text("Old output.")

    def fail_replace(staged, destination):
        assert destination == output
        assert staged.read_bytes()
        raise OSError("simulated replacement failure")

    args = [command, str(model), *options, "-o", str(output)]
    with monkeypatch.context() as patch:
        patch.setattr(type(output), "replace", fail_replace)
        with pytest.raises(SystemExit) as exc:
            main(args)
    assert exc.value.code == 2
    result = capsys.readouterr()
    assert result.out == ""
    assert result.err == (
        f"Writing {label} output to {output} …\n"
        f"error: {milestone} but could not save it to {output}: simulated replacement failure\n"
    )
    if existing:
        assert output.read_text() == "Old output."
    else:
        assert not output.exists()
    assert not list(tmp_path.glob(".pycomerge-*"))
    assert main(args) == 0
    result = capsys.readouterr()
    assert result.out == ""
    assert result.err.splitlines() == [
        f"Writing {label} output to {output} …",
        f"    … Done writing {label} output.",
    ]


def test_merge_reports_warnings_and_completed_text_when_warnings_save_fails(
        tmp_path, capsys, monkeypatch):
    a, b, model, decisions, output, warnings = (tmp_path / name for name in
                                                ("A", "B", "model.json", "decisions.json",
                                                 "merged.txt", "warnings.json"))
    a.write_text("The front door is painted blue.\n")
    b.write_text("The front door is painted red.\n")
    assert main(["compare", str(a), str(b), "--json", str(model)]) == 0
    capsys.readouterr()
    decisions.write_text("[]")
    warnings.write_text("Old warnings.")
    replace = type(warnings).replace

    def fail_warnings_replace(staged, destination):
        if destination == warnings:
            raise OSError("simulated warnings replacement failure")
        return replace(staged, destination)

    monkeypatch.setattr(type(warnings), "replace", fail_warnings_replace)
    with pytest.raises(SystemExit) as exc:
        main(["merge", str(model), str(decisions), "--default", "A", "-o", str(output),
              "--warnings", str(warnings)])

    assert exc.value.code == 2
    warning, *progress = capsys.readouterr().err.splitlines()
    assert warning.startswith("WARNING: Explicit default A used")
    assert progress == [
        f"Writing merged text output to {output} …",
        "    … Done writing merged text output.",
        f"Writing warnings output to {warnings} …",
        "error: simulated warnings replacement failure",
    ]
    assert output.read_bytes() == a.read_bytes()
    assert warnings.read_text() == "Old warnings."
    assert not list(tmp_path.glob(".pycomerge-*"))


def test_review_report_blocks_ambiguous_merge(tmp_path):
    a,b,model,dec,out,audit = [tmp_path/s for s in "abcdef"]
    for path in (a,b):
        path.write_text("aaa")
    main(["compare",str(a),str(b),"-o",str(model)])
    from modules.model import fingerprint
    record = dict(scope="P001",find="aa",replace="b",evidence="quote")
    doc = dict(fingerprint=fingerprint(load_model(model)), decisions=[], corrections=[record])
    cmd = ["merge",str(model),str(dec),"--allow-custom","-o",str(out),"--review-report"]
    dec.write_text(json.dumps(doc))
    with pytest.raises(SystemExit):
        main(cmd+[str(audit)])
    assert not out.exists() and json.loads(audit.read_text())["provisional"] == "aaa"
    record["find"] = "aaa"
    dec.write_text(json.dumps(doc))
    with pytest.raises(SystemExit):
        main(cmd+[str(out)])
    assert main(cmd+[str(audit)]) == 0
    assert out.read_text() == "b" and json.loads(audit.read_text())["edits"]


def test_compare_prints_reusable_fingerprint(tmp_path,capsys):
    from modules.model import fingerprint
    a,b,out = [tmp_path/s for s in "abc"]
    a.write_text("A\n")
    b.write_text("B\n")
    main(["compare",str(a),str(b),"-o",str(out)])
    assert fingerprint(load_model(out)) in capsys.readouterr().out
