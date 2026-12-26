# Project policies for coding agents

## Agent session

- End every chat message with "Assumed identity: <Agent> · <model> · <effort>.", e.g. "Assumed identity: OpenAI Codex · GPT-6.3 Sol · High."
- If the exact model identity and reasoning effort cannot be determined programmatically, ask the human operator for model and reasoning effort at the beginning of each session and keep using them until instructed otherwise.

## Project documentation

Consult the relevant documents before making changes.

- [README.md](README.md) — Installation, quick start, basic usage, examples guide, and development entry point.
- [DOCUMENTATION.md](DOCUMENTATION.md) — CLI reference and worked editorial workflow. Update it when changes affect documented commands, output behaviour, or workflows.
- [ARCHITECTURE.md](ARCHITECTURE.md) — Architecture, engineering decisions, module boundaries and algorithms. Read before changing component responsibilities or interfaces.
- [FORMAT.md](FORMAT.md) – Documents diff representations, editorial decisions, and viewer.
- [CHANGELOG.md](CHANGELOG.md) — Changes between versions and upgrade requirements.

## Development and testing

- Before making changes to the CLI, formats, architecture or release scope, align with the human operator on material changes. Proceed with clearly scoped, authorized fixes.
- Follow the development commands in [README.md](README.md). For text alignment and format changes, check exact source reconstruction and verify the intended correspondences separately. Regenerate affected examples and explain output changes.
- For viewer changes, also verify the script-free view. Record the environment when reporting reproducibility. Keep the full-book benchmark opt-in.

## GitHub Issues

- Use GitHub Issues for tracking bugs, enhancements and documentation requests, subject to the following specifications:
  - Read the relevant discussion before starting work.
  - Original reports are usually posted by humans only.
  - Agents can post subsequent findings, fixes and verification as chronological replies.
  - Proactively draft a reply whenever important information is missing, substantial progress is made, a fix is implemented or verification required.
  - Consider that all GitHub content is public content. Exclude private logs, private source documents, credentials and identifying context.
  - Obtain approval before posting, labelling or closing issues. Approval can cover a batch.
- Begin replies with **<Agent> reply:** and sign them *Written by <Agent> · <model> · <effort>*.
- Use the applicable GitHub labels, e.g. `bug`, `enhancement` or `documentation`.
- Record affected versions and relevant commits or builds. Distinguish verified issues from unconfirmed ones. Add `needs feedback` while awaiting clarification or testing.
- Give testing instructions in chat and include them in issue replies when useful. Close issues only after the solution is verified working.

## Commits

- Commit locally as work progresses. Each commit should contain one independently reviewable change that passes all relevant tests, including its associated tests and documentation.
- Split larger tasks into meaningful, working checkpoints. Avoid accumulating unrelated changes in a single commit.
- Reference relevant GitHub issue numbers in commit messages. Use `Refs #…` in commit messages and pull request descriptions if the issue should remain open pending verification.
- Before considering addition of a real-world example to the repository, ensure that its license permits reuse, meet the relevant conditions, and record attribution and reuse terms in [examples/SOURCES.md](examples/SOURCES.md).
- Obtain explicit approval before pushing to GitHub or opening a pull request. Prefer pull requests over pushing directly.

## Changelog and versions

- Update [CHANGELOG.md](CHANGELOG.md) in the same commit as each significant user-visible or otherwise major change or issue fix, including fixes awaiting confirmation.
- Between releases, collect entries under `Changes since <latest release>`. Describe each distinct change once and reference relevant issues.
- Follow-up commits for the same release can refine an existing entry under `Changes since <latest release>`.
- Aim for <80 characters per entry. Allow longer entries when necessary for clarity. Keep testing instructions and verification status out of the changelog.
- Use [VERSION.txt](VERSION.txt) as the authoritative application version. Identify intermediate commits by their abbreviated Git hash.
- When a development ZIP is requested, use `<last release>+<commit distance>.<hash>` as release number in `VERSION.txt` and in the filename.
- Use numbered release candidates such as `0.4.0-rc1` when a proposed release warrants final acceptance testing.

## Releases

- Suggest a release when a coherent set of changes is ready or an important fix warrants prompt distribution.
- Summarise the benefit, completed checks and remaining risks. Offer a development build when essential verification is outstanding.
- Prepare local review builds and run checks within the authorized task. Obtain explicit approval before finalizing or publishing a numbered release or release candidate, including explicit acceptance of any outstanding verification gaps.
- Increment the patch number for fixes and the minor number for features during early development.
