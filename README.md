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
on its own. Source labels follow the order of the input files. The default is schema 3. Experimental `--adaptive` writes
schema 4 only for passages sharing a physical line. Regenerate comparisons from the source texts when moving from
schema 2.

## Examples

- [Jin compact comparison](examples/output/Jin2023-4.txt) shows independent OCR and model readings of a scientific excerpt. [HTML](examples/output/Jin2023-4.html) · [JSON](examples/output/Jin2023-4.json)
- [NIST compact comparison](examples/output/nist-4.txt) shows independent OCR and model readings of a technical checklist. [HTML](examples/output/nist-4.html) · [JSON](examples/output/nist-4.json)
- [Frankenstein compact comparison](examples/output/frankenstein.txt) compares the full creation chapter in the 1818 and 1831 editions, volume I, chapter IV and chapter V respectively. Original line breaks are preserved. Around the bookkeeping passage, a revision shifts the line wrapping and the matcher misses some passages with nearly identical wording. [HTML](examples/output/frankenstein.html) · [JSON](examples/output/frankenstein.json)

To use the HTML viewer from GitHub, download the HTML file and open it locally
in a browser. The [workshop tutorial](DOCUMENTATION.md#workshop-tutorial) walks
through making your own comparison and merging selected readings.

Source provenance and reuse terms are documented in [examples/SOURCES.md](examples/SOURCES.md).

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
- [DOCUMENTATION.md](DOCUMENTATION.md) is the command reference and worked editorial workflow.
- [ARCHITECTURE.md](ARCHITECTURE.md) explains the module boundaries and algorithms.
- [FORMAT.md](FORMAT.md) documents the compact representation, editorial decisions, and viewer.
- [CHANGELOG.md](CHANGELOG.md) records changes and format compatibility by release.
- [examples/SOURCES.md](examples/SOURCES.md) records the inputs, attribution, and reuse terms.
- [examples/PROMPT_EXAMPLE.md](examples/PROMPT_EXAMPLE.md) illustrates a prompt for producing editorial decisions.

Use `python benchmark.py --profile` for one JSON record per case. Add
`--full-books` for the two editions or `--segmentation paragraph` for
blank-line matching. Times are seconds. Generation and solver are contained
in pairwise time. Total excludes diagnostics. Longest reports raw segment
lengths before optional `--adaptive` cuts. Peak KiB reports the cumulative
process high-water mark on Linux/macOS, null elsewhere. Run one fresh process
per full-book measurement for comparable memory values. For each pair, exact Unicode characters in a minimum-edit alignment
within corresponding passages count once in backbone, moved, or other
(prefix and remaining passages). `unmatched_left` and `unmatched_right` include substitutions,
whitespace and unpaired material. Each source length equals shared plus
its own unmatched count. This measures coverage, not correctness. Repeated
text can match the wrong occurrence. Compare against known correspondences.

### Markdown stress test

Run `python water_report.py` to score four fictional
readings of a ten-table survey and compare their row links. Regenerate with
`python examples/water-report/generate.py` only when updating fixtures. The key stays outside the inputs.
Each pair of source rows in one passage counts as a possible link.
A whole-table passage therefore produces many ambiguous row pairs,
not necessarily wrong text. Wrong-table counts detect leakage between
similar surveys. Inspect the exported readings for cell edits and units.

In the profile, left and right follow the two source labels in the pair.
`left_matched_pct` and `right_matched_pct` divide shared characters by each
source's length, rounded to two decimals (null for an empty source).

### Editing the examples

Several tests use the exact bytes and filenames in `examples/`. Copy files
to a working directory before experimenting. Changing a reading can change
passage coordinates, change IDs and the comparison fingerprint. Keep edits
to the originals only when updating the corresponding regression examples.

### Testing a local retry

Run `python benchmark.py --full-books --segmentation paragraph --config benchmarks/local.json`.
This separate experiment preserves existing links and proposes review-only
pairs between consecutive backbone anchors. It skips intervals containing moves.
JSON version 1 takes ordered passes with required `min_similarity`, optional
`max_group` (1), `max_segments` per side (32) and `repeat` (1). Repetition
stops on no additions. Each subsequent pass sees the remaining intervals.
Crossing proposals prevent further subdivision of that interval.

The separate book key uses inclusive physical ranges from the narrative
chapter openings, two disputed title matches and seven reported prose gaps.
A null target marks a new heading. Partial overlap is reported separately.
These are diagnostic cases used during development. Scores say nothing
about false links outside those ranges. Check the full candidate list.

The independent `context` diagnostic reopens short labels (up to 48
characters) between shared long readings (at least 120 characters).
It uses unique first or longest words in the same interval and skips
conflicting alternatives. Its scores simulate replacing incident links
only. These exploratory limits and features were tried on the book itself.
Do not infer accuracy on other works or automatically accept the proposals.
For example, the open interval before the first long anchor can pair
a London imprint with a London dateline. Matching a shared word alone
does not establish the same editorial function.

External scripts may supply `--hints anchors.json` with `--config`.
Use `{"sources":["digest A","digest B"],"anchors":[[[490,491],[704,705]]]}`
with the two actual SHA-256 values from the report. Each pair must identify
two complete unmatched paragraphs in the same available gap. Reused,
crossing and stale anchors fail. The seeded score includes supplied links
and is reported separately from the baseline. Keep hints independent of
the answer key. No script is executed by the benchmark.

Override these diagnostic lengths with an optional top-level
`"context":{"short":48,"long":120}` in the configuration file.
Both limits are positive integer character counts with short below long.
The result records the effective limits.
