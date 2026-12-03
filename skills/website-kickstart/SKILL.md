---
name: website-kickstart
description: Start and operate a tenant's chat-editable public website, the shared core under each SaaS's company wrapper. playbook.md is the whole path (zoom in on a tenant, capture + refreshed teaser preview, embed hooks, screenshot checks, chat edit loop, go-live on the tenant's domain, findability, teardown); kickstart_site.py provisions in one command (repo from replypen/site-template, ReplyPen App access, GitHub Actions deploy to a Cloudflare Worker with branch previews, role=website mirror, screenshots), adopts an existing repo (--adopt) or tears down a throwaway (--teardown); customer team members run it with --self-service on their own gh + rp logins. Use for "maak een website voor deze praktijk/dit kamp", "new tenant site", "teaser/demo site", "zet de website op het eigen domein", moving a site repo onto the standard deploy.
---

> [!IMPORTANT]
> **Start at [playbook.md](playbook.md)**: the whole tenant-site path with its CLI calls; your company wrapper skill
> (e.g. KampAdmin `customer-websites`, DentAI `practice-websites`) adds only its own facts. This file is the
> provisioning command. **Not the operator?** You are a customer team member with your own `gh` and `rp` logins:
> use [§ Self-service](#self-service-customer-team-members-own-logins). Everything below it is the operator path.

# website-kickstart — zero-click site provisioning

**Intent:** a new tenant website costs one command and no dashboard clicks; the practice then edits it
through ReplyPen chat (replypen `features/website-editing.md`). Every step reads live state first, so a
rerun after a failure continues where it stopped.

**North star: no site goes live with an unguarded contact form.** Every form is bot-checked by default
(Cloudflare Turnstile, one fleet widget, verified by ReplyPen before any mail goes out); the only human step
is adding a custom domain to the widget. Contract and limits: replypen `.agents/skills/features/website-forms.md`. The command below is the
operator path (Cloudflare + GitHub admin creds, shared "Rootcause Sites" account).

```bash
KS=~/code/replypen/replypen-brain-skills/skills/website-kickstart/scripts/kickstart_site.py
mise -C ~/code/replypen/replypen exec -- uv run -q $KS <github-org> <slug> \
  --project <rp project> (--tenant <rp tenant> | --project-scope) --name "<Naam zoals op de site>" [--dry-run]
```

Scope is explicit: `--tenant` = a tenant's site (mirror on the tenant, form → `/forms/<project>/<tenant>`);
`--project-scope` = the **project's own site** (e.g. `momentum-tools`, no tenants): project mirror (`rp --scope
project`, so an inherited tenant can't capture it), form → `/forms/<project>`, landing in the project's
tenant-less mailbox. Never invent a tenant just to host a site.

> [!IMPORTANT]
> **One site per tenant, also for design proposals.** Several looks for a customer to choose from are
> sub-paths of that tenant's `site-<slug>`, never extra Workers or repos. Not public yet → `/` is an
> in-your-face chooser linking `/voorstellen/<style>/`; site already public → the same under an unlinked path.
> The chosen style becomes the site, the rest is deleted. Example: `dentai-org/site-molaar` (its `AGENTS.md`).

When sketching looks for a newly provisioned site, the [optional design references](https://github.com/replypen/replypen-skills/blob/main/skills/website-dev/references/design.md) offer photographic layouts, starting themes and design notes from recognizable sites.

**KampAdmin and DentAI sites carry a fixed credit line.** For a `kampadmin*` project the fill step adds "Website
gemaakt met KampAdmin via Tippi", for `dentai*` "Gemaakt met ❤ door DentAI" (fr/en by the layout's `<html lang>`),
under every page ([`scripts/made_by.py`](scripts/made_by.py): include, CSS, layout, `AGENTS.md` rule, and a
`build.sh` check that fails the deploy when it is missing, reworded or restyled). Plain followable links: on the
customer's domain they are backlinks. Other projects' sites get nothing. Existing site:
`python3 scripts/made_by.py <repo> --project <p> [--lang fr]` on a branch → preview → owner's OK. Only the SaaS
lifts it for one site, with a `.made-by-exempt` file (reason inside; the chat agent cannot write dotfiles).

Repo + Worker = `site-<slug>`; live `https://site-<slug>.rootcause-sites.workers.dev`, previews
`https://<branch>-site-<slug>.rootcause-sites.workers.dev`. Output: `✓/✗ step — detail` per step, then a
summary (repo, URLs, deploy run, screenshots in `--out`, default `~/Downloads`) and a chat sentence to try. ~3 min.

## Self-service (customer team members, own logins)

**Intent:** a customer's own people provision, build and publish their tenants'
sites and later move one to the tenant's domain, with no ReplyPen operator per site. Hosting stays a
ReplyPen-managed service: one **Cloudflare account per customer** under ReplyPen's login ("ReplyPen Sites -
<Customer>"), because Workers tokens are account-wide: whoever can edit a site's workflow can read its deploy
secret, so the account is what keeps one customer off another's sites. Nobody at the customer gets a
Cloudflare login. Repos live in the customer's own GitHub org.

**Who can run it:** a member of the GitHub org (members create repos; the creator is repo admin), read on
`replypen/site-template`, project admin in ReplyPen (`rp --project <p> project member ls` → `admin: true`),
and the customer's deploy token: in the env var `hosting.json` names, or saved as `<ENV>=…` in its
`deploy_token_file` (chmod 600; ReplyPen sends it). Which project's tenants the sites attach to: `replypen_project`
in `hosting.json` and the company wrapper.

```bash
git -C ~/code/replypen/replypen-brain-skills pull --no-rebase -q || gh repo clone replypen/replypen-brain-skills ~/code/replypen/replypen-brain-skills
KS=~/code/replypen/replypen-brain-skills/skills/website-kickstart/scripts/kickstart_site.py
uv run -q $KS <org> <slug> --self-service --project <rp project> --tenant <rp tenant> --name "<Naam op de site>"
```

It creates `<org>/site-<slug>` from the template, sets the repo's deploy secret from your env token (stdin
only; GitHub Free cannot share org secrets with private repos) and account variable, fills the placeholders,
deploys main to `https://site-<slug>.<subdomain>.workers.dev`, registers the tenant's `role=website` mirror,
proves it with an exact-sha mirror refresh and clones to `~/code/<org>/site-<slug>`. Rerunnable; a teammate
can continue a site someone else started. Then the repo's `AGENTS.md` + the global `website-dev` skill (with
its SEO/GEO reference) drive build, look, preview, publish. Stops with the fix when:

