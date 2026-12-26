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

The [Jin example](example_output/Jin2023-4.html) and the [NIST example](example_output/nist-4.html)
show independent OCR and model readings of scientific and technical material.
The [Frankenstein example](example_output/frankenstein.html) compares the 1818
and 1831 editions across the full creation chapter, volume I, chapter IV
and chapter V respectively. Original line breaks are preserved. Around the
bookkeeping passage, a revision shifts the line wrapping and the matcher
misses some passages with nearly identical wording.

The compact views are [Jin](example_output/Jin2023-4.txt),
[NIST](example_output/nist-4.txt), and [Frankenstein](example_output/frankenstein.txt).
Editors can inspect the examples without installing Python.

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

### Full-book benchmark

The benchmark suite includes an experimental full-book benchmark, which is
computationally costly with the current algorithm. Run
`python benchmark.py --full-books` to compare the complete historical editions.
Candidate generation compares line groups across both sources and the
optimizer can consume substantial CPU time and memory. Routine tests use
the chapter inputs.

### Tested dependency versions

The checked-in examples and tests were verified on Linux x86-64 with Python
3.12.14, NumPy 2.3.5, SciPy 1.17.0, RapidFuzz 4.0.1, and pytest 9.2.0.
These versions describe the verification environment. The requirements files
list minimum versions for installation. Byte-for-byte output across other
dependency combinations remains to be verified.

### Documentation files

- [README.md](README.md) is the quick start, examples guide, and development entry point.
- [ARCHITECTURE.md](ARCHITECTURE.md) explains the module boundaries and algorithms.
- [FORMAT.md](FORMAT.md) documents the compact representation, editorial decisions, and viewer.
- [CHANGELOG.md](CHANGELOG.md) records changes and format compatibility by release.
- [examples/SOURCES.md](examples/SOURCES.md) records the inputs, attribution, and reuse terms.
- [examples/PROMPT_EXAMPLE.md](examples/PROMPT_EXAMPLE.md) illustrates a prompt for producing editorial decisions.
