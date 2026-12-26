# pycomerge architecture

## Goal and invariants

pycomerge compares independent transcriptions of the same text and produces
a deterministic, lossless collation that can be reconciled by a person or
an LLM. No source is an original, a baseline, or an authority.

- **Correspondence before editing.** Determine which passages represent the
  same material even when they occur far apart, then identify the exact
  changes within those passages. Matching and editorial decisions are
  separate concerns.
- **Losslessness.** Both UTF-8 originals, including blank lines, line endings,
  BOMs and missing final newline, can be recovered without original files.
  SHA-256 digests validate reconstruction. Matching normalization is never
  applied to the stored text.
- **Neutrality and determinism.** A lexical orientation fixes algorithmic
  ties, even when arguments are reversed. The presentation heuristic chooses
  a readable order, not a preferred transcription. A/B labels always refer
  to input argument order.
- **Review instead of invention.** Ambiguous or weak matches are flagged;
  inconsistent structural decisions yield a best-effort result with specific
  warnings. Custom text is only accepted after explicit authorization.
- **Pragmatism.** Aim at scientific documents of roughly 100 lines / 10 kB.
  There are no separate rules for prose, headings, affiliations or tables.
  Accuracy takes precedence over interpretability and compactness, in that
  order; corpus-wide accuracy still needs evaluation. Do not treat a similarity
  score or validator as a judgment of scientific correctness.

## Module boundaries

```text
pycomerge.py                  CLI reads/writes; no collation algorithms
modules/
  model.py                     schema constants, raw I/O, variant traversal,
                               fingerprints and reconstruction
  matching.py                  segmentation, candidate scoring and packing
  textdiff.py                  inline exact diffs and markup dependency hints
  ordering.py                  backbone, groups, display order, merge order
  comparison.py                pipeline orchestration and ID assignment
  decisions.py                 decision validation and application
  compact_format.py            compact serialization, parsing and validation
  html_viewer.py               offline visualization
tests/                         unit tests by module, end-to-end CLI and examples
```

The modules form a directed acyclic dependency graph: comparison orchestrates
matching, ordering, textdiff and model; decisions uses model and ordering;
ordering uses matching's normalization and model; the compact codec uses
model; the viewer consumes a model without matching or editing it.
The CLI, generator and benchmark are entry points. Functions are preferred
over service classes. Frozen dataclasses are used for bounded typed records
(Settings, Segment, Candidate and Decision); nested dictionaries and lists
are used for the serializable model. There is no database, network call,
LLM dependency, or implicit stateful service.

## Comparison pipeline

### 1. Segment and orient

`comparison.align_passages` determines internal A/B orientation by
lexicographically comparing input UTF-8 byte streams. It reverses this
orientation back to caller labels before presentation. Identical texts
bypass fuzzy matching to avoid spurious moves in repeated lines.

`matching.segment_text` attaches consecutive blank/whitespace-only physical
lines to the preceding nonblank segment; leading whitespace is separate.
This prevents short, ubiquitous blank lines from competing for global
matches while retaining all formatting. Each segment carries physical line
bounds. Segment text is raw. `normalized` collapses whitespace only for
comparison/scoring, not for rendering or reconstruction.

### 2. Generate and select correspondences

Candidate intervals cover 1:1, 1:k, k:1 and 2:2 contiguous segment groups
(up to the configured group limit). RapidFuzz computes normalized
Levenshtein similarity s; a length-ratio bound cheaply eliminates impossible
matches before scoring. The weight is:

```text
min(normalized lengths) * s² - group_penalty * (line_count_A + line_count_B - 2)
```

Candidates below the minimum similarity/weight or nonpositive weight are
excluded. Long, strong matches earn more weight; exact short lines are not
forced anchors. Candidate position does not restrict moves.

The optimizer uses SciPy's MILP with a binary variable per candidate and
one at-most-one constraint per meaningful source segment. It maximizes the
sum of candidate weights rounded to thousandths; a bounded fractional
relative-position tie term cannot override a distinct primary optimum.
This avoids greedy conflicts between individually attractive matches.
Unselected segments become one-sided passages. Near-weight competing
counterparts and matches below the review similarity threshold generate
review notes. Complexity is bounded in candidate generation by group size
and line counts; MILP is worst-case combinatorial, not guaranteed
polynomial. Deterministic behavior is tested in the supplied environment;
exact unresolved optimizer ties across solver versions are not guaranteed.

### 3. Identify edits within the selected passages

