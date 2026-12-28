# pycomerge 0.3 architecture

## Goals and design priorities

pycomerge compares independent transcriptions or related editions and produces
a deterministic, lossless collation that can be reconciled by a person or
an LLM. No source is treated as an original, a baseline, or an authority.
The current implementation supports two to four sources.

- **Correspondence before editing.** Determine which passages represent the
  same material even when they occur far apart, then identify the exact
  changes within those passages. Matching and editorial decisions are
  separate concerns.
- **Losslessness.** All UTF-8 originals, including blank lines, line endings,
  BOMs, trailing whitespace and missing final newlines, can be recovered
  without the original files. SHA-256 digests validate reconstruction.
  Matching normalization is never applied to the stored text.
- **Neutrality and determinism.** A lexical orientation fixes algorithmic
  ties independently of input argument order, within the reproducibility
  bounds of the solver. The presentation heuristic chooses a readable
  order, not a preferred transcription. Source labels (A–D) always refer
  to input argument order.
- **Pragmatism.** No separate rules for prose, headings, affiliations or tables.
  Accuracy takes precedence over interpretability and compactness, in that order.
  Inconsistent structural decisions yield a best-effort result with specific
  warnings. Custom text is only accepted after explicit authorization.
  Ambiguous or weak matches are flagged.

## Module boundaries

```text
pycomerge.py                  CLI reads/writes; no collation algorithms
modules/
  model.py                     schema constants, raw I/O, source labels,
                               variant traversal, decision index,
                               fingerprints and reconstruction
  matching.py                  segmentation, candidate scoring and pairwise packing
  clustering.py                pair comparisons and ranked link reconciliation
  textdiff.py                  inline exact diffs and markup dependency hints
  ordering.py                  stable set, move groups, display and merge order
  comparison.py                pipeline orchestration and ID assignment
  decisions.py                 decision validation, presence gates and application
  compact_format.py            compact serialization, parsing and validation
  html_viewer.py               offline aligned visualization
tests/                         unit tests by module, end-to-end CLI and examples
```

The modules form a directed acyclic dependency graph: comparison orchestrates
matching, clustering, textdiff, ordering and model; clustering uses matching;
decisions uses model and ordering; ordering uses matching's normalization and model; the compact codec
uses model; the viewer consumes a model without matching or editing it.
The CLI, example generator and benchmark are separate entry points.

Functions are preferred over service classes. Frozen dataclasses are used
for bounded typed records (e.g. Settings, Segment, Candidate, Link and
Decision); nested dictionaries and lists are used for the serializable model.
Both schemas share a pipeline. Schema 4 adds validated character spans only for shared physical lines. Unsplit comparisons remain schema 3.
There is no database, network call, external LLM dependency or implicit
stateful service.

## Comparison pipeline

### 1. Segment and orient

Sources are ranked lexicographically by their complete UTF-8 byte streams
for internal computational orientation. Caller labels remain unchanged.
Pair orientation and ranking ties use content order, not argument order.
Exact duplicate sources bypass fuzzy matching for their pair to avoid
spurious moves in repeated identical lines.

Segmentation attaches consecutive blank/whitespace-only physical lines to
the preceding nonblank segment; leading whitespace is separate. This
prevents short, ubiquitous blank lines from competing for global matches
while retaining all formatting. Each segment carries physical line bounds.
Segment text is raw. Normalization collapses whitespace only for matching
and scoring, not for rendering or reconstruction.

### 2. Generate and select pairwise correspondences

Candidate intervals cover 1:1, 1:k, k:1 and 2:2 contiguous segment groups
(up to the configured group limit). RapidFuzz computes normalized
Levenshtein similarity s in ordered, shape-filtered candidate pools.
The scorer applies the configured cutoff. The weight is:

```text
min(normalized lengths) * s² - group_penalty * (count_a + count_b - 2)
```

Here count_a and count_b are the numbers of meaningful segments in the two
intervals. Candidates below the minimum similarity/weight or with nonpositive
weight are excluded. Long, strong matches earn more weight; exact short
lines are not forced anchors. Candidate position does not restrict moves.

