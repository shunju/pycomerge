# Schemas 3 and 4 formats, decisions, and HTML

The compact format is a complete reversible comparison. Shared text is
stored once, and each variant contains one positional JSON string or null
per source in A/B/C/D order:

```text
The value is {7:"21.5"|"23.8"|"22.7"} degrees.
C{8:"ₛ*"|"s"|"ₛ"} symmetry
```

A genuine empty string is `""`. Unquoted `null` means a source has no
available reading at this location; it is **not selectable**. Identical
readings are deliberately repeated to keep the positional grammar clear.

If a passage is present in at least two sources but absent in another,
a presence decision gates all the internal text:

```text
PRESENCE P012    {17:"present"|"present"|"absent"}
P012 A:5 B:7 C:- 1:1:0 0.91 42.0    The {18:"weak"|"broad"|null} spectrum.
```

The actual field separator is a tab. For a passage present in only one
source, the entire passage is a single textual variant with empty strings
in all absent slots, as before. Shared text in a partially present passage
is shared among its present sources only.

### Record grammar

Each record starts on its own physical LF-delimited line. The first header
is `pycomerge 3`; no instructions are duplicated in every file.

A passage header is followed by one line of encoded inline parts and a
blank line. Source line endings inside the encoded body remain escaped.
For example, the following passage has three physical lines, including its
blank separator. The literal `\n` belongs to the source text.

```text
P001 A:1 B:1 1:1 1.0 12.0
The red folder.\n

```

The `PREFIX`, `PRESENCE`, and `MOVE` records use tabs as shown below.

| Record | Meaning |
|---|---|
| `META <JSON object>` | Schema, source labels/digests, settings, display source/scores, optional filenames |
| `ORDER A:`, etc. | Full passage order per source |
| `BACKBONE:` | Ordered stable alignment anchors (possibly missing from particular sources) |
| `PREFIX<TAB><inline parts>` | Leading whitespace |
| `PRESENCE Pnnn<TAB><variant>` | Whole-passage presence gate |
| `Pnnn A:<range> ... <counts> <similarity> <weight><LF><inline parts><LF><LF>` | Passage record |
| `REVIEW Pnnn <JSON array>` | Uncertain alignment/order notes |
| `REJECTED <JSON object>` | Incompatible pairwise link, final passage IDs, ranges and reason |
| `MOVE Pnnn+Pnnn<TAB><variant>` | Joint placement decision, null when source unavailable |
| `RELATED Pnnn id id` | Potential paired-markup dependency |
| `GROUP id id.1 id.2 ...` | Optional repeated text changes |

A physical range is one line, an inclusive range, or `-` (absent); meaningful
line counts are colon-separated by source. In JSON, a present range is a pair
of positive integer endpoints, including both endpoints for a single line.
An absent source has range `null` and count zero. The reader checks ranges
and counts against the reconstructed text, including blank physical lines.
Similarity and weight are JSON
numbers or null. Common text escapes backslash, braces, physical CR/LF,
tabs and control characters. Variant alternatives use normal JSON string
escaping, so a pipe or brace inside quotes has no special meaning.
Use the parser instead of splitting inline strings on `|`.
Original SHA-256 digests are checked on load/reconstruction. The optional
comparison fingerprint is the SHA-256 of sorted-key compact model JSON,
including settings and filenames if present.

## Editorial decisions

Return a JSON array with records in the existing three/four-field format:
ID, source label or X, exact selected text, and optional context.

For the presence example:

```json
[
  ["17", "A", "present"],
  ["18", "B", "broad", "broad spectrum"]
]
```

Alternatively omit the passage with `[["17","C","absent"]]`. No decision for
18 is then required. If a valid choice for 18 is nonetheless supplied, the
program ignores it and warns. For a move, select an available source and
quote the exact full placement description. No move choice is required
if all members of that move group are omitted. For an incompletely omitted
group its surviving members use the chosen source's placement.

A/B/C/D text must match exactly, including whitespace. A supplied null
reading is not a valid choice. Custom X readings replace only the chosen
text span and require explicit `--allow-custom`. X cannot choose presence
or structural placement. All applied custom readings are logged with
their original alternatives. No implicit default source exists.

```sh
python pycomerge.py merge comp.txt decisions.json --allow-custom \
    --context-required -o merged.txt --warnings warnings.json
```

Context is a contiguous phrase from the selected local reading, covering
the changed text and some surrounding characters if possible. For an empty
reading it should straddle the deletion junction. If the entire part list becomes empty,
quote a complete nonempty alternative exactly instead. For presence and moves,
use a nonempty substring of the selected displayed description. For X it
must match the locally substituted reading in an available source.
Invalid provided context warns by default; `--context-required` rejects
incorrect context and requires it for applicable submitted choices. Explicit
defaults cannot satisfy strict context mode.

