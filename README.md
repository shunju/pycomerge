# pycomerge

Compare independent texts, reconstruct the original readings, and review their differences.

Install runtime dependencies with `python -m pip install -r requirements.txt`.

## Use

Use `-o` for compact text and `--json` for JSON. Reconstruction reads JSON at this checkpoint.

```sh
python pycomerge.py compare A.txt B.txt -o comparison.txt --json comparison.json
python pycomerge.py reconstruct comparison.json A -o recovered-A.txt
python pycomerge.py merge comparison.json decisions.json -o merged.txt
```

Decisions are JSON arrays of records containing the change ID, source letter,
and exact selected reading. Use IDs and readings from the current comparison.
An empty decisions array with `--default A` selects source A.

## Licensing

The pycomerge source code and original project documentation are licensed under
the [MIT License](LICENSE).

## Development

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

### Tested dependency versions

Verification used Python 3.12.14 on Linux x86-64, NumPy 2.3.5, SciPy 1.17.0,
RapidFuzz 4.0.1, and pytest 9.2.0. The requirements files list minimum
versions for installation. Byte-for-byte output across other dependency
combinations remains to be verified.

### Documentation files

- [README.md](README.md) — Quick start, examples, and development commands.
- [CHANGELOG.md](CHANGELOG.md) — User-visible changes and format compatibility by release.
