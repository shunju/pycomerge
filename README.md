# pycomerge

Compare independent texts, reconstruct the original readings, and merge
selected readings into a consolidated text. The command line accepts two
to four UTF-8 input files.

## Quick start

```sh
python -m pip install -r requirements.txt
python pycomerge.py compare A.txt B.txt -o comparison.txt --json comparison.json --html comparison.html
python pycomerge.py reconstruct comparison.txt A -o recovered-A.txt
python pycomerge.py merge comparison.txt decisions.json -o merged.txt
```

Use `-o` for compact text and `--json` for JSON. You can request either format
on its own. Source labels follow the order of the input files. The current model uses
schema 3. Regenerate comparisons from the source texts when moving from
schema 2.

## Examples

Open the [three-reading Jin viewer](example_output/Jin2023-3.html),
the [static viewer](example_output/Jin2023-3-static.html), or the
[four-reading viewer](example_output/Jin2023-4.html). The same cases
are available as compact text and JSON. For four readings,
[minimum](example_output/Jin2023-4.txt) and
[mean](example_output/Jin2023-4-mean.txt) comparisons are available.
A [fingerprint-bound decisions file](example_output/Jin2023-3-source-C-decisions.json)
illustrates selecting one source throughout. It has no scientific endorsement.

The input files include provenance in the text, and source reuse terms
are documented alongside them.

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
python benchmark.py
```

### Tested dependency versions

Verification used Python 3.12.14 on Linux x86-64, NumPy 2.3.5, SciPy 1.17.0,
RapidFuzz 4.0.1, and pytest 9.2.0. The requirements files list minimum
versions for installation. Byte-for-byte output across other dependency
combinations remains to be verified.

### Documentation files

- [README.md](README.md) is the quick start, examples guide, and development entry point.
- [ARCHITECTURE.md](ARCHITECTURE.md) explains the module boundaries and algorithms.
- [FORMAT.md](FORMAT.md) documents the compact representation, editorial decisions, and viewer.
- [CHANGELOG.md](CHANGELOG.md) records changes and format compatibility by release.
- [examples/SOURCES.md](examples/SOURCES.md) records the inputs, attribution, and reuse terms.
- [examples/PROMPT_EXAMPLE.md](examples/PROMPT_EXAMPLE.md) illustrates a prompt for producing editorial decisions.
