# Mock review of the Jin excerpt

These are simulated editorial choices based on the four supplied readings.
No live model or publication check was used. The edited transcription
retains the shared attribution preamble. See [source and CC BY 4.0
terms](../SOURCES.md#jin2023). Keep the credit with derivatives.

From the repository root, run the following with each mode.

```sh
mode=line  # then repeat with mode=paragraph
python pycomerge.py compare examples/jin2023/Jin2023-{gemma,granite,ornith,quark}.txt --segmentation "$mode" -o comparison.txt
python pycomerge.py merge comparison.txt "examples/jin-review/$mode.json" --allow-custom --context-required -o result.md --warnings warnings.json
cmp result.md examples/jin-review/merged.md
```

Use Bash for brace expansion. The two comparisons have independent
fingerprints and decisions. Both retain the title, authors, affiliations,
supplement note, abstract and introduction. Omit journal furniture,
conversion tags, instructions embedded in the OCR and repeated text.
The three absent front-matter passages suppress five internal decisions.

## Editorial review

IDs are line / paragraph. These decisions incorporate editor feedback. The ESI spacing remains provisional.

| IDs | Decision | Cause |
| --- | --- | --- |
| 6, 9, 51–53 / 6, 9, 45 | Omit publication dates and citation furniture. Retain the DOI in the supplement note. | Scope |
| 19, 24 / 19, 24 | Use superscripts, correct Heine to ᵇᶜ and escape the literal correspondence stars. | X for Markdown escaping. The first star is shared, so the escape goes in the adjacent change. |
| 28 / 27 | Adopt Theoretische as a deliberate correction of a typo. | The editor confirms that Theoretisch is faithful to the original. Do not penalise that transcription. |
| 31, 36, 41 / 30, 33, 35 | Separate affiliations with single newlines. Keep a blank line before the ESI note for now. | Only the ESI break needs an extra X in paragraph mode. |
| 47–49 / 41–43 | Select Gemma’s underscore between C and s and omit the dollar signs. | The shared s lies outside the variant. A literal correction in P015 or P010 then converts C_s symmetry to Cₛ symmetry. |
| 67 / 59 | Read the orbital as yz. Avoid substituting Greek gamma for Latin y. | X because no plain yz alternative is available. |
| 56, 79–80 / 48, 72–73 | Keep the continuous introduction once and suppress Granite's unmatched halves. | Alignment workaround. The correspondence remains missing. |
| 85 / 78 | Use Quark's placement after authors. | Editorial order |

The warnings files record all custom substitutions. No unresolved ID was
filled by a default. See the review queue for the rationale. Quoted context
is evidence of location only. Regenerate and review decisions after realignment.

## Repeating the review with fragments

For each mode, add `--adaptive` to compare and use
`examples/jin-review/adaptive-$mode.json` for merge. These new records
produce the same merged bytes. The introductory paragraph now has two
four-source matches. Both Granite pieces are available for inspection.
The higher decision count reflects newly visible differences.

| Line / paragraph IDs | Decision |
| --- | --- |
| 60–61 / 52–53 | Keep (>10) and (>77 K). Granite loses the first expression and reads 477. The other three support the inequalities. The editor confirmed a glyph extraction problem. |
| 64 / 56 | Choose one space at the fragment boundary. Granite's blank line belongs to the interruption. |
| 77 / 69 | Preserve plain yz as in the earlier review. |
| 93 / 86 | Keep affiliations after authors, outside the two fragments. |

Earlier decisions before the introductory paragraph retain their IDs.

For a single final LF, the mock selects Quark at 76 / 68
(86 / 78 with fragments). Each JSON line is one explicit choice.