The optimizer uses SciPy's MILP with a binary variable per candidate and
one at-most-one constraint per meaningful source segment. It maximizes the
sum of candidate weights rounded to integer thousandths; a bounded fractional
relative-position tie term cannot override a distinct primary optimum.
This avoids greedy conflicts between individually attractive matches.
Near-weight competing counterparts and matches below the review similarity
threshold generate review notes. Unselected segments remain available for
reconciliation across other pairs.

Candidate generation is bounded by group size and line counts; MILP is
worst-case combinatorial, not guaranteed polynomial. Deterministic behavior
is tested in the supplied environment; exact unresolved optimizer ties across
solver versions are not guaranteed to resolve identically.

### 3. Reconcile correspondences across sources

For n sources there are n(n-1)/2 pair optimizations, at most six. A Link
contains the two source labels, interval candidate and review notes.
Initially all segments form singleton clusters. In descending pair weight,
with deterministic content-rank ties, attempt to union all clusters touched
by an accepted link.

The resulting cluster must contain one contiguous interval per represented
source, with no gaps and at most max_group segments. The link itself provides
concrete expansion evidence; no unrelated segments are added. Normalized
similarities of the full intervals are checked for every represented source
pair, not just the candidate endpoints. The minimum (default) or arithmetic
mean of these similarities must meet the same min_similarity cutoff. The mean
policy may admit below-threshold members and explicitly flags each one.

Rejected unions retain source line ranges, weight, similarity, reason and
references to the eventual distinct clusters. If later legal unions reconcile
the link endpoints, the earlier rejection is suppressed. Unassigned segments
remain separate passages. For two sources, the pairwise packing determines
the correspondences directly.

This is deterministic ranked reconciliation, not an optimal n-way packing.
A locally accepted first link can prevent a better joint grouping. The cutoff
and raw markup differences can fragment real correspondences; the rejection
records make these limitations reviewable rather than hiding them.

### 4. Identify edits within the selected passages

For each cluster, use the exact concatenated reading of every represented
source. The two-reading case uses SequenceMatcher with autojunk disabled
and lexical orientation. For three or four readings, choose a local medoid
by minimizing the sum of Levenshtein distances over character/number tokens,
with lexical raw-byte ties. The medoid is a computational pivot, not an
editorial selection; different passages may have different medoids.
ASCII decimal-like numbers are treated as single tokens. Unicode superscripts
and subscripts remain individual, distinct characters.

Align each nonpivot source to the pivot tokens. Collect changed intervals and
merge connected overlapping edit ranges. Insertions at the same pivot boundary
combine; insertions at consuming edit boundaries remain separate unless
interior to another overlapping range. Each region is rendered from its
source edits plus unchanged pivot tokens. Emit equal strings once and exact
differing readings in per-source slots. Verify every represented reading.
Local overlaps can yield coarser variants than an editor would prefer;
explicitly authorized custom text (X) remains available.

A passage represented by only one source is one text variant with empty
readings for absent sources. A passage represented by at least two but fewer
than n sources has a presence gate; its internal variants use null for
unavailable sources, distinct from an available empty reading. Shared strings
implicitly apply only to represented sources. A lightweight paired-markup
heuristic emits dependency hints but does not parse Markdown or force
decisions together. At this stage change IDs are temporary.

### 5. Separate order from content

Source order lists are computed independently for every source. An inversion
graph connects two passages if two sources containing both disagree on their
relative order. A maximum-weight independent set of matched (multi-source)
passages gives the stable set (backbone). Passage weights are proportional
to average normalized reading length, represented as positive integers scaled
by 12 so weights do not depend on the number of sources present.

For two sources this is the equivalent weighted increasing-subsequence
dynamic program: the standard recurrence checks O(n²) predecessor pairs
for n eligible passages, with paths retained for deterministic chain
tie-breaking. For more than two sources the SciPy MILP infrastructure is used,
with one variable per eligible passage and one at-most-one constraint per
inversion. Deterministic content-ranked IDs break ties within the solver's
reproducibility bounds.

Partial coverage can yield a precedence cycle even with no direct inversion
(A: X before Y, B: Y before Z, C: Z before X). Build the stable precedence
graph, identify actual cycle members, demote a minimum-weight member and
flag ambiguity until the anchors admit a topological order. Demotion for a
cycle alone is a layout/numbering adjustment, not an inferred conflicting
move. Every inverted pair has at least one endpoint outside the stable set.

