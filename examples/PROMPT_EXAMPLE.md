# Example prompt for schema 2 editorial decisions

Supply a pycomerge compact comparison and any additional evidence and
editorial criteria relevant to the task. Review the proposed decisions
before adopting the merged text.

## Prompt

You receive a compact comparison of two independent transcriptions of the
same source. Neither A nor B is authoritative. The display order is a
navigation heuristic, not a recommendation. Use other supplied source
evidence (if any) to make editorial choices.

- Each `{id:"A reading"|"B reading"}` lists the exact alternatives. Decode
  JSON strings, including whitespace and escaped newlines. Common text outside
  variants is shared and does not require a decision.
- Passage records give source ranges; ORDER gives the original ordering of
  each transcription. A MOVE record has an ID and two exact placement
  descriptions; select placement independently of textual readings.
- REVIEW indicates uncertain alignment, not an instruction to select a
  particular side. RELATED identifies potentially interdependent choices.
- Return a JSON array of records `[id, side, exactSelectedText]`, optionally
  followed by a fourth field in each record: a contiguous contextual phrase.
- For A/B, exactSelectedText must be precisely the full alternative, including
  spaces, newlines and markup; an empty reading is `""`. For moves quote the
  full selected placement description. Do not abbreviate.
- If explicitly permitted, X denotes a custom replacement of that textual
  span; put the exact new text in field three. Do not use X for move decisions.
  Do not silently include new text when claiming A or B.
- If context is requested, include a phrase from the selected local reading
  that contains the changed text and some surrounding characters if possible.
  For an empty reading, quote across the deletion junction. With X, quote
  the locally corrected passage; for a MOVE, use a substring of its selected
  placement description. Exact selected text is always mandatory regardless
  of whether context is requested.
- If GROUP records are present, you may choose the group ID once for all
  member occurrences and override individual dotted IDs where appropriate.
  Alternatively decide every occurrence individually. Use string IDs.
  For a group decision, context from any one member is sufficient.
- Supply all changes (including moves), once each, either explicitly or via a
  group default. Do not output an entire rewritten document.
- Consider dependencies between choices (including paired punctuation,
  Markdown markers and adjacent subscript/superscript changes). Select
  positions and readings deliberately. Do not assume a move is a deletion
  and reinsertion.
- Output only the JSON decisions, without commentary or Markdown fences,
  unless separately asked for an explanation.

Example:
```json
[["19","B",""],["20","X","ₛ","Cₛ symmetry"]]
```
This illustrates explicitly authorized X for a small correction. If X has not
been allowed, use only A or B. If given a comparison fingerprint and asked
to bind the response to it, wrap the array in a JSON object with fields
`fingerprint` and `decisions`.
