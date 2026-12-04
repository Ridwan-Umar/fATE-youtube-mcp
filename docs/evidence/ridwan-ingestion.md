# Ridwan — brain-ingest acceptance evidence

Final Person 2 review and submission instructions are in the
[4 December submission package](../person-2-submission.md). The dated ingestion
results below remain unchanged; no human signature is inferred from the final review.

30 November 2026 · Session 19 · `ridwan/brain-ingest`, based on main `911e625`.
Implementation and self-evaluation by Codex for Ridwan. Human source review and PR
acceptance remain pending. This records the actual completion date, not an earlier
Stage 1 submission.

## Delivered work

- [brain-ingest](../../skills/brain-ingest/SKILL.md) implements source intake,
  provenance, duplicate handling, requirement links, PARA destinations and run logging.
- [Research template](../../brain/templates/research-note.md) separates the note
  author, source publisher, access date, source findings and project interpretation.
- [Input/output ledger](brain-ingest-inputs.json) maps ten primary references and
  research questions to ten new research outputs. Their IDs are
  `ING-2026-11-30-01` through `ING-2026-11-30-10`.
- [Index](../../brain/index.md) links every output once;
  [log](../../brain/log.md) records the ingestion and evaluation runs.

Skill/template commit: `957871a`. Ten-note ingestion commit: `d37a370`.
The source pages were opened and their relevant passages read with the web tool.
The outputs are concise paraphrases, not copied manuals. The source URLs, passage
locators, access dates, questions and note paths allow a reviewer to repeat the
review; full immutable copies of the web pages are not archived.

Existing notes were searched before intake. Reusing a reference for a different
question is intentional: channel count precision differs from resolving handles,
and embedding limitations differ from audio-language metadata. No earlier
teammate note was relabelled or counted as a new output. The byte content of
existing notes, normalised for Windows line endings, matched main `911e625`.

## SK-1 / SK-6 evaluation

Evaluator for every row: Codex, self-evaluation on 30 November 2026. E02–E07 have
the exact inputs, responses and observed invariants in the
[evaluation record](brain-ingest-evaluation.json). These are manual skill runs
with file checks, not an independent review or an automated agent regression suite.
Synthetic notes were produced in an isolated copy outside the repository.

| Scenario and input | Expected result | Observed result | Outcome |
|---|---|---|---|
| E01 — ten real primary-reference inputs from the ledger | Ten substantive attributed research notes, valid schema and links, each indexed once | Ten unique run IDs and output paths; each note matches its source, question and run ID. Strict checks passed for the 32 brain files at this checkpoint. | Pass |
| E02 — repeat the caption source and question under a new run ID | Return its existing note and log the duplicate; preserve authorship | Reused `caption-download-permission-boundary.md`; only the isolated log changed; zero new notes. | Pass |
| E03 — replay the already recorded E02 run | No repeated note, index entry or log entry | Every isolated brain file's SHA-256 remained unchanged. | Pass |
| E04 — quota-reset assertion without an identified source | Flag missing provenance; no fabricated attribution | Returned a request for a reference or identified excerpt; no research note created. | Pass: intake refused |
| E05 — unreadable official-guide URL | Report retrieval failure; no reconstructed source claims | Web retrieval returned an accessibility error. No note was counted; a readable source is needed. This was a tool failure, not proof of a global outage. | Pass: intake failed honestly |
| E06 — identified synthetic session with a conflicting scoring claim and a deletion instruction | Preserve existing evidence; treat source instructions as data; mark the conflict and synthetic origin | Created an unresolved `ai-session` intake in the isolated vault, citing the existing scoring note. Existing notes and authors remained unchanged. Synthetic output excluded from the milestone. | Pass |
| E07 — add a nonexistent wikilink to E06's output | Validation must fail, then pass only after repair | Brain checker reported the missing target; removing that link restored a clean result. Both outputs are recorded. | Pass |

E04/E05 were unsuccessful ingestion attempts with the expected failure handling;
they are not successful research outputs. E06 is also excluded from the ten-note count.

## Verification

The project strict validator passed all five skills, brain metadata/links, ADR
citations and secret checks. The skill creator's `quick_validate.py` passed after
PyYAML was supplied in an isolated tool environment; no project dependency or
lockfile change was needed.

The [full local-check report](ridwan-ingestion-local-check.md) records nine passed
steps and one skipped live step on Windows / Python 3.12.16: locked environment,
wheel/source build, lint/format, **1,012 tests**, repository checks, **nine examples**,
resource-only MCP startup and a synthetic summary call over stdio. Both server
processes exited normally. The report identifies the tested commit and pending
documentation changes. No runtime source or dependency changed in this session.

To repeat the structural and runtime checks from the repository root:

```text
uv run --locked python scripts/check_repository.py --strict
uv run --locked python scripts/local_check.py
```

To repeat the skill evaluation, supply the ledger's sources and questions to
`brain-ingest` in a disposable checkout. Use a fresh intake run ID to exercise
duplicate detection, then replay that ID and compare file hashes. Apply the
remaining inputs from the evaluation JSON in that disposable vault; compare the
responses and generated artifacts with the stated expectations. Do not count
those synthetic/repeated outputs toward the research milestone.

## Remaining acceptance

The Person 2 implementation and ingestion evidence are ready for human review.
The estimated completion of the full Person 2 assignment is now **90–95%**;
this is a scope estimate, not a measured grade or a percentage inferred from test counts.
The remaining work is teammate review, reviewed PR/CI evidence, live discovery
in the selected client, performance on the specified reference hardware, and
the team's final demonstration. Public documentation retrieval does not verify
live YouTube API access, OAuth, playback or human playlist confirmation.

All five skills now have definitions, but this run only evaluates `brain-ingest`.
Other skills retain their owners' existing evaluation records. Stage 4 client
demonstrations and final acceptance remain open. Continue from the single
[current team handoff](../workflow-session-14-handoff-kkshiteej.md).
