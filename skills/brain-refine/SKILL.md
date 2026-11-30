---
name: brain-refine
description: Organise selected project brain notes into PARA folders, consolidate duplicate evidence, repair backlinks and record the changes in the vault.
---

# Refine project notes

Start with the requested notes, the vault index and any notes linking to them. Inspect frontmatter, source URLs, requirement IDs and the claims each source supports. Keep private account material out of the project vault.

- Put a deliverable with an end date in `projects/`, an ongoing responsibility in `areas/`, reusable research in `resources/` and inactive material in `archive/`. Leave unresolved intake in `inbox/`.
- When two notes describe the same subject, choose a canonical note. Carry forward distinct claims, sources, authors, dates and requirement IDs before retiring the duplicate. Preserve competing claims with their provenance and mark any unresolved disagreement for review. For example, two fields named `publishedAt` can describe different events. See [[playlist-addition-evidence]].
- Find incoming Markdown links, wikilinks and index entries for both old paths and both stems. Repair them to the canonical location, including relative links from a moved note. Repair an existing broken link only when its intended target is identifiable. Record ambiguity for review.
- Return the organised notes, their new paths, merged sources and unresolved questions. Update `brain/index.md` and append a dated change record to `brain/log.md`. Run `python scripts/check_repository.py` for this repository and inspect the diff for lost sources or attribution. An unchanged second pass should create no additional moves or log entries.
