# pycomerge CLI guide

pycomerge compares independent transcriptions or related editions, recovers
each original input, and applies editorial decisions to produce a merged text.
See the [README](README.md) for installation. Run the commands below from the
repository root. Each subcommand has its own `--help`.

- [Workshop tutorial](#workshop-tutorial)
- [Command reference](#command-reference)
- [Output files, progress, and errors](#output-files-progress-and-errors)

## Workshop tutorial

You can start with your own files. If this is your first comparison, start
with [workshop-a.txt](examples/workshop/workshop-a.txt) and
[workshop-b.txt](examples/workshop/workshop-b.txt). Their differences are small and
easy to check. Your own files may have ambiguous matches, moved passages, or
changed line wrapping that need more review.

### 1. Compare the notices

```sh
mkdir -p workshop-output
python pycomerge.py compare examples/workshop/workshop-a.txt examples/workshop/workshop-b.txt \
  -o workshop-output/comparison.txt \
  --json workshop-output/comparison.json \
  --html workshop-output/comparison.html
```

The program assigns A to the first file and B to the second. The compact text
and JSON contain the comparison. The HTML file is an offline viewer. Open it
in a browser to inspect the passages side by side, and use the compact file
in a text editor to copy the exact alternatives into your decisions.

Each compact inline change has an ID followed by alternatives in source-label
order. In `{2:"12"|"13"}:00`, for example, change 2 offers `12` from A and
`13` from B. The shared `:00` follows the change.

### 2. Check the facts as the organiser

The workshop and all evidence here are fictional. You are the organiser
reconciling two draft notices before sending the final one.

| Detail | Evidence you check | Decision |
| --- | --- | --- |
| Schedule | The trainer replies that the workshop runs from 09:00 to 12:00. | Keep the 12:00 finish from A. Both already start at 09:00. |
| Venue | The room reservation confirms room 234 in the main building. | Use the room from B. |
| Trainer | The trainer's written quotation spells the name Max Mustermann. | Keep the spelling from A. |

pycomerge supplies the differences. You decide which readings the evidence
supports. One fact can span several change IDs. Here the matching algorithm
shares the `a` between `tba` and `main`, so the room needs two choices from B.

### 3. Record and apply your decisions

Save this JSON array as `workshop-output/decisions.json` in a text editor.
Each entry gives the change ID, the source label, and the exact selected text.

```json
[
  ["1", "A", "n"],
  ["2", "A", "12"],
  ["3", "B", "234 (m"],
  ["4", "B", "in building)"]
]
```

```sh
python pycomerge.py merge workshop-output/comparison.txt workshop-output/decisions.json \
  -o workshop-output/merged.txt --warnings workshop-output/warnings.json
```

Open the merged notice. Check that the trainer is **Max Mustermann**, the
hours are **09:00 to 12:00**, and the venue is **room 234 (main building)**.
The agenda should be intact, and the warnings file should contain `[]`.
When working with your own files, review any warnings and check the whole
merged document, including placement and omissions, before sharing it.

For a stricter check, save the following as
`workshop-output/decisions-with-context.json`. The fourth field quotes a
local phrase containing the selected text. In a real workflow you can keep
your evidence for choosing a reading in separate editorial notes.

```json
[
  ["1", "A", "n", "Max Mustermann"],
  ["2", "A", "12", "to 12:00"],
  ["3", "B", "234 (m", "room 234 (main building)"],
  ["4", "B", "in building)", "room 234 (main building)"]
]
```

```sh
python pycomerge.py merge workshop-output/comparison.txt workshop-output/decisions-with-context.json \
  --context-required -o workshop-output/merged-checked.txt
```

This should produce the same merged text. Keep decisions with the comparison
they were written against. If you rerun `compare` with different inputs or
settings, review the IDs and exact alternatives again. A decision file can
also include an optional [comparison fingerprint](FORMAT.md#editorial-decisions).

A colleague or language model can draft the same JSON from the comparison
and the evidence. The [example prompt](examples/PROMPT_EXAMPLE.md) shows how
to ask a model to turn that material into decision records. It is an
untested draft. Check each proposed choice yourself and review the merged
text and warnings.

### 4. Recover a source or reuse the comparison

```sh
# Recover the original text of source A from the comparison.
python pycomerge.py reconstruct workshop-output/comparison.txt A -o workshop-output/recovered-a.txt

# Generate a standalone HTML viewer without JavaScript.
python pycomerge.py render workshop-output/comparison.txt --no-js -o workshop-output/static.html

# Convert the compact comparison to JSON.
python pycomerge.py convert workshop-output/comparison.txt --format json -o workshop-output/converted.json
```

The recovered text should match `examples/workshop/workshop-a.txt` byte for byte.
Open `static.html` in a browser to view the same comparison without scripts.
The converted JSON carries the same comparison as the compact file.

## Command reference

All commands accept `-h` or `--help`. Commands that read a comparison accept
schema 3 or 4 in JSON or compact format. For older schemas, regenerate
the comparison from the original sources. See [FORMAT.md](FORMAT.md) for the
format and [ARCHITECTURE.md](ARCHITECTURE.md) for the matching algorithm.

### `compare`

```text
python pycomerge.py compare INPUT INPUT [INPUT ...] [-o COMPACT] [--json JSON] [--html HTML] [OPTIONS]
```

Pass two to four UTF-8 input files and request at least one output. Source
labels A to D follow argument order. The CLI preserves the original
text and line endings for reconstruction.

| Option | Effect |
| --- | --- |
| `-o PATH` | Write the reversible compact text comparison. |
| `--json PATH` | Write the same comparison as structured JSON, suitable for programmatic use. |
| `--html PATH` | Write a standalone HTML viewer for review. |
| `--segmentation {line,paragraph}` | Choose initial matching units (default line). |
| `--adaptive` | Allow supported fragment boundaries and write schema 4 for split lines. |
| `--presentation-order MODE` | Choose which source's passage order guides display and change numbering. `auto` uses a score based on moved passages. `lexical` picks the source whose full text sorts first. An available label such as `B` selects that source. The default is `auto`. The merge applies its own placement decisions. |
| `--group-repeated` | Enable experimental shared decisions for repeated text differences with identical alternatives and matching adjacent shared characters. See [experimental groups](FORMAT.md#experimental-groups). |
| `--cluster-similarity-mode {min,mean}` | In a multi-source cluster, require the minimum pairwise similarity (default) or the mean to meet the threshold. `mean` may retain weaker individual pairs and flags them for review. |
| `--html-columns COLUMNS` | Select or repeat available source labels in the HTML viewer, such as `BA` or `ABCA`. Supply at least two columns. Defaults to `AB`, `ABCA` or `ABCD` for two, three or four sources. |

Start with the defaults. When tuning, compare the affected alignments before
reusing decision files, since different matches can change the IDs.

| Matching option | Default | Effect |
| --- | --- | --- |
| `--min-similarity NUMBER` | `0.75` | Minimum normalised similarity for a candidate, greater than 0 and at most 1. Also used for the cluster threshold. |
| `--min-weight NUMBER` | `0.0` | Nonnegative minimum candidate weight. Raising it can remove low-weight matches, including some short ones. |
| `--max-group INTEGER` | `3` | Maximum segments in a matched group, from 1 to 5. Candidate shapes also limit which splits and joins can be considered. |
| `--group-penalty NUMBER` | `4.0` | Nonnegative weight deducted for each extra segment in a grouped candidate. Raising it makes grouped matches less competitive. |
| `--ambiguity-margin NUMBER` | `0.05` | Relative weight margin for flagging competing matches, from 0 to 1. A larger margin flags more alternatives. |
| `--review-similarity NUMBER` | `0.85` | Similarity below which to flag an accepted pair for review, from 0 to 1. |

### `reconstruct`

```text
python pycomerge.py reconstruct MODEL SOURCE -o PATH
```

Supply a comparison, an available source label, and a destination
(`-o` or `--output`). The command recovers that source's exact text, including
whitespace and line endings.

### `merge`

```text
python pycomerge.py merge MODEL DECISIONS -o PATH [OPTIONS]
```

Supply a comparison, a JSON decisions file and a destination
(`-o` or `--output`). Use the exact text of an available alternative.
The program applies presence, text and move decisions as described in the
[decision specification](FORMAT.md#editorial-decisions).

| Option | Effect |
| --- | --- |
| `--default SOURCE` | Fill missing applicable decisions from an available source where it has a reading. Without this option, missing applicable decisions cause an error. Strict context mode disables this fallback. |
| `--allow-custom` | Allow custom wording using source label `X` for text changes. Use an available source label for presence or placement decisions. |
| `--context-required` | Require valid contextual evidence for applicable submitted choices. With the default settings, incorrect submitted context can produce a warning instead. |
| `--warnings PATH` | Also save the console warning messages as a JSON list. An empty list means the merge produced no warnings. |

Warnings can flag issues such as ambiguous placement, custom readings or
mixed markup choices. Review them even when the command succeeds. For an
omitted passage, its internal text decisions are unnecessary. For a move,
copy the exact placement description offered by the chosen source.

### `render`

```text
python pycomerge.py render MODEL -o PATH [--no-js] [--html-columns COLUMNS]
```

Supply a comparison and an output path (`-o` or `--output`) for a standalone
HTML file. By default the viewer includes JavaScript for Fit width. Use
`--no-js` for a script-free fixed-width viewer. `--html-columns` follows the
same rules as in [compare](#compare). Open the resulting file locally in a
browser. Changing the columns leaves comparison IDs intact.

### `convert`

```text
python pycomerge.py convert MODEL -o PATH --format {json,compact}
```

Read either comparison format and write the requested format to `-o` or
`--output`. The conversion preserves the comparison and its decision IDs.
Specify `--format` explicitly. The output filename extension is optional.

## Output files, progress, and errors

- Choose distinct destinations for all requested outputs. Existing output
  files can be replaced. If a destination refers to an input file, the
  command rejects it unless you use `--overwrite-input`, which is available
  on all five commands. This is useful for deliberate in-place conversion.
- The CLI stages each file next to its destination and replaces it atomically
  once the write completes. An ordinary failure during staging preserves any
  earlier version of that destination. A forced stop can leave a hidden
  `.pycomerge-*` staging directory beside it.
- `compare` reports its comparison summary on stdout, then writes compact
  text, JSON and HTML in that order, skipping outputs you did not request.
  `merge` prints warnings before writing the merged text and then the
  optional warnings file. Write progress and diagnostics go to stderr.
- Successful commands exit with status 0, including successful merges with
  warnings. Command errors exit with status 2. If a later write fails, files
  already marked complete remain available. Check the progress messages
  before retrying.

### Paragraph segmentation

Use `python pycomerge.py compare examples/frankenstein/frankenstein-1818-ch4.txt examples/frankenstein/frankenstein-1831-ch5.txt --segmentation paragraph`
to group consecutive nonblank lines before matching. Supply the desired output
options as for line mode. The default `--segmentation line` preserves row-level
matching. Paragraphs can recover hard-wrapped prose but may combine whole
tables or entire files without blank lines. Group limits and penalties apply
to segments. Recreate decisions when the comparison changes.

See the [four-source mock review](examples/jin-review/README.md) for complete decisions, custom substitutions and review notes.

### Interrupted paragraphs

Try `python pycomerge.py compare examples/jin2023/Jin2023-*.txt --adaptive -o jin.txt --html jin.html`.
The two pieces around Granite's affiliations can then match distinct
fragments of the other sources. Combine with either segmentation mode.
This experimental switch writes schema 4 only when a physical line is shared. Keep the corresponding
reader and obtain fresh decisions. Inspect the fragment junctions before use.

### Markdown tables

Use `--markdown-tables` with line or paragraph segmentation to keep rows of
confidently paired pipe tables together. Try `python water_report.py`
then `python pycomerge.py compare examples/water-report/*.md --markdown-tables -o survey.txt`.
Matching uses a nearby Table caption and column names. Review ambiguous
blocks, flipped columns, changed units and conversions to prose manually.
The option preserves the source text and does not reconstruct missing cells.

### From the workshop to a four-reading review

After the workshop, follow the [Jin example](examples/jin-review/README.md).
Keep the original inputs unchanged. Recreate the comparison with the same
source order and options as the decisions. Open the comparison and inspect
the title, affiliations and introduction. Try the adaptive version to see
both parts of the interrupted introduction. Review the saved decisions,
then compare your merged document and warnings with the checked-in files.

A presence choice of `absent` suppresses internal decisions. A passage
present in only one reading instead has a whole-text choice. To omit it,
select an available empty string. Under strict context validation quote the
complete omitted text, including line endings. An unavailable null reading
can never be selected. A fingerprint error means the saved decisions belong
to a different comparison. Check inputs and options before reusing IDs.

### Reviewing a provisional merge

Add `--review-report review.json` to merge to save a local audit of
[literal proposals](FORMAT.md#literal-corrections-and-objections).
An objection or unresolved correction exits with an error and leaves
the output destination untouched. The report then contains the ordinary
provisional text, pending items and any resolved proposals awaiting approval.
Keep this file private. Use only the affected excerpts for follow-up.
A malformed envelope or invalid quotation can fail before a report is
available. Always check exit status before using existing files.

Adaptive segmentation can split the same paragraph more than once.
Inspect both sides of each join. Changed outer wording is allowed when
distinct internal phrases still support every fragment. Short readings,
repeated phrases and contradictory boundaries can leave passages unsplit.

### One call and an optional follow-up

Supply the comparison, its fingerprint printed by `compare` and any relevant page crops
together. Ask for the complete envelope in one response. Run merge
locally with a report. Review `pending` and `signals` together.

Signals compare the original alternatives and ordinary merged readings
for simple numeric inequalities and a small set of scientific units.
Repeated first cells in different pipe passages are also flagged, even
across unrelated tables. These advisory checks can miss text, including
unanimous errors and later literal changes. Inspect `edits` as well.
If necessary, combine the affected passages and crops in one follow-up.
Resolve remaining questions manually. No model is invoked by pycomerge.

For evaluation, draw a random sample from passages without flags before
reading the answers. Record the sample IDs and independently assess missed
errors. Count bad links, unnecessary escalations, missed shared errors,
wrong edits and unresolved cases separately. Compare the same cases with
and without images and record model, prompt, response and elapsed times.