Matched, inverted off-backbone passages are moves, not deletions/insertions.
Move groups are maximal runs of such passages that are consecutive in all
containing sources and share the same source availability. Their alternatives
record anchor brackets and positions; unrepresented source placements are null.

The auto-presentation heuristic compares moved sections with stable anchors
whose observed relative order conflicts. Sources putting the shorter first
receive the length difference, using lengths averaged across present readings
and scaled by the number of sources. The highest-scoring source determines
the display order; ties use lexical content order. Its passage order is
preserved. Missing passages can be inserted at unanimous adjacent stable
brackets or appended in deterministic initial cluster order. Differing
brackets generate an ambiguous presentation-placement warning.

Explicit source overrides (A–D, as available) and lexical mode are also
supported. Presentation order is a navigation and numbering aid; it does not
determine the editorial merge order or privilege a source's readings.

### 6. Finalize identifiers

Remap passage IDs to presentation order and assign final string IDs. Prefix
variants come first; presence gates precede their related internal text
decisions; move decisions follow textual choices. Optional repeated-change
grouping requires identical complete alternative vectors and identical
immediately preceding and following shared characters. Dotted occurrence
IDs permit individual overrides.

Move, dependency, group and rejected-link references are remapped together.
Every original source must reconstruct exactly from the completed model.

## Model and interchange

The version-3 comparison model contains source digests and optional names,
matcher and display settings, raw leading prefix parts, passage records,
per-source orders, stable IDs, presence and joint move records, rejected
links, markup dependencies and repeated groups. A passage contains its ID,
physical ranges, meaningful line counts, aggregate similarity, sum of selected
link weights, review notes and inline parts. A part is either shared text
or a record with a change ID and exact per-source alternatives, including
null for unavailable readings where applicable. A move has one decision ID,
its member passage IDs and per-source placement alternatives.

The same model has two complete, self-contained serializations: JSON and
LF-delimited compact text. The compact codec stores shared text once and
represents the model using positional JSON values and structural records.
It is not a generic diff patch applied to a baseline. Loading validates
source coverage, variant availability, unique IDs, presence and move support,
groups, source orders and backbone constraints, structural references and
original UTF-8 digests. A canonical sorted-key JSON SHA-256 model fingerprint
can bind decisions to that precise comparison, including settings and IDs.
Each compact passage has a metadata line, an encoded body line, and a blank
separator. Source line endings inside the body remain escaped. See
[FORMAT.md](FORMAT.md) for the compact grammar and [README.md](README.md) for CLI syntax.

### HTML visualization

The standalone HTML view is a derived, non-editable display, not a storage
format. Each column preserves its source's original passage order. A custom
column sequence is purely presentation; the default ABCA sequence for three
sources covers all three adjacent source pairs. Repeated source columns share
source-based positions but have separate DOM IDs.

Compute fixed-width monospace display row heights, then walk stable anchors
in topological order, inserting spacer rows up to the maximum current height
across participating columns. The anchor starts align while moved passages
retain their actual order. Adjacent gutters use CSS connector lengths and
angles computed from those positions. No SVG or external assets are needed.
Variant highlighting is n-way; tooltips expose adjacent differences. Changed
whitespace and empty-reading markers are visible; these display glyphs do not
change the source text.

The fixed-width HTML works independently of JavaScript. An optional script
recomputes spacer heights and connector geometry using DOM measurements
after resizing or fitting the display width.

## Editorial merge

1. **Validate decisions.** Reject unknown or duplicate IDs, nonmatching source
   text, unavailable selections and unauthorized X substitutions. Validate
   explicit source choices against the recorded readings or placement
   descriptions, and validate any supplied context. Strict mode requires
   evidence for applicable submitted records. X is restricted to textual
   spans. Expand group defaults before individual overrides. Missing decisions
   require a deliberate fallback setting; there is no implicit default.
2. **Resolve presence and text.** Resolve presence gates first, then applicable
   textual choices. Warn about valid but unused choices for omitted content.
   Explicit defaults apply only if the chosen source offers the required
   reading. Record custom substitutions and fallback use. Apply selected
   readings to the prefix and passages without normalization, drop inactive
   or empty passages and check paired-marker choices.
