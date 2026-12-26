# pycomerge

Compare independent texts, reconstruct the original readings, and review their differences.

Install runtime dependencies with `python -m pip install -r requirements.txt`.

## Use

Use `-o` for compact text and `--json` for JSON. Both formats support exact reconstruction.

```sh
python pycomerge.py compare A.txt B.txt -o comparison.txt --json comparison.json
python pycomerge.py reconstruct comparison.json A -o recovered-A.txt
python pycomerge.py merge comparison.json decisions.json -o merged.txt
python pycomerge.py convert comparison.txt --format json -o converted.json
python pycomerge.py render comparison.txt -o comparison.html
python pycomerge.py compare A.txt B.txt C.txt D.txt -o multi.txt --html multi.html
```

Decisions are JSON arrays of records containing the change ID, source letter,
and exact selected reading. Use IDs and readings from the current comparison.
An empty decisions array with `--default A` selects source A.

See the [format and behavior reference](FORMAT.md).

## Examples

The [Jin2023 comparison](example_output/Jin2023.txt) shows independent
OCR and language-model readings of a scientific excerpt. The original
readings include their source citation and transcription workflow.

Open the [offline HTML viewer](example_output/Jin2023.html).
See the [source notices](examples/SOURCES.md). Run
`python generate_examples.py` to regenerate the examples.

## History

The early milestones were reconstructed from archived snapshots.
See [CHANGELOG.md](CHANGELOG.md) for user-visible changes.

## Licensing

The pycomerge source code and original project documentation are licensed under
the [MIT License](LICENSE).

Third-party source texts, example transcriptions, benchmark inputs, and their
derived comparison outputs are subject to their respective reuse terms and are
not generally relicensed under MIT. See [examples/SOURCES.md](examples/SOURCES.md)
for source-specific attribution, licenses, and permissions.

The examples may contain OCR errors, model-generated artefacts, and other
differences from their original sources.

## Development

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
python generate_examples.py
```

### Tested dependency versions

Verification used Python 3.12.14 on Linux x86-64, NumPy 2.3.5, SciPy 1.17.0,
RapidFuzz 4.0.1, and pytest 9.2.0. The requirements files list minimum
versions for installation. Byte-for-byte output across other dependency
combinations remains to be verified.

### Documentation files

- [README.md](README.md) — Quick start, examples, and development commands.
- [ARCHITECTURE.md](ARCHITECTURE.md) — Modules, invariants, and algorithm details.
- [FORMAT.md](FORMAT.md) — Comparison formats, decision rules, and viewer details for this version.
- [CHANGELOG.md](CHANGELOG.md) — User-visible changes and format compatibility by release.
- [examples/SOURCES.md](examples/SOURCES.md) — Example input provenance, attribution, and reuse terms.
- [examples/PROMPT_EXAMPLE.md](examples/PROMPT_EXAMPLE.md) — A sample prompt for obtaining editorial decisions.
