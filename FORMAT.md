# Schema 1 representation and alignment

### Compact view

- `P001`, etc. are stable passage IDs, separate from numbered decision IDs.
- The two ORDER lines show complete passage order in each source. Passage IDs
  absent from a version do not appear in that version's ORDER.
- Each passage header gives inclusive **physical line** ranges in A and B
  (trailing blank lines are included). A dash signifies absence. For group
  matches the header additionally gives meaningful-line counts, e.g. (1:2).
- An inline variant has syntax `{number:"A reading"|"B reading"}`. JSON string
  quoting protects literal quotes, vertical bars, backslashes, tabs, and
  newlines. An empty reading is represented as `""`.
- Shared text appears once. In shared text, backslash, braces, tab and CR are
  escaped; actual LF line breaks are retained. The human view uses additional
  separator line breaks for readability; it is **not the archival format**.
  Do not parse it as original text or use it for byte-exact reconstruction.
- `MOVE P003 {29:"..."|"..."}` is an independent choice of placement. Both
  bounding stable passages and immediate neighbours are given, with position
  and count for context.
- `REVIEW` indicates an ambiguous or below-review-threshold match.
- `RELATED` flags a possible paired-delimiter dependency, without enforcing
  joint selection.
- A leading whitespace-only prefix is represented separately when present.

### JSON schema (version 1)

The JSON model is intentionally simple and inspectable:

| Key | Meaning |
|---|---|
| schema | Model format version, currently 1 |
| canonical_side | Input used only for deterministic numbering/ties |
| sources | SHA-256 byte digests indexed by A/B |
| settings | Comparison configuration |
| prefix | Shared strings and numbered alternatives for leading blank text |
| passages | Array of passage records |
| order | List of passage IDs in A and B |
| backbone | IDs of the selected order-preserving shared subsequence |
| moves | Array of numbered A/B placement choices |
| dependencies | Paired markup choice IDs and passage ID |

Each passage record contains `pid`, `lines` (inclusive physical ranges, or null),
`line_counts` (nonblank counts), `similarity` and `weight` (null when one-sided),
`review` (strings), and `parts`. Shared strings within parts are copied to both
versions; a variant object is `{"id": 1, "A": "...", "B": "..."}`. Textual
variants and move decisions share one unique numeric ID namespace. A move
record has `id`, `passage`, and the A/B evidence strings.

To reconstruct: choose the appropriate prefix variants, then iterate that
version's `order` and concatenate its selected parts without adding a single
character. Byte digests verify the result.

## Algorithm and design choices

1. **Segment losslessly.** Strict UTF-8 decoding; physical CR/LF/CRLF preserved.
   Blank and whitespace-only lines are excluded from matching and attached to
   the preceding meaningful line; leading blanks remain a prefix. All content
   and whitespace are kept. Markdown lines, headings, tables, author lines
   and ordinary prose use the same matcher. No semantic change categories.
2. **Generate candidates.** Compare all individual meaningful lines globally.
   Also consider contiguous 1:2, 2:1, 1:3, 3:1 and 2:2 groups (configurable).
   Collapse whitespace for scoring only, preserving case, scientific notation
   and Unicode distinctions. A cheap length bound rejects candidates before
   edit distance. RapidFuzz computes normalized Levenshtein similarity
   (s = 1 - d / max(length_A,length_B)).
3. **Select globally.** Candidate weight is
   `min(length_A,length_B) * s**2 - group_penalty*(count_A+count_B-2)`.
   Enforce both minimum similarity and minimum weight. Solve weighted set
   packing with SciPy's MILP, selecting candidates with no overlapping lines.
   A line can remain unmatched. No greedy irreversible matches. Integerized
   scores dominate a small positional tie preference; this helps repeated
   passages without forbidding moves. Identical input uses exact identity
   matching directly. All candidate groups compete in the same objective.
4. **Flag review cases.** A chosen match is flagged if its similarity is below
   the review threshold, or an alternate counterpart on the other side (using
   the same group on this side and a disjoint group on the other side) has
   weight within the configured margin. This is a local uncertainty heuristic,
   not a probability or a comparison of complete alternative global optima.
5. **Establish backbone.** Find the maximum-weight increasing subsequence of
   matched groups, in O(n²), weighting by total normalized character count from
   both versions. Remaining shared groups are marked moved. Insertions do not
   by themselves count as moves. Multiple adjacent moved groups remain
   separate decisions; the algorithm does not claim to know which historical
   editing operation actually occurred.
6. **Diff within matched groups.** Python's SequenceMatcher operates on
   character tokens, with ASCII numeric runs/decimal-like numbers held
   together, and autojunk disabled. Shared content appears once; differences
   keep both readings. Numeric grouping is syntactic, not semantic; subscript
   and superscript characters remain independent characters. One-sided
   passages receive one decision for their entire raw text.
7. **Merge best-effort.** Read selected text alternatives and derive order from
   pairwise precedence. Unchanged common order has priority over chosen move
   order, which has priority over one-sided passage placement. Conflicting
   move votes use canonical ID order; a conflicting edge that would create a
   cycle is dropped with a warning. A topological sort with canonical ID
   tie-breaking yields the final order. Incompatible paired markup choices,
   unclear relative placement of retained one-sided passages, missing line
   separators and incorrect evidence also generate specific warnings.
8. **Guarantee reconstruction.** Every comparison reconstructs both input
   texts and checks equality. JSON loading verifies both digests. Tests also
   choose every A and every B decision and check exact bytes.

### Version neutrality and reproducibility

Input UTF-8 bytes are lexicographically ordered internally solely to provide
stable IDs and ties. Output labels always follow the user-supplied argument
order. Swapping the arguments flips A/B alternatives and ranges, while
preserving IDs and inferred correspondences. Canonical ordering does not
select any editorial reading. This gives repeatability in the tested software
environment; exact solver ties across SciPy/HiGHS versions are not guaranteed.

### Configuration

Pass settings to the `compare` command, e.g.:

```sh
python pycomerge.py compare examples/synthetic_A.txt examples/synthetic_B.txt \
  --min-similarity 0.80 --min-weight 2 --max-group 3 \
  --group-penalty 4 --ambiguity-margin 0.05 --review-similarity 0.85 \
  -o comparison.txt --json comparison.json
```

| Option | Default | Effect |
|---|---:|---|
| min-similarity | 0.75 | Hard normalized similarity floor (0–1) |
| min-weight | 0.0 | Hard weighted-score floor |
| max-group | 3 | Maximum contiguous line count on either side (1–5); many:many limited to 2:2 |
| group-penalty | 4.0 | Cost of each additional line beyond 1:1 |
| ambiguity-margin | 0.05 | Relative alternative weighted-score margin |
| review-similarity | 0.85 | Flag (not reject) matches below this similarity |

Exact identical documents bypass fuzzy thresholds. Decreasing the group
penalty can help very short split/join cases, but may encourage overgrouping.
These defaults are preliminary, not calibrated for a large corpus.