`textdiff.diff_parts` runs SequenceMatcher with autojunk disabled on raw
character tokens, treating ASCII decimal-like numbers as a single token.
Unicode superscripts and subscripts remain individual characters. The
result alternates shared strings and exact variants. One-sided passages
are one empty/nonempty variant. A lightweight paired-markup heuristic
emits dependencies but does not parse Markdown or force decisions together.
At this stage change IDs are temporary integers.

### 4. Separate order from content

The order lists are computed independently for each source. A weighted
increasing-subsequence dynamic program in `ordering.maximum_weight_backbone`
selects the common passages that retain relative order, maximizing summed
normalized lengths across the two sources. Its standard recurrence checks
O(n²) predecessor pairs; deterministic chain tie-breaking also stores paths.
Common passages outside the backbone are moves, not deletions/insertions.
Consecutive moved passages that have the same internal order in both full
source lists form a single move decision.

The auto-presentation heuristic compares each move group with backbone
passages whose relative order is reversed. The shorter-before-longer source
receives the absolute difference in their summed normalized lengths. The
winning source determines display order; ties use lexical orientation.
One-sided passages from the other source are appended in their source order.
The user may explicitly override presentation. This is a navigation aid and
does not determine the merge order.

### 5. Finalize identifiers

`comparison.compare` remaps passage IDs to presentation order and assigns
string IDs to text changes followed by move IDs. Optional repeated-change
grouping requires identical exact alternatives and an identical immediately
preceding and following shared character; dotted occurrence IDs permit
individual overrides. Move and dependency references are remapped together.
Both originals must reconstruct exactly.

## Model and interchange

A comparison has a schema number, source digests, matcher and display
settings, leading prefix parts, passage records, per-source order,
backbone IDs, joint move records, optional dependencies and repeated groups.
A passage contains its ID, physical ranges, meaningful line counts,
matching scores/review notes and parts. A part is either common text or
a dictionary with a change ID and two exact readings. A move has one ID,
its member passage IDs and two placement descriptions.

The same model has two complete serializations: JSON and LF-delimited
compact text. Compact stores shared text once with JSON-quoted A/B
alternatives, escaped literal syntax and separate structural records.
The parser validates references, orders, groups and original digests.
It is not a generic diff patch applied to a baseline. A canonical sorted-key
JSON SHA-256 model fingerprint optionally binds decisions to that precise
comparison, including settings and IDs. See README for the full compact
grammar and CLI syntax.

The HTML view is a derived, non-editable display, not a storage format.
The columns preserve each source's original order. Fixed-width wrapped
rows provide predictable CSS connector positions without JavaScript.
Optional Fit width mode recomputes connectors with JavaScript. No SVG
or external assets are needed. The viewer highlights changed whitespace
and uses visible empty-reading markers; these glyphs are display-only.

## Editorial merge

1. `decisions.parse_decisions` validates every ID, explicit A/B/X selection,
   the exact selected text or placement description, and optional context.
   Explicit X is restricted to textual spans. Group defaults apply before
   individual overrides. Missing decisions require a deliberate fallback
   flag; there is no implicit default. Warnings include custom provenance.
2. `decisions.apply_decisions` renders all spans without normalization and
   drops empty passages. It checks paired-marker choices and passes active
   passages and selected move alternatives to the order solver.
3. `ordering.merge_order` builds precedence edges for every active pair.
   Shared order has highest priority, selected move constraints next,
   one-sided placement last. Each joint move member has the same vote.
   Contradictory move choices and cycle-producing edges are reported.
   Edges are added in deterministic order; a path test prevents cycles.
   Topological sorting uses passage IDs for remaining ties. Pairs never
   co-occurring in any version may have ambiguous placement, which is
   flagged when not implied by other constraints.
4. Concatenate the selected raw prefix and passage texts in solved order.
   Warn about missing physical line boundaries, but do not insert characters
   or otherwise repair the output. The result and warnings are separate.

A comparison reconstructed with only A choices or only B choices should
exactly equal that original. Mixed choices, unlike source reconstruction,
can create inconsistent markup or ordering; warnings are informational and
do not assert scientific validity.

## Verification and extension points

Tests are organized by responsibility: matching, textdiff, ordering,
comparison, model, compact codec, decisions, HTML and CLI. Synthetic and
current examples and independent fixtures cover moves, splits/joins, omissions, exact
number and Unicode edits. The generated examples are end-to-end regression
fixtures. The current schema is deliberately two-source; a future multi-source
design must revise how correspondence clusters, inline alternatives and
precedence constraints are formed, not just add a C field to every record.
