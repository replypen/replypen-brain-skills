# Tenant website playbook: start and operate a tenant's site

The shared, company-neutral path from "this tenant has no site with us" to "live on its own domain, edited in
chat". Each SaaS keeps a thin **company wrapper** skill in its own repo that fills in the
[wrapper contract](#wrapper-contract) and links here; anything generic learned on a site goes into this file.

```mermaid
flowchart LR
  Z[1 Zoom in] --> T[2 Teaser preview] --> E[3 Edit loop] --> G[4 Go live] --> F[5 Findable]
  T -.throwaway.-> X[6 Teardown]
```

| Plane | Where |
|---|---|
| Provision (repo, deploy, mirror) | [SKILL.md](SKILL.md) (`kickstart_site.py`), customer staff: [§ Self-service](SKILL.md#self-service-customer-team-members-own-logins) |
| Build, look, preview inside a site repo | global skill [`website-dev`](https://github.com/replypen/replypen-skills/tree/main/skills/website-dev) + the site's `AGENTS.md` ([what belongs there](../../docs/website-context.md)) |
| Website chat (anonymous FAQ assistant answering from the site's pages) | [chat.md](chat.md) + drop-in files in [chat/](chat/) |
| Public knowledge: the site is the one copy of public facts, read by the website chat and the tenant's mail/phone runs | [public-knowledge.md](public-knowledge.md) |
| Findability report | global skill [`findability-score`](https://github.com/replypen/replypen-skills/tree/main/skills/findability-score) |
| ReplyPen operator, once per customer (Cloudflare account, deploy tokens, SaaS zone, widget) | ReplyPen-internal tenant-sites playbook; customers ask ReplyPen, see [§ One-time setup](SKILL.md#one-time-setup-replypen-once-per-customer) |

Shell names used below: `KIT=~/code/replypen/replypen-brain-skills/skills/website-kickstart`, `P`/`T` = ReplyPen
project/tenant, `ORG` = the GitHub org, `SUB` = the account's workers.dev subdomain (all from the wrapper).

## Wrapper contract

A company wrapper holds only these, plus its house rules and prices:

| Fact | Example shape |
|---|---|
| GitHub org + hosting entry | `hosting.json` key (account id, `SUB`, deploy token env + file) |
| ReplyPen project the sites attach to | the project whose tenants' admins edit in chat |
| Tenant slug source | where `T` and the tenant's current site URL come from |
| Embeds | the SaaS's booking/agenda/registration include, its demo mode, its `shoot.py --hook` file |
| House rules | credit line, favicon, link targets, password gate, wording rules |
| Website chat | domain rules for the brain (e.g. no medical advice), chat credit line, golden-questions file ([chat.md](chat.md)) |
| Domain path | [A: CNAME](#a-tenant-keeps-its-dns-cname-default) or [B: we run the zone](#b-we-run-the-tenants-dns-zone) |

## 1. Zoom in on a tenant

Read-only, before building anything: does the tenant already have a site, repo, Worker, mirror, domain?

```bash
rp --project $P --tenant $T project repo ls                     # role=website mirror: repo, live_url, preview template
gh repo view $ORG/site-$T --json url,pushedAt 2>/dev/null       # repo exists?
curl -s https://site-$T.$SUB.workers.dev/replypen-revision.json # Worker serves which commit (= main's sha)?
rp --project $P --tenant $T project site domain status www.<domain>   # own domain connected?
```

Mirror but no repo, or a repo whose `wrangler.jsonc` names another Worker: stop and sort ownership first
(SKILL.md [§ Deploy pipeline](SKILL.md#deploy-pipeline), **Ownership**). Everything present: skip to [§ 3](#3-edit-loop-chat).

## 2. Teaser preview: their own site, refreshed

**Intent:** a preview good enough for a Loom in which the tenant thinks "that's our site, the same, yet fresher and
with what matters to us", built before they ask. No CMS, no Cloudflare login for anyone at the tenant.

> [!TIP]
> **Which ask is it?** "A copy of our site, only better" → this section. "Two or three styles to propose" → build
> this one first as direction A, then [§ 2b](#2b-design-proposals-several-directions).

1. **Ask once:** "which 2-3 things should this site do better?" (the tenant, or the account owner for them; not a
   gate). No answer → pick them from the capture (booking only by phone, offer hard to find, no search, cramped
   phone view). These fixes are what the Loom shows.
2. **Capture** the current site (text per page, images, colours/fonts, 390 + 1280 screenshots):
   `uv run python $KIT/scripts/capture_site.py <url> --out /tmp/site-capture/$T`. Large site: menu pages first.
3. **Kickstart** the repo, Worker and chat mirror: [SKILL.md § Self-service](SKILL.md#self-service-customer-team-members-own-logins)
   (`kickstart_site.py $ORG $T --self-service --project $P --tenant $T --name "…"`). `--dry-run` shows the shared
   account's URLs; trust the real run's `hosting` line.
4. **Rebuild recognisably** on a branch with `website-dev`. **Start from the old site, not from the template:** the
   template is plumbing (build, deploy, form, stats, SEO tags, embeds), never the look. The owner must think "this
   is still our brand, only better in the details", with as little change management as possible.
   - **Keep:** their copy verbatim (fix typos only), menu labels and order, **the same URLs** (also odd ones; a
     removed page gets a `_redirects` 301; run `old_urls.py` already for the preview: language prefixes (`/nl/…`) and an old
     privacy page are the usual misses, and an old privacy text may describe tracking the new site no longer does), logo, photos and favicon self-hosted (CSP `img-src 'self'`, WebP/JPEG
     ≤ 1600 px), colours and fonts self-hosted (a paid font gets a free stand-in behind one CSS token). Every
     language the old site has gets its twin (`website-dev` `multilingual.md`). Never invent facts, prices or
     reviews; facts live once in `_data/site.yml`. A map the old site had (a Google Maps embed, an OSM widget)
     comes back as a static Mapbox image in the site's colours, linked to directions, on the company's Mapbox
     account; a site without one gets it beside the contact address (`website-dev` `mapbox.md` §§ 0 and 3).
   - **Keep the look and feel too:** header and menu style (alignment, case, weight, button shapes), hero
     composition (photo crop, where and how big the title sits, its shape), section order and rhythm, type scale,
     signature shapes. Measure them from the capture (computed styles, 1280 + 390 shots), write the numbers down
     first (a short look note in the PR body: header behaviour, hero geometry, palette, type scale, shapes) and build
     against it; never paste their stylesheet. Measurements stop template drift better than any warning. Re-measure on
     every rework, also on a site once built as the reference: it can have drifted into the template since. The inner-page frame counts as much as the home (photo band,
     title position, sidebar card, round photos, list bullets), and a hero photo keeps its own aspect: a CSS
     `cover` with a tall `min-height` zooms it into a blurred crop on phones (Molaar, 2026-12).
   - **Change only what is objectively better on today's web**, each change a fix you can name: legibility and
     contrast, a phone layout that works, speed and image weight, a clear way to book or call, an urgent-help path,
     accessible menu and focus, `<details>` FAQ, `<dialog>` lightbox (`website-dev` `interactions.md`). A sticky
     header, task cards or a new hero only where the old site fails at that job, never as a house style.
   - **No family resemblance:** every site from this kit must look like its own old site, not like its siblings.
     Put the new home next to two other kit-built sites: same header, same card trio, same hero → redo it.
   - **The pain point, solved on the page:** usually the SaaS's own embed where the visitor decides (below), styled
     in the site's own look.
5. **Embeds (generic hook):** the company wrapper owns the include (booking widget, agenda, registration iframe),
   its data source and its `--hook` check. Rules for every embed: an unsolicited preview runs it in **demo/test
   mode** and never touches real customer systems; live only after the tenant agreed. Every button goes somewhere
   real and safe (a dead button hurts a demo more than a missing feature). **A demo looks real:** no "demo",
   "example" or "nothing gets booked" label in the embed or the copy around it (the owner must not erase words in
   their head; the preview is unlisted and noindex, and the honest "nothing is booked yet" goes in the hand-off mail).
   It writes nothing and its last step sends the visitor to the real channel ("online booking opens soon, call to
   secure this time"), never claims a booking. The real way to book (call) keeps the filled primary button and the
   copy before the embed leads with it. Embeds that load API images lazy-load them. Put the embed's rule in the site's `AGENTS.md`: the chat agent reads only that file.
6. **Prelaunch, not findable:** `noindex` in a meta tag **and** an `X-Robots-Tag` header from one flag that is
   true only when `url:` in `_data/site.yml` is the real domain. `robots.txt` stays **without** `Disallow` (a
   blocked crawler never sees the noindex). Optional: a visible test banner, removed at go-live.
7. **Check** every page at 390 + 1280 (exit 0 = every page 200, no overflow, no console/CSP errors, hooks pass):
   ```bash
   (cd ~/code/$ORG/site-$T && bash build.sh && pnpm dlx wrangler@4 dev --port 8787) &
   uv run --with playwright python $KIT/scripts/shoot.py http://localhost:8787 / /contact … \
     --out /tmp/$T-shots [--map /locaties] [--gallery] [--hook <wrapper>/scripts/<embed>_check.py]
   ```
   Look at the PNGs yourself. Turnstile's 400 on `localhost` is expected (the widget knows real hostnames only).
   `shoot.py` passing proves nothing about looks: a hero title wrapping one word per line passes every gate.
8. **Old vs new, side by side, every page:** shoot the live old site and the preview with the same scenes at 1280
   and 390 (`ui-before-after`: `ui-shoot` on both base URLs, `ui-compare` → `before-after.html`) and walk every
   pair. Each visible difference is either a named improvement or reverted; broken composition (cramped columns,
   words stacked one per line, overlapping text and photo, a button squeezed into a column, a lost signature shape)
   is a bug. Then build the **standard deliverable** from it, one row per changed section with drawn callouts, header
   and footer once: [before-after.md](before-after.md). It is the evidence for step 9 and the Loom.
9. **UI council on the first build, always** (`ui-council` § New site or marketing pages, latitude **low**):
   A = the live old site, B = the preview; Opus builds, other providers judge, blind, on **unannotated** section
   shots of both **and** the HTML (a judge given only PNGs misses dead links, contrast and focus loss). Add a `Direction fit`
   row, "recognisably the same practice and brand, only better in the details"; a judge that wants a redesign is
   overruled by that row. The brief also names the embed as the pain point that stays visible, unlabelled on
   purpose on a noindex preview (it books nothing and ends at "call to secure this time"), else judges spend their
   items asking to hide or label it every round. Fix must/should,
   re-run step 8.
10. **Findability score:** old site vs the preview, one plain nl/en page for the Loom
   ([findability-score](https://github.com/replypen/replypen-skills/tree/main/skills/findability-score)). An old
   score far below what the site looks like, or 0-1 pages crawled: check the crawl really fetched it (bot filter,
   user agent) before quoting a number; quote it as an audit result, not as proven search traffic. Fixes it
   finds follow `website-dev` `seo-geo.md`.
11. **Ship the preview:** PR → `Website deploy` green → check the branch preview → merge. A first push that starts no
    run (or a dispatch stuck in the queue): `wrangler preview --name <branch>` with the deploy token is the same
    command CI runs. For a site not public
    yet, `main` on `https://site-$T.$SUB.workers.dev` *is* the demo URL (noindex). Recheck it with `shoot.py`.
12. **Show the edit loop once** ([§ 3](#3-edit-loop-chat)): a small visible change that invents nothing (a button
    label), left open for the tenant to publish or decline.
13. **Hand-off** to the account owner: preview URL, the old-vs-new report ([before-after.md](before-after.md); the tenant may get it next to the findability
    report), the 2-3 fixes, a Loom script (old vs new side by side → each fix
    on screen → the embed/search/map → phone view → one chat edit → publish), and what still needs the tenant.
    Keep the capture and the teaser internal: no tenant screenshots in public material.

## 2b. Design proposals (several directions)

**Intent:** the tenant picks a style from two or three real, clickable options. A = the [§ 2](#2-teaser-preview-their-own-site-refreshed)
refresh (familiar); B and C take more liberty for the visitor's jobs, one notch above the best sites in the
tenant's field, still classy. The wrapper sets the depth (home only, or the main pages) and the audience.

- **One lead job per direction, from the tenant's own facts:** first list what the home must answer for this
  audience (urgent help, who may come as a new client, people, place, price terms the tenant states) and lift those
  facts verbatim from inner pages; then give each direction a job only this tenant can answer ("everything under one
  roof", "new patients welcome again"). Generic leads (faces, tasks) come out as colour swaps. Every hero button must
  serve who its destination serves (an agenda for existing clients is not a new-client button).
  A limit (a client stop, short phone hours) is stated plainly, the hard "no" first and the exceptions after, and can
  become a direction's signature visual (an hours chart); a row of years or steps says what each number means.
- **Really different:** layout, type and structure, not only colour. Siblings in one batch (several tenants, one
  night) differ too: keep a one-line-per-direction log the builders read before they start.
- **Their brand in every direction:** logo colours, their photos and icons, their utility bar (phone, mail, socials)
  visible top, side or footer. Their copy and facts are locked: never invented reviews, prices or claims. Mostly
  familiar; one direction may be playful.
- **An agency-designed old site:** borrow brand assets, never the agency's layout, fonts or hero; a direction close to
  it says "only if allowed". Self-built: no note.
- **Show, don't explain:** no blocks naming our own requirements. A metaphor may shape the style (tickets, tags),
  never the copy.
- **Finish:** useful decoration only, full rows (as many tiles as the columns hold), readable sans, hero content above
  the fold, no large empty areas, no AI tells (UI emoji, thick accent edges, meaningless numbering, countdowns with
  seconds, edge-touching blocks); cards get an edge or fill and a hover. A visibly AI-inspired direction says so in its minuses.
- **Branches, not copies:** one branch per direction (`variant-b`, `variant-c`) from `main`, previewed at
  `https://variant-b-site-$T.$SUB.workers.dev`; `main` stays A. Bring `main` in with a merge, never a rebase of a pushed branch (force-push is
  refused).
- **Council** at latitude **medium**, A scored blind on the same rubric so scores compare (the faithful A lands 2-4
  points under B/C: an honest number for the tenant); the demo embed stays unlabelled (§ 2 step 5). Measure contrast
  before accepting a judge's contrast item. One builder per tenant, ~2 h for B + C with two council rounds.
- **Proposal page, one per tenant** (never several tenants on one page: it is shared with that tenant), at
  `/voorstellen` on the tenant's own preview behind its password gate (`website-dev` `site_gate.py on`):
  `uv run $KIT/scripts/proposal_page.py <proposal.json> --out ~/code/$ORG/site-$T/voorstellen` (spec in its
  docstring; regenerate, never hand-edit). Per direction: letter + short name, desktop shot with the phone overlapping,
  "waar komt dit vandaan", 2-3 honest pluses and minuses, open link (`?toegang=` on other preview hosts: the gate
  cookie is per host). Plus, when measured: before vs after of A ([before-after.md](before-after.md)) and the
  findability gain (findability-score `scores.json`), each with a link to the full report. **No judge or council
  scores** on it: they steer the choice. `layout` is the wrapper's call: `primary` = A is the proposal, B/C below as
  other ideas; `equal` = equal columns. `credit` carries the company's required credit line.

## 3. Edit loop (chat)

Tenant admins edit in ReplyPen chat: ask → PR + branch preview → host screenshots it and reviews it → card →
**Publish** = merge = live. The same from a terminal:

```bash
rp --project $P --tenant $T project chat send --lane setup "<ask>"               # prints session, cards, moves
rp --project $P --tenant $T project chat card <session> <change> --lane setup --wait
rp --project $P --tenant $T project chat decide <session> <change> publish|decline --lane setup
rp --project $P --tenant $T dev mirror refresh --repo site --expect-sha $(git -C ~/code/$ORG/site-$T rev-parse HEAD)
```

The last line after you merge something yourself: until the mirror holds that commit, the chat agent still sees the
old site. Lasting site facts and rules go into the site's `AGENTS.md`.

**Operate the Worker** with the account's deploy token (never a broader key):

```bash
export CLOUDFLARE_API_TOKEN=<the hosting entry's token> CLOUDFLARE_ACCOUNT_ID=<its account_id>
pnpm dlx wrangler@4 deployments list --name site-$T   # what is live; `wrangler rollback` undoes a bad deploy
pnpm dlx wrangler@4 tail site-$T                      # live request log
CI=true pnpm dlx wrangler@4 preview delete --name <branch>   # stale preview of a closed PR (harmless otherwise)
```

## 4. Go live on the tenant's domain

Only after the tenant agrees. Before any switch:

- **Old URLs:** `python3 -I $KIT/scripts/old_urls.py <old sitemap> https://site-$T.$SUB.workers.dev` → every page
  200 or a 301 in `_redirects`.
- **Form bot check:** the domain goes on the account's Turnstile widget **before** the form shows there, else the
  form cannot be sent: `$KIT/scripts/turnstile_domain.sh <apex>` (wrangler OAuth login; a customer's own widget:
  usage in the script header). `project site domain add` names it as a step.
- **Replacing WordPress?** `rp --project $P project knowledge sync get`: a `supporthero` (WordPress REST) source on
  that domain breaks the daily KB sync; publish a WP-shaped feed from the new site first.

### A. Tenant keeps its DNS: CNAME (default)

No nameserver move, no mail risk (Cloudflare for SaaS custom hostname; the account needs a SaaS zone).

```bash
rp --project $P --tenant $T project site domain add www.<domain>   # prints the one DNS record; rerun until live: true
```

1. The tenant adds `www CNAME <target>` (DNS only, not proxied, if their DNS is on Cloudflare) and forwards the
   bare domain to `https://www.<domain>`. Send them [tenant-domain-guide.md](tenant-domain-guide.md), translated.
2. Rerun `add`: certificate, route and bot check follow; at `live: true` ReplyPen's live address moves to it.
3. [§ 5 Findable](#5-findable-at-go-live). Undo: `project site domain rm www.<domain>` (back to workers.dev).

### B. We run the tenant's DNS zone

When the SaaS sells domain management. **Mail is the risk, not the website:** snapshot first, nameservers last.

1. **Snapshot** every domain: `python3 -I $KIT/scripts/dns_snapshot.py <domains> --names <extra>` plus an export
   from the old DNS panel; commit both to the site repo's `ops/` (ignored by the build).
2. **Zone** in the company's Cloudflare account: copy every mail/service record 1:1, drop what dies with the old
   host. DMARC: keep their policy.
3. **Site hostname** as in A (`www CNAME <target>`, DNS only); apex and extra domains: proxied `A 192.0.2.1` plus
   one zone **Single Redirect** to `https://www.<domain>` keeping path and query
   (`concat("https://www.<domain>", http.request.uri.path)`, 301, preserve query string).
4. **DNSSEC** off at the old registrar and the DS TTL waited out **before** the switch (else validating resolvers
   drop the domain, mail included); re-enable afterwards.
5. **Nameserver switch** outside the tenant's peak; rerun `domain add` until `live: true`. Verify mail in and out,
   the redirects (with a query string), deep links in the SaaS's own mails.
6. **Old host** cancelled by the tenant after 1-2 quiet weeks, after a backup and a check that no mailbox or
   service still lives there. A builder-bought domain (e.g. Wix) can usually take custom nameservers without a
   registrar transfer.

## 5. Findable at go-live

Same day as the switch:

- `url:` in `_data/site.yml` → `https://www.<domain>` on `main` (branch + merge, or ask the chat): lifts the
  noindex, adds `Sitemap:` to `robots.txt`, makes canonical/Open Graph URLs absolute. Remove any test banner and
  password gate.
- `rp --project $P --tenant $T project repo set site live_url=https://www.<domain>` if `domain add` did not;
  later kickstart reruns need `--live-url https://www.<domain>` (SKILL.md **After**).
- `*.workers.dev` stays noindex (absolute-URL rule in `_headers`). Never `workers_dev: false`: it kills the preview
  URLs the chat publish flow uses.
- Verify: `curl -sI https://www.<domain>/ | grep -i robots` empty, no robots meta, `robots.txt` has the sitemap,
  JSON-LD on the homepage from `site.yml` facts only, workers.dev still noindex, the contact form sends.
- Cookies: what the live site stores is listed (`website-dev` `consent.md`); anything not strictly necessary gets
  the banner or click-to-load first.
- Search Console, analytics, Google Business: the tenant's own accounts. On request, add their verification TXT.
- **Visitor statistics:** the template ships `stats: baseline` (ReplyPen's own cookieless counter; its
  `stats_endpoint` gets the template placeholders filled). An older site lacks the pieces: copy them from
  `replypen/site-template` now; a site with its own privacy page gets the same text
  ([website-dev `references/stats.md`](https://github.com/replypen/replypen-skills/blob/main/skills/website-dev/references/stats.md)).
  Check the website mirror's `live_url` is the real domain (beacons from any other origin are dropped), then set
  `traffic: {source: replypen, replypen: {project: $P, tenant: $T}}` in the site repo's `.findability/site.yml`
  (findability-service `references/data.md` § Traffic). Next day: `rp project site stats --project $P --tenant $T`.

## 6. Teardown

A throwaway preview: `kickstart_site.py … --teardown site-$T` (add `--self-service` for a customer account);
what it removes and in which order: SKILL.md [§ Deploy pipeline](SKILL.md#deploy-pipeline), **Throwaway**.