3. **Resolve moves and merge order.** Apply move choices for surviving passages.
   For every active pair, build precedence edges from invariant multi-source
   observed order first, compatible selected move votes next, and unambiguous
   single-source placement last. A source lacking either member casts no
   vote; members of a joint move share its choice. Contradictory or unresolved
   votes use deterministic passage-ID fallback with a warning. Add edges in
   priority order, using a path test to reject cycle-producing edges. Topological
   sorting uses passage IDs for remaining ties. Pairs never co-occurring in
   any source are flagged if no relative order is implied by other constraints.
4. **Render.** Concatenate the selected raw prefix and active passage texts
   in solved order. Warn about missing physical line boundaries, but do not
   insert characters or otherwise repair the output. The result and warnings
   are separate.

Selecting a single source consistently should reproduce that original
exactly, including its order and formatting. Mixed choices, unlike source
reconstruction, can produce inconsistent markup or ordering; the tool reports
such inconsistencies rather than silently changing the selected readings.

## Verification and limitations

Tests are organized by responsibility: matching, clustering, textdiff,
ordering, comparison, model, compact codec, decisions, HTML and CLI. Synthetic
and independent fixtures cover moves, splits/joins, omissions, duplication,
exact number and Unicode edits, inline overlaps, absence versus null, pair
optimization, transitive rejection and mean acceptance, context and group
decisions, cycle handling, permutation symmetry, codec validation, HTML
structure and spacer geometry, CLI behavior and output regeneration.
Generated examples are end-to-end regression fixtures.

Real transcriptions stress markup differences, moves, omissions, duplication
and model artifacts. Different fixed-width line breaks and repeated identical
lines can still lead to missed or ambiguous correspondences. The benchmark
separately measures pairwise matching and reconciliation overhead. Pairwise
optimality does not imply optimal n-way
clustering, and successful source reconstruction does not establish that
the chosen correspondences are accurate. A real-browser visual review and
systematic corpus accuracy evaluation remain necessary.

### Matching units

Line and paragraph modes share the same candidate and clustering pipeline.
Paragraph starts follow blank lines, including whitespace-only separators.
Neither mode normalizes raw bytes. Schema 3 counts nonblank physical lines
inside each passage independently of the number of matching units.

For two readings every shared passage has positive weight. A shared
passage outside the maximum-weight common subsequence must invert with
an anchor, otherwise it could be inserted to increase the weight.
This avoids building the inversion graph for two-source comparisons.

### Context pass

For competing 1:1 links only, unique exact singleton matches in the first
solution provide contextual support at offsets ±1 and ±2 (weights 2 and 1).
Repeat set packing once if supported. The maximum objective bonus is five
or 30% of shorter length, whichever is less. It does not change candidate
eligibility, reported lexical weights, similarity or ambiguity diagnostics.

### Interrupted paragraphs

Before candidate generation, optional boundaries.py indexes unique runs
of four words in eligible prose. An interrupted witness must provide an
ordered chain of long readings separated by 1–8 segments. Internal anchors
predict word boundaries. Sentence punctuation offers competing cuts.
Require a unique best score at each cut and at least .90 normalized
Levenshtein similarity for every flank against a reading of 40 or more
characters. Reject conflicting proposals. BoundaryPolicy collects these
experimental defaults. The greedy search can miss a globally better cut.
Preserve whitespace on the left and derive physical ranges from raw text.
This remains a pre-pass and can miss repeated or heavily edited prose.

### Markdown row matching

With `--markdown-tables`, the parser recognizes pipe headers followed by a dash separator. Pair blocks
by a unique case-folded caption plus sorted column names. Restrict candidates
for those blocks to the corresponding rows' table. Match individual rows
using the normal optimizer. Continue identical headers after page markers,
and reassemble a wrapped pipe row when its closing delimiter is on the
continuation. Unrecognized or ambiguous identities fall back to lexical
matching. This heuristic does not parse the full Markdown grammar.

Decision rendering preserves an ordered map of retained passage IDs to
text until merge completes. corrections.py uses that map to validate
proposals against one snapshot. A pending review exception carries the
audit to the CLI without emitting a partially corrected document.

Retrying rejected cluster links purely to reduce their total rejected
weight can trade away row identity. In the survey's eighth table one
witness transposes two field samples. A retry put both back in position
against three other witnesses, introducing six wrong pairings. The
regression checks station identity directly. Keep reconciliation greedy
until an alternative also protects those identities.