`--default A` (or B/C/D) fills missing applicable decisions only when that
source offers a reading; unavailable defaults are errors. If a presence
gate omits a passage, its descendants need no default. Contradictory move
choices, order cycles, unavailable order evidence, ambiguous placements,
unused choices and potential markup inconsistencies generate specific
warnings with best-effort output. The tool does not silently repair text.
All applicable selections from one source reproduce that source exactly.

A decision array may optionally be wrapped in
`{"fingerprint":"<model hash>","decisions":[...]}` to bind it to one model.

### Experimental groups

With `--group-repeated`, repeated variants with identical full alternative
vectors (including null) and the same immediately preceding/following
shared characters receive dotted IDs, e.g.:

```text
{5.1:"x"|"ₓ"|"ₓ"} ... {5.2:"x"|"ₓ"|"ₓ"}
GROUP 5 5.1 5.2
```

`[["5","B","ₓ"],["5.2","A","x"]]` sets the group default and overrides one
member. Group-level contextual evidence can come from any one member.
Explicit group decisions are expanded before conditional presence checks.

## HTML review

The default column order is AB (two), ABCA (three) or ABCD (four).
`--html-columns` can select pairs or repeat/reorder columns without
affecting the model or IDs, e.g. AC, CB, ABCA, ABCDACBD. The latter covers
all six four-source pairs with one repeated adjacency. Backbone starts
align vertically, adding whitespace rather than reordering text.
Duplicate columns show the same source with unique internal link targets.
CSS lines join matching passage headers in adjacent columns; moves are
blue. Text highlighting uses **the same n-way change IDs** throughout,
with dotted underlines for globally changed text that agrees with its
visible neighbors. Titles show available alternative readings and adjacent
differences. Whitespace markers and empty-choice glyphs are display-only.

The default fixed-width layout works without scripts. Optional JavaScript
enables Fit width and recalculates spacers/connectors. Fixed wrapping
approximates glyph cell widths; unusual font metrics and Unicode can
affect appearance. The viewer is review-only, not an interchange format.

## Schema 4 (experimental)

The compact header is `pycomerge 4`. META (or the JSON root) adds
`spans[source][passage]` only for fragments starting or ending inside a physical line, e.g. `[12,37]`.
Offsets are zero-based Unicode code points in the unmodified source,
start inclusive and end exclusive. CRLF counts as two. The prefix precedes
the first span. In source order, slices partition the remainder exactly.
A source with no split lines has an empty offset map. Derive other offsets by accumulating raw lengths in source order after the prefix. Readers check them against the selected readings and source digest.
Physical line ranges may overlap at a fragment boundary. Line counts
count nonblank lines touched within each fragment and need not sum to
the document line count. The merger inserts no separators. Inspect joins
when mixing fragments. Schema 3 still requires whole physical lines.

Schema 4 places REVIEW after optional PRESENCE, immediately before the matching
passage header. Both earlier trailing layouts remain readable.
Schema 3 keeps the blank line before REVIEW for compatibility.

### Literal corrections and objections

A fingerprint envelope can add either or both arrays. For example, with
appropriate evidence and identifiers, use these additional fields

```json
{
  "corrections": [
    {"scope":"P012","find":"C_s symmetry","replace":"Cₛ symmetry","evidence":"Point group notation"}
  ],
  "objections": [
    {"passage":"P017","quotes":{"A":"river","B":"well"},"reason":"Different sampling sites"}
  ]
}
```

With `--allow-custom`, resolve each nonempty literal exactly once within
one retained passage or an ordered list of contiguous retained passage IDs.
Use the ordinary merge before any correction, including whitespace. Prefix
whitespace is outside passage scope. Matching is case sensitive. No regex.
Trim the common prefix then suffix to determine the changed interval.
Context can overlap. Coalesce identical changes. Reject intersecting edits,
insertions inside another edit and competing insertions at one position.
Apply from the end, preserving insertions on either edge. Empty replacement
deletes the quote. Supply nonempty evidence for each change.

Objections quote one or more original sources in that passage, even where
all agree. They require a reason and hold the merge for review. They do
not revise alignments. Keep supplying the provisional decisions.
A saved report's `merge_digest` (SHA-256 of ordinary UTF-8 output) can
be copied to the envelope to reject replay after changing the choices.
The comparison fingerprint still binds the original comparison.

Use the comparison fingerprint printed by `compare` or returned in the
review report. Copy it locally when preparing a model response for
replay. Unknown envelope fields are rejected so a misspelled objection
cannot silently disappear. Store unrelated metadata separately.
