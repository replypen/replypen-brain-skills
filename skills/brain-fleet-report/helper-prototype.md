# Prototype Python helpers during judging

A helper error, wrong output, usage trap or missing capability earns working code and genuine
before/after output before a technical card is decided. This includes new helpers in brains and
source mirrors. The human decides whether to merge; never merge or promote the prototype yourself.

`scripts/helper_prototype.py` (`prepare` / `capture`, see `--help`) stages committed helper files in
scratch inside the guarded production console, using [mirror-try](../mirror-try/SKILL.md)'s staging
engine (import closure, borrowed unchanged files, 120 KiB command limit, absolute `/brain`/`/mirrors`
imports reading live bytes: all documented there). Both revisions run with identical arguments,
tenant/principal and production DB/mirror mounts. This proves the staged helper, not a deployed
brain, retrieval or the reply loop; data can change between the two reads. For brain content also
validate the dev channel with [brain-ask simulation](../brain-ask/SKILL.md).

1. Read the source checkout's instructions and cited failure. Inspect the helper and imports for
   read-only behavior: no actions, sends, customer writes or write credentials. Select the original
   run's project, tenant and principal, and a minimal output that avoids personal data.
2. Prepare one branch/worktree per card (base is freshly fetched `origin/main`):
   `uv run "$FR/scripts/helper_prototype.py" prepare --repo /path/to/repo --slug signature-slug --state /tmp/prototype-state.json`
3. Edit/create the helper in the printed worktree, add a focused regression test and update its
   skill contract. Run relevant checks. Commit only these files. Keep captured output outside Git.
4. Capture and push the committed branch:
   `uv run "$FR/scripts/helper_prototype.py" capture --state /tmp/prototype-state.json --project PROJECT --tenant TENANT --out /tmp/prototype.json --read-only-reviewed -- python skills/topic/scripts/helper.py ARGS`
   Add `--path` for runtime data or dynamic imports; supply both `--principal-kind` and
   `--principal-id` when reproducing an end-user scope. For a new helper, Before truthfully reports
   the missing script.
5. Inspect the reduced output: first-name/email heuristics are not a PII guarantee. Use aggregate
   or identifier-only output, remove residual contact/secret material before publication. AFTER
   must succeed, and you must establish the intended improvement; an exit zero alone is insufficient.
   CLI/transport failures are not helper evidence. A failing AFTER never pushes or emits a merge card.
6. Put the JSON object in the finding's `prototype` field; publication renders it and makes
   "Merge branch" the first technical option. Owner cards never expose prototypes.
   For an existing open technical card: `uv run "$FR/scripts/body_update.py" --project PROJECT --item UUID --prototype /tmp/prototype.json`
   previews; repeat with `--write` (decisions, evidence and receipts are preserved).

Leave the branch/worktree for the implement job. It fetches and merges the reviewed commit, tests,
ships using the repo's normal flow, verifies production, then deletes the remote branch. If staging
cannot faithfully run the helper (e.g. absolute imports of changed code), report that limitation and
fix the staging recipe; never substitute mocked output or claim local tests proved production.