| Message | Fix |
|---|---|
| `<ENV> is not set on this machine` | get the customer's deploy token from ReplyPen into your env |
| `no ReplyPen hosting account for GitHub org …` | ReplyPen adds the org to `hosting.json` ([one-time setup](#one-time-setup-replypen-once-per-customer)) |
| mirror refresh `ReplyPen's GitHub App cannot read <org>/site-…` | org owner: App `replypen` → All repositories, rerun |
| `already serves a site, so Worker … is taken` | pick another slug |
| `Not Found` on `site-template/generate` | ask ReplyPen for read on `replypen/site-template` |

### One-time setup (ReplyPen, once per customer)

A ReplyPen operator does this (customers ask ReplyPen; steps and instances in ReplyPen's internal tenant-sites
playbook):
1. A Cloudflare account per customer, its workers.dev subdomain, optionally a Cloudflare for SaaS zone (custom
   domains) and a Turnstile widget of its own.
2. Scoped tokens: deploy (Workers Scripts Edit + Account Settings Read, this account only) for the members; host
   (SSL/Certificates + Workers Routes + DNS, the SaaS zone only) for the box.
3. A `hosting.json` entry for the GitHub org; App `replypen` on All repositories; site creators are org members.

### Moving a site to the tenant's own domain

[playbook.md § 4](playbook.md#4-go-live-on-the-tenants-domain): `rp … project site domain add www.<domain>`, the
tenant adds one CNAME ([tenant-domain-guide.md](tenant-domain-guide.md)), rerun until `live: true`.

## Deploy pipeline

Every site deploys with the template's `.github/workflows/deploy.yml`, on every push:

```mermaid
flowchart LR
  push[push any branch] --> build["Website build<br/>runs repo code, NO secret<br/>uploads output dir"]
  build --> deploy["Website deploy<br/>CLOUDFLARE_API_TOKEN secret<br/>checks out only wrangler.jsonc"]
  deploy -->|main| live[wrangler deploy → live]
  deploy -->|other branch| prev[wrangler preview --name branch-slug]
```

> [!IMPORTANT]
> Chat- and agent-made branches change repo code, so the job that runs that code holds no credential:
> a branch can only shape its own preview. The deploy job runs no repo file, writes
> `/replypen-revision.json` = `{"revision": "<sha>"}`, and is the check-run ReplyPen waits for.

`CLOUDFLARE_API_TOKEN` (repo secret) = `CF_SITES_DEPLOY_TOKEN`, an account-owned token limited to Workers
Scripts Write + Account Settings Read; `CLOUDFLARE_ACCOUNT_ID` is a repo variable.

| Step | What | Notes |
|---|---|---|
| preflight | a same-named Worker in the shared account must already be ours, and this machine's record must not name another repo | refuses before any write (the first deploy would overwrite it); the record is written only once the repo step proves the repo is ours, so a refused run leaves none |
| repo | `POST /repos/replypen/site-template/generate`, cancel the generate commit's own deploy run (it would fail on the unnamed Worker and mail the kickstarter), fill `__WORKER_NAME__`/`__SITE_NAME__`/`__PROJECT__`/`__TENANT__` (no tenant ⇒ `__PROJECT__/__TENANT__` → `<project>`), push main | `--adopt`: existing repo, checks `wrangler.jsonc` name = Worker. Any framework works (the build job runs `build.sh`, the deploy reads `assets.directory`). The repo must carry `.github/workflows/deploy.yml` |
| github app | add the repo to the `replypen` App on the org | id via `GET /orgs/<org>/installations` (gh login); `PUT /user/installations/{id}/repositories/{repo}` with the PAT. Refuses while it lacks Checks/Statuses read (prints the accept URL; else chat edits fail "could not authenticate with GitHub"). Where no token may list/edit app repos (org forbids classic PATs) it prints "unverifiable, add by hand" + the settings URL and continues; the mirror refresh proves it |
| deploy | `gh secret set` (token on stdin) + `gh variable set`; fast path: check-run `Website deploy` on the head sha succeeded (an in-progress one is awaited) and the live site already serves it. Else `gh workflow run deploy.yml --ref main` and follow **that** run (a `workflow_dispatch` run on the head sha that did not exist before; never "any newer check", since an older push run can still land a failure) to its conclusion. Then live 200 + name, `/replypen-revision.json` = sha | the first deploy creates the Worker. Secret re-set every run (unreadable; converges a rotated token) |
| ReplyPen mirror | `rp project repo add name=site role=website live_url preview_url_template deploy_check="Website deploy" revision_path=/replypen-revision.json form_challenge=turnstile` + `dev mirror refresh --expect-sha` | `--mirror-name` if the tenant has another `site`. `form_challenge` only when `_data/site.yml` has a `turnstile_sitekey`, so the server never demands a token the page can't produce |
| screenshots | Browser Rendering, 390 px + 1280 px full page | 429 = free-tier rate limit, retried |

**Ownership (never touch someone else's site).** Only this machine's record
(`~/.local/state/website-kickstart/<account>-<worker>.json`, written by the run that found the Worker free and
created it) proves a Worker is `<org>/site-<slug>`'s: it must name that exact account + Worker + repo. Nothing
the Worker serves counts (a fork keeps the history; the revision marker is spoofable content). No record ⇒
`--adopt` (provision) or `--force-orphan` (teardown); a record naming another repo is refused even with those
(pick another slug, or delete the record if it is wrong). An existing repo this machine did not personalise
(no `repo_id` in the record) needs `--adopt`. Subprocesses get a minimal env
and stdin `/dev/null` (the deploy token reaches `gh` on stdin only); known secret values are redacted from
all output. `--name` is written as a JSON-encoded YAML scalar and parsed back before the push.

**Env** (`~/.config/mise-env/replypen/replypen.env`, hence `mise -C …/replypen exec`):
`CF_SITES_USER_TOKEN` (operator reads + teardown: list/delete Workers), `CF_SITES_DEPLOY_TOKEN` (goes only into
the repo secret), `GH_SITE_PROVISIONING_PAT` (classic, `repo` + `read:org`; an org that forbids classic PATs,
e.g. `pro-backup`, gets the `gh` login token instead), `CF_BROWSER_RENDERING_TOKEN`; plus a `gh` login that
owns the org (sets secrets/variables, dispatches) and an `rp` login. Account default: Rootcause Sites
`60c5feed78b351b48868d3a691184c4b`.

**Verify:** the summary's `deploy run` link is green; `curl https://<live>/replypen-revision.json` names
the head sha of main; a chat edit opens a branch whose `Website deploy` check posts a preview URL. Rerunning
the same command must report every step as already done. Tests (fake GitHub/Actions/Cloudflare/rp world):
`uv run --no-project --with pyyaml --with pytest pytest skills/website-kickstart/tests -q`.

**After:** the rest of the path (refresh, embeds, checks, chat edit loop, domain, findable) is
[playbook.md](playbook.md); keep the site's `AGENTS.md` current (the chat agent gets it pasted; what belongs there:
[docs/website-context.md](../../docs/website-context.md)); coding agents on a laptop use the global `website-dev`
skill. Once a site lives on its own domain, reruns need `--live-url https://www.<domain>`, else they reset the
mirror to workers.dev. Operator-only extras (zone in another Cloudflare account: a route proxy Worker; apex + `www`
Single Redirect with `CF_SITES_USER_TOKEN`): ReplyPen's internal tenant-sites playbook.

**Throwaway:** `--teardown site-<slug>` first disables `deploy.yml` and cancels its queued/in-progress runs,
waiting (≤2 min) until none is active, since a queued run still holds the secret and would recreate the Worker;
still active ⇒ it stops with nothing deleted. Then it removes the rp mirror, the Worker, App access and the
repo's deploy secret, and renames the repo to `site-<slug>-teardown-<ts>` and archives it (our tokens lack `delete_repo`;
it prints the delete command). Ownership (record or `--force-orphan`) is proven first (wrong org = refusal,
nothing changed); a missing repo is an error. Rerun resumes a partial teardown: the renamed repo is found via the record or GitHub's
redirect, deletes retry and treat 404 as done.
With `--self-service` it works in the org's hosting account (`hosting.json`) with the member's deploy token, and
leaves App access alone (the App is on All repositories).
