# Writing brain text

Read this before you propose or make any brain change, also from a review (mail review, chat
feedback, dream cycle). The production agent is a smaller model with one read of each file: it does
what the text says, literally, and nothing else.

## Core rules

- **Current state only.** Write the rule as it holds now. No history: no commit or run hashes, no
  "used to / no longer / since 21/11 / replaces the old rule", no who/when stamps ("PJ, 2026-11-25"),
  no incident stories. A run cannot open git history and has no use for it; history only adds words
  it can misread. Changelogs, incidents and reasons go in the commit message or `_internal/`.
  The hygiene gate flags a hash in run-visible text (`history` NOTICE).
- **Say exactly what to do.** One instruction per sentence, the concrete flag, value or wording
  ("no date flag: the script searches from today"), not a compressed summary a model must decode
  ("six weeks from today" was read as "start in six weeks"). When shortening a rule, check it still
  says the same thing to a literal reader.
- **One rule, one place.** Before adding a line, `rg` the brain for the topic; fix the existing rule
  instead of adding a second one that can contradict it.
- **Rewrite in place.** A change replaces the old sentence; it is not appended as a patch note.
- **Prove it.** Replay the real run on the dev ref (`rp ask --replay-run <run> --brain-ref dev/<branch>`)
  before publishing.

## Read next (by what you change)

| Change | Read |
|---|---|
| Where a fact lives (brain vs mirror, KB, tenant) | [brain-model.md §Brain Versus External Context](brain-model.md#brain-versus-external-context), [§Project And Tenant Brains](brain-model.md#project-and-tenant-brains) |
| A playbook or routing line | [§Author For Navigation](brain-model.md#author-for-navigation), [§Splitting a doc](brain-model.md#splitting-a-doc-one-run-one-topic-file) |
| A `description:`, script, `include_in` tag | [§Writing for grounding](brain-model.md#writing-for-grounding--author-checklist) |
| Something every project needs (host prompt) | [§Production Prompt Boundary](brain-model.md#production-prompt-boundary) |
| An action | [side-effects.md](side-effects.md), [actions.md](actions.md) |
