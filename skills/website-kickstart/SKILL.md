---
name: website-kickstart
description: Start and operate a tenant's chat-editable public website, the shared core under each SaaS's company wrapper. playbook.md is the whole path (zoom in, captured + refreshed teaser preview, embeds, screenshot checks, chat edit loop, go-live on the tenant's domain, findability, teardown); kickstart_site.py provisions a site in one command, adopts an existing repo (--adopt) or tears down a throwaway (--teardown); customer team members run it with --self-service on their own gh + rp logins. Use for "maak een website voor deze praktijk/dit kamp", "new tenant site", "teaser/demo site", "zet de website op het eigen domein", moving a site repo onto the standard deploy, or an anonymous FAQ chat on such a site that answers from its own pages (chat.md).
---

> [!IMPORTANT]
> **Start at [playbook.md](playbook.md)**: the whole tenant-site path with its CLI calls; your company wrapper skill
> adds only its own facts. This file is the provisioning command. **Not the operator?** You are a customer team
> member with your own `gh` and `rp` logins: use [§ Self-service](#self-service-customer-team-members-own-logins).
> Everything below it is the operator path.

# website-kickstart — zero-click site provisioning

**Intent:** a new tenant website costs one command and no dashboard clicks; the tenant then edits it through
ReplyPen chat (replypen `.agents/skills/features/website-editing.md`). Every step reads live state first, so a
rerun after a failure continues where it stopped.

**North star: no site goes live with an unguarded contact form.** Every form is bot-checked by default
(Cloudflare Turnstile, one fleet widget, verified by ReplyPen before any mail goes out); the only human step
is adding a custom domain to the widget. Contract and limits: replypen `.agents/skills/features/website-forms.md`.
The command below is the operator path (Cloudflare + GitHub admin creds, shared "Rootcause Sites" account).

```bash
KS=~/code/replypen/replypen-brain-skills/skills/website-kickstart/scripts/kickstart_site.py
mise -C ~/code/replypen/replypen exec -- uv run -q $KS <github-org> <slug> \
  --project <rp project> (--tenant <rp tenant> | --project-scope) --name "<name as on the site>" [--dry-run]
```

Flags: `uv run -q $KS --help`. Scope is explicit: `--tenant` = a tenant's site (tenant mirror, form →
`/forms/<project>/<tenant>`); `--project-scope` = the **project's own site** (no tenants): project mirror, so an
inherited tenant can't capture it, form → `/forms/<project>`, landing in the project's tenant-less mailbox. Never
invent a tenant just to host a site.

> [!IMPORTANT]
> **One site per tenant, also for design proposals.** Several looks for a customer to choose from live in that
> tenant's `site-<slug>`, never extra Workers or repos: `main` = direction A, branches `variant-b`/`variant-c` =
> the others (branch previews), and `/voorstellen` = the tenant's private proposal page linking them
> ([playbook § 2b](playbook.md#2b-design-proposals-several-directions)). The chosen style becomes `main`, the
> rest is deleted.

A refresh of an existing site starts from that site's own look, never from the template's
([playbook § 2](playbook.md#2-teaser-preview-their-own-site-refreshed)), and every such proposal ships an old-vs-new
report ([before-after.md](before-after.md): the live site vs the preview, one row per changed section); to compare
treatments of one element in
place, and for a site with no old version, see `website-dev`'s
[design references](https://github.com/replypen/replypen-skills/blob/main/skills/website-dev/references/design.md).

**Company sites carry a fixed credit line** ([`scripts/made_by.py`](scripts/made_by.py) `COMPANIES`): KampAdmin's
("Website gemaakt met KampAdmin via Tippi") on `kampadmin*` projects, DentAI's ("Gemaakt met ❤ door DentAI") on
`dentai*`. The fill step adds it under every page, and a `build.sh` check fails the deploy when it is missing,
reworded or restyled; a proposal page (`proposal_page.py` `credit`) carries it too. Other projects' sites get
nothing. Existing site: `python3 scripts/made_by.py <repo> --company dentai` on a branch → preview → owner's OK.
Only the company lifts it for one site, with a `.made-by-exempt` file (reason inside; the chat agent cannot write
dotfiles).

Repo + Worker = `site-<slug>`; live `https://site-<slug>.rootcause-sites.workers.dev`, previews
`https://<branch>-site-<slug>.rootcause-sites.workers.dev`. Output: `✓/✗ step — detail` per step, then a
summary (repo, URLs, deploy run, screenshots in `--out`, default `~/Downloads`) and a chat sentence to try. ~3 min.

## Self-service (customer team members, own logins)

**Intent:** a customer's own people provision, build and publish their tenants' sites and later move one to the
tenant's domain, with no ReplyPen operator per site. Hosting stays a ReplyPen-managed service: one **Cloudflare
account per customer** under ReplyPen's login ("ReplyPen Sites - <Customer>"), because Workers tokens are
account-wide: whoever can edit a site's workflow can read its deploy secret, so the account is what keeps one
customer off another's sites. Nobody at the customer gets a Cloudflare login. Repos live in the customer's own
GitHub org.

**Who can run it:** a member of the GitHub org (the creator is repo admin), read on `replypen/site-template`,
project admin in ReplyPen (`rp --project <p> project member ls` → `admin: true`), and the customer's deploy
token: in the env var [`hosting.json`](hosting.json) names, or saved as `<ENV>=…` in its `deploy_token_file`
(chmod 600; ReplyPen sends it). A teammate continuing an existing site needs no token (the repo secret stays).
Which project's tenants the sites attach to: `replypen_project` in `hosting.json` and the company wrapper.

```bash
git -C ~/code/replypen/replypen-brain-skills pull --no-rebase -q || gh repo clone replypen/replypen-brain-skills ~/code/replypen/replypen-brain-skills
KS=~/code/replypen/replypen-brain-skills/skills/website-kickstart/scripts/kickstart_site.py
uv run -q $KS <org> <slug> --self-service --project <rp project> --tenant <rp tenant> --name "<name on the site>"
```

It creates `<org>/site-<slug>`, sets the repo's deploy secret from your token (GitHub Free cannot share org
secrets with private repos), deploys main to `https://site-<slug>.<subdomain>.workers.dev`, registers and
refreshes the tenant's `role=website` mirror and clones to `~/code/<org>/site-<slug>`. Rerunnable. Then the
repo's `AGENTS.md` + the global `website-dev` skill drive build, look, preview, publish. Stops with the fix when:

| Message | Fix |
|---|---|
| `<ENV> is not set on this machine` | get the customer's deploy token from ReplyPen into your env |
| `no ReplyPen hosting account for GitHub org …` | ReplyPen adds the org to `hosting.json` ([one-time setup](#one-time-setup-replypen-once-per-customer)) |
| mirror refresh `ReplyPen's GitHub App cannot read <org>/site-…` | org owner: App `replypen` → All repositories, rerun |
| `already serves a site, so Worker … is taken` | pick another slug |
| `Not Found` on `site-template/generate` | ask ReplyPen for read on `replypen/site-template` |

### One-time setup (ReplyPen, once per customer)

A ReplyPen operator does this (customers ask ReplyPen; steps in ReplyPen's internal tenant-sites playbook):
1. A Cloudflare account per customer, its workers.dev subdomain, optionally a Cloudflare for SaaS zone (custom
   domains) and a Turnstile widget of its own.
2. Scoped tokens: deploy (Workers Scripts Edit + Account Settings Read, this account only) for the members; host
   (SSL/Certificates + Workers Routes + DNS, the SaaS zone only) for the box.
3. A `hosting.json` entry for the GitHub org; App `replypen` on All repositories; site creators are org members.

### Moving a site to the tenant's own domain

[playbook.md § 4](playbook.md#4-go-live-on-the-tenants-domain).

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

`CLOUDFLARE_API_TOKEN` (repo secret) = `CF_SITES_DEPLOY_TOKEN` (Workers Scripts Write + Account Settings Read
only); `CLOUDFLARE_ACCOUNT_ID` is a repo variable. Any framework works: the build job runs `build.sh`, the deploy
reads `assets.directory`.

Steps (`kickstart_site.py` `STEPS`, one `step_*` method each; `--dry-run` prints the writes): preflight → repo (generate from
`replypen/site-template` and fill the `__…__` placeholders, or `--adopt`) → GitHub App access → deploy → ReplyPen
mirror (`rp project repo add … role=website`, then `rp dev mirror refresh --expect-sha`) → screenshots (+ local clone with `--self-service`/`--clone-to`). Gotchas
the code handles but you may meet:

- **App access needs Checks/Statuses read** on the `replypen` App, else chat edits fail "could not authenticate
  with GitHub"; the step prints the accept URL. An org that forbids classic PATs gets "unverifiable, add by
  hand" + the settings URL; the mirror refresh proves it.
- **Deploy waits on its own `workflow_dispatch` run**, never "any newer check": an older push run can still land a
  failure. The secret is re-set every run, so a rotated token converges on rerun.
- **`form_challenge=turnstile`** is set on the mirror only when `_data/site.yml` has a `turnstile_sitekey`, so the
  server never demands a token the page can't produce. `--mirror-name` when the tenant already has a `site`.
- **Screenshots** (Browser Rendering, 390 + 1280 px): a 429 is the free-tier rate limit, retried.

**Ownership (never touch someone else's site).** Only this machine's record
(`~/.local/state/website-kickstart/<account>-<worker>.json`, written by the run that found the Worker free and
created it) proves a Worker is `<org>/site-<slug>`'s. Nothing the Worker serves counts (a fork keeps the history;
the revision marker is spoofable content). No record ⇒ `--adopt` (provision) or `--force-orphan` (teardown); a
record naming another repo is refused even with those (pick another slug, or delete the record if it is wrong).

**Env** (`~/.config/mise-env/replypen/replypen.env`, hence `mise -C …/replypen exec`):
`CF_SITES_USER_TOKEN` (operator reads + teardown), `CF_SITES_DEPLOY_TOKEN` (goes only into the repo secret),
`GH_SITE_PROVISIONING_PAT` (classic, `repo` + `read:org`; an org that forbids classic PATs gets the `gh` login
token instead), `CF_BROWSER_RENDERING_TOKEN`; plus a `gh` login that owns the org and an `rp` login.

**Verify:** the summary's `deploy run` link is green; `curl https://<live>/replypen-revision.json` names
the head sha of main; a chat edit opens a branch whose `Website deploy` check posts a preview URL. Rerunning
the same command must report every step as already done. Tests (fake GitHub/Actions/Cloudflare/rp world):
`uv run --no-project --with pyyaml --with pytest pytest skills/website-kickstart/tests -q`.

**After:** the rest of the path is [playbook.md](playbook.md); keep the site's `AGENTS.md` current (the chat agent
gets it pasted; what belongs there: [docs/website-context.md](../../docs/website-context.md)). Once a site lives on
its own domain, reruns need `--live-url https://www.<domain>`, else they reset the mirror to workers.dev.
Operator-only extras (zone in another Cloudflare account, apex + `www` redirect): ReplyPen's internal tenant-sites
playbook.

**Throwaway:** `--teardown site-<slug>` (add `--self-service` for a customer account) proves ownership first, then
disables `deploy.yml` and waits (≤2 min) until no run is active, since a queued run still holds the secret and
would recreate the Worker; still active ⇒ it stops with nothing deleted. Then it removes the mirror, Worker, App
access (not in self-service: the App is on All repositories) and deploy secret, and renames + archives the repo
(our tokens lack `delete_repo`; it prints the delete command). A rerun resumes a partial teardown.
