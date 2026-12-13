# Shared-layer pass (a mirror several brains mount)

A mirror read by several brains (e.g. a project's `*-common` repo at `/mirrors/<name>`) has exactly one
writer: its own pass, run by its owner. Same steps as the brain pass (SKILL.md § 1-7); what differs:

| Step | In a shared-layer pass |
|---|---|
| Inventory | No entry point of its own: run `inventory.py --root <consumer>` from **each** consumer checkout whose `.replypen.toml [mirrors]` lists it. The mirror is the `shared` layer there, with its own headline block; read that block. Cross-layer groups show what the consumers duplicate. |
| Cross-tenant text | A mirror is read by every tenant of every consumer. `--terms <file>` with the consumers' tenant names and ids (`rp project tenant ls` per project, kept outside the repo): any hit in run-visible text is a delete-first finding. |
| Gates | `brain_lint.py --brain <mirror> --as mirror` (lints it the way the host reads `/mirrors/<name>`); the mirror's own test command (its `AGENTS.md`); each consumer's `brain_test.py --mirror <name>=<mirror checkout>` so consumer tests run against your edit. |
| Dev ref | Push `git push origin HEAD:refs/heads/dev/<branch>` in the mirror; replay with `rp ask --replay-run <run> --mirror-ref <repo>=dev/<branch>` from a consumer checkout (`simulate.py run --ref <brain ref> --mirror-ref <repo>=dev/<branch>` for a set). No mirror refresh needed: the run mounts that commit. |
| Evidence | Replays from **every** consumer project, not just one. A consumer can break where another is fine. |
| Publish | Consumers may track different branches: `rp project repo ls` per project shows `default_branch` (`main` = live on push; a promoted `stable` = live on promotion). Push to the tracked branch, then `rp dev mirror refresh --repo <name> --expect-sha "$(git rev-parse HEAD)"` ([mirrors](../../docs/mirrors.md)). Rollback = revert + push + refresh. |

From a consumer's own pass you never edit the mirror: list proposals for its owner (the inventory's
shared block and cross-layer groups are the evidence).
