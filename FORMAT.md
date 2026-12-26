# Schema 2 compact grammar and matching

This checkpoint writes a schema 2 JSON comparison. It can also emit the compact view described here. The next checkpoint adds the compact reader and conversion.

Each record starts on its own physical LF-delimited line. The compact model
does not repeat instructions, only data.

A passage header is followed by one line of encoded inline parts and a
blank line. Source line endings inside the encoded body remain escaped.

For example, the following passage has three physical lines, including its
blank separator. The literal `\n` belongs to the source text.

```text
P001 A:1 B:1 1:1 1.0 12.0
The red folder.\n

```

| Record | Meaning |
|---|---|
| `pycomerge 2` | Format marker |
| `META <JSON object>` | Schema, source digests, matcher and presentation settings |
| `ORDER A:`, `ORDER B:` | Complete passage ID sequence for each original |
| `BACKBONE:` | Maximum-weight stable passage sequence |
| `PREFIX<TAB><inline parts>` | Leading blank/whitespace text |
| `Pnnn A:<range> B:<range> <counts> <similarity> <weight><LF><inline parts><LF><LF>` | Passage with physical line ranges, meaningful line counts and alignment scores |
| `REVIEW Pnnn <JSON array>` | Low-confidence or ambiguous alignment warning |
| `MOVE Pnnn+Pnnn<TAB>{id:"A position"\|"B position"}` | Single placement decision for the listed passages |
| `RELATED Pnnn id id` | Potential paired-markup dependency |
| `GROUP id id.1 id.2 ...` | Experimental repeated-change members |

A range is one physical line number, an inclusive range, or `-` (absent).
Counts are `A:B`; scores are JSON numbers or `null`.
Inline common text is literal except for `\\`, `\{`, `\}`, `\n`, `\r`,
`\t`, and `\uNNNN` escape sequences. A variant is
`{id:"A reading"|"B reading"}`, using standard JSON string escapes. Only
unescaped braces delimit a variant; pipe inside a JSON string is literal.
To parse, use `compact_format.parse_compact` or `load_model`, not a split
on pipe or brace. The parser verifies structure and original source digests.
Similarity scores refer to normalized matching text, not to raw edit spans.

## Matching

Global nonblank-line and bounded adjacent split/join candidates are scored by
RapidFuzz Levenshtein similarity and text length. SciPy MILP selects a
maximum-weight non-overlapping candidate set. Exact matches are not forced as
anchors. Blank/whitespace-only physical lines are attached to the preceding
nonblank line, or retained in the prefix. A maximum-weight ordered backbone
distinguishes moves; character-level diff runs after alignment and groups
ASCII numeric tokens such as decimal numbers, while treating Unicode
subscripts/superscripts separately.

All original matching flags remain available (see `compare --help`):

| Flag | Default |
|---|---:|
| `--min-similarity` | 0.75 |
| `--min-weight` | 0 |
| `--max-group` | 3 |
| `--group-penalty` | 4 |
| `--ambiguity-margin` | 0.05 |
| `--review-similarity` | 0.85 |

Thresholds need corpus calibration. No special treatment of prose, headings,
affiliations or tables. The solver is not guaranteed polynomial time, but the
included 10 kB stress benchmark is small in practice.
