---
name: mirror-try
description: Try a read-only Python helper change from a mirror checkout against real scoped production data, comparing base and proposed bytes without changing the live mirror ref. Use before merging a mirror helper fix, when a helper behaves differently in production than locally, or to prove a fix on one tenant's real data.
---

Run from a brain checkout with `rp` login. Inspect the helper and its imports for read-only behavior
first: no actions, sends, customer writes or write credentials.

```bash
MT="$PWD/.agents/skills/mirror-try"
uv run "$MT/scripts/mirror_try.py" --repo /path/to/mirror --ref review/fix \
  --project PROJECT --tenant TENANT --read-only-reviewed \
  --cmd 'python skills/topic/scripts/helper.py ARGS'
```

Fetch the mirror first. `--ref` compares against local `origin/main`; `--base COMMIT` overrides it.
`--diff` instead compares tracked working-tree bytes (including staged changes) against HEAD;
add new files to the index first. On a shared checkout add `--only PATH` (repeatable): only those
paths use working-tree bytes, their imports come from HEAD, other agents' edits stay out. `--json` emits reduced stdout/stderr, exit codes, exact revisions,
staged paths and console run IDs. A working-tree result uses a content hash, not a commit claim.
For principal scope, `--as LABEL` resolves an audience from `_internal/scopecheck-<project>.toml` (this brain
or its `.replypen.toml` `[mirrors]`; a miss lists known labels), or supply `--principal-kind KIND --principal-id ID`.
Omitting `--tenant` explicitly selects project scope.

Changed non-test grounding files (excluding hidden/action paths), the command's Python script and recursively resolved static sibling/root
imports form the closure. Only the helper and the closure files whose bytes differ between base and ref are shipped
into a per-invocation `/tmp/try/<repo>-<pid>-*` dir (parallel runs are safe); unchanged imports resolve from the
live mirror (`/mirrors/<repo dir name>`, override `--mirror PATH`), and the box hashes each of them against the base
bytes before the helper starts: a mismatch stages those files from git instead and reruns both sides (reported as
`restaged N` on stderr, `restaged` in `--json`), never silently mixing. `--stage-all` ships the whole closure. Use repeated `--path relative/file` for runtime data or
dynamic imports. Both versions run with identical arguments and scope; scratch is removed afterwards. A brand-new
helper: `--no-base` skips the base run (it can only fail). After failure exits nonzero; transport/truncation failures
are not helper evidence.

This proves **the staged helper on real scoped data**. It does not prove an agent run, retrieval,
tree-wide greps, git history, or deployed mirror bytes. Absolute `/mirrors` and `/brain` reads still
see live files; inspect/repoint these dependencies before claiming the changed code was exercised.
Dynamic imports and runtime path manipulation are not inferred. Data may change between reads.

CLI stdin and the API body allow 256 KiB, but the host runs the command as one shell-quoted workspace argument and
refuses it over 120 KiB (122,880 bytes). The compressed payload is checked against that before any production call
and reported on stderr as `payload before 61 KiB · after 61 KiB of 120 KiB`. Over budget names every staged
file with the import path that pulled it in (`report_to_md.py 24 KB ← to_md ← lookup_person`): split
the heavy import or narrow the change (`--ref <branch> --base <sha>`, `--diff --only <path>`); never silently omit dependencies.
Explicit/imported hidden files and actions, plus symlinks and submodules, are refused. Output uses the fleet report's heuristic
privacy reducer, not a PII guarantee: prefer aggregate/identifier-only commands and inspect before
sharing. No merge, refresh or deployment is performed.

For review cards, [helper-prototype](../brain-fleet-report/helper-prototype.md) owns branch/capture
and publication. For brain content use [brain-ask](../brain-ask/SKILL.md)'s dev ref with simulation;
mirror refs remain project-wide. See [prod-console](../prod-console/SKILL.md) for scope and access.
