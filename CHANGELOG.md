# Changelog

## Changes since 0.3.0

- [Format] Keep REVIEW inside its passage block in schema 4.
- [Example] Store the survey readings, intervening prose and row key.
- [Example] Apply editorial corrections to the Jin replay and review notes.
- [Benchmark] Report matched percentages and rename unmatched counts.
- Batch candidate scoring and index alternatives by matching interval.
- [Feature] Match rows independently with --markdown-tables.
- Add a four-reading water survey benchmark with known row identities.
- Add --adaptive matching with sparse schema 4 fragment offsets.
- Resolve competing repeated passages using distinctive neighbours.
- Replay Jin editorial decisions in both modes with and without fragments.
- Accept the exact omitted reading as evidence for whole-passage deletion.
- Avoid redundant inversion scans and chain copies for long comparisons.
- Report stage times, peak memory and pairwise character coverage.
- Compare blank-line-separated paragraphs with --segmentation paragraph.
- Reject shared output paths and require opt-in to overwrite an input.
- all commands: Write output files to temp. staging directory and replace atomically. Report output progress before and after file write.
- `merge`: Print warnings before writing output files.
- Expand CLI help and add a command guide with a worked merge tutorial.
- Validate comparison source ranges, line counts and finite matching settings.
- Guide users to a compatible release when a comparison schema is unsupported.

## 0.3.0

- Reconcile pairwise alignments across multiple sources, with minimum and mean similarity modes and rejected-link diagnostics.
- Compare two to four readings in the CLI and reconstruct or merge from schema 3 JSON or compact text. Regenerate schema 2 comparison files from the original inputs.
- Review multi-source alignments in an offline HTML viewer with configurable columns.
- Add the NIST checklist and a chapter-length Frankenstein edition comparison, with a separate opt-in benchmark using the full books.

## 0.2.0

- Group moved passages and apply revised editorial decisions in the schema 2 model. Schema 1 files require regeneration.
- Read and write lossless compact comparisons and convert between compact text and JSON.
- Render two-column offline HTML comparisons.

## 0.1.0

- Align two inputs and reconstruct them exactly from a schema 1 comparison.
- Apply individual editorial choices through the merge command.
