---
name: scope-check
description: "Replicate a real production per-principal session from a brain checkout: generate the per-audience table/column visibility matrix (scope_matrix.py) and run the brain's helpers as each identity in a real sandbox (scope_smoke.py). Use when a project scopes runs to an asserted end-user (principal), when a helper works for the operator but fails for a parent/leader/admin, or before shipping a helper that touches a policy-scoped database."
---

# scope-check — does this brain work for every requester?

On a principal-scoped project, a run's database views already encode WHO is asking: a table the
requester's access policy removed simply is not there, and a column can be absent for one audience and
present for another. A helper written against the operator's wide view passes every local test and then
dies in production with `relation "form_fields" does not exist`.

| Script | Answers |
|---|---|
| `scripts/scope_matrix.py` | *What does each audience see?* — a committed markdown matrix of tables and stripped columns per identity. |
| `scripts/scope_smoke.py` | *Do our helpers still work for each audience?* — every helper run in a real sandbox as each identity, as a pass/fail matrix. |
| `scripts/roster.py` | resolves an audience label (`regular-admin`) to its principal; other skills' `--as <label>` use it. |

Both matrix scripts are read-only, go through public `rp` only, and never touch a DSN. Usage: `--help`
and the module docstrings.

**Fidelity position:** the closest-to-production tier for scope questions — the command executes in a
production sandbox bound to a real principal, with exactly the projection that person's hosted run
gets. Cheaper neighbours: `brain_projection.py` (tenant projection, no principal) and
[`prod-console`](../prod-console/SKILL.md) `--principal-kind/--principal-id` (one primitive, one
identity). `rp ask` proves the LLM loop but tells you nothing extra about scope.

## Picking Audiences

Smallest set that spans the project's real access shapes, always plus the implicit `no-principal`
baseline (the tenant-wide reference column):

- one audience per **principal kind** the project asserts;
- inside a kind, one **wide** and one **narrow** instance (a super admin vs a brand-new regular admin) —
  the narrow one is where helpers break;
- the identities with the *least* data, not the demo account with everything.

Use real production external ids of low-risk accounts: the ids go in the committed config, so pick
accounts whose existence is not itself sensitive. Keep them in `_internal/scopecheck-<project>.toml`
([shape](scripts/scopecheck.example.toml)) — the file `roster.py` looks up, so `--as <label>` works
across skills.

## 1. The Visibility Matrix

```bash
SKILL=<path to this directory>
uv run "$SKILL/scripts/scope_matrix.py" --project acme --dsn ACME_APP_DSN --tenant <slug> \
  --as regular-admin=acme_person:<id> --as parent=acme_parent:<id> --out _internal/scope-matrix-app.md
```

| cell | meaning |
|---|---|
| `✓` | fully queryable for that audience |
| `rows:<n>` | in the projection but row-constrained by a compiled predicate; `<n>` rows visible |
| `hidden` | removed by the access policy — querying it raises `lib.db.HiddenTableError` |
| `—` | not in that projection at all |

A second section lists per audience the columns stripped relative to `no-principal`. Output is
deterministic, so the regenerated matrix's diff is the review artifact when an access policy changes.
**Commit it** (the brain's `_internal/`) and regenerate after any policy change; the header carries the
exact command.

## 2. The Smoke Matrix

```bash
uv run "$SKILL/scripts/scope_smoke.py" --config _internal/scopecheck-<project>.toml
```

Each cell is one `rp dev console bash run --principal-kind … --principal-id …`. It fails on non-zero
exit, timeout, a missing `expect` substring, or a failure marker in the output (extend with
`--fail-on`); the script exits non-zero if any cell failed (`--json` for CI).

## The Rule

> **A helper must exit 0 for every audience that can read its primary table. Hidden enrichment tables
> degrade, never fail.**

So the fix for a red cell is almost never "widen the policy":

- ask first — `lib.db.is_visible("form_fields")` returns `True` / `False` / `None` (unknown);
- catch `lib.db.HiddenTableError` around the enrichment query and drop that section of the output;
- never name a hidden table back to the requester — the name is itself the leak. Say the information
  is not available to them.

`lib.db.visible_tables()` / `hidden_tables()` report the projection at runtime; env vars behind them:
[docs/rp-cli.md](../../docs/rp-cli.md#principal-scoping).

## Close-Out

Report which audiences ran, the matrix path, the smoke result per audience, and for every red cell
whether the fix is a helper degrading gracefully or a genuine access-policy question (the policy is not
editable through public `rp`: a ReplyPen support request).
