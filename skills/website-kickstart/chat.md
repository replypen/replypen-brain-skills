# Website chat: an anonymous FAQ assistant on a site we host

A visitor asks practical questions on a tenant's public site. The chat answers **only from that site's own
pages**, links the page, and otherwise sends the visitor to the organisation's phone or e-mail.

It is ReplyPen's anonymous public chat (replypen `chat/widget.md` §"Anonymous public website chat"), one flat
project per site. Your company wrapper adds the domain rules (medical, child data, …), the credit line and its
golden questions.

The public posture is text only and one conversation: no "+" (no photos, files or page screenshot), no history or
New; reopening within a day shows the visitor's last conversation, later it starts fresh. Nothing to configure.
`data-rc-uploads="on"` on the loader tag brings the "+" back; the brain still never assesses a photo.

First live use: DentAI De Kies (`dentai-de-kies-public`, `dentai-org/site-de-kies`). Earlier: ProBackup
(`pro-backup-public`, an Astro site with a help-center bundle).

```mermaid
flowchart LR
  site["site repo<br/>data file + pages"] -->|build| kb["/replypen-kb.json<br/>every non-noindex page"]
  kb -->|hourly + after deploy| proj["flat ReplyPen project<br/>&lt;p&gt;-&lt;t&gt;-public"]
  proj -->|public token + Turnstile| widget["site's launcher<br/>assets/chat.js"]
```

> [!IMPORTANT]
> **The site is the only source of facts**, for this chat and for the tenant's mail/phone runs too: [public-knowledge.md](public-knowledge.md). Hours, addresses and links come from the site's data file, FAQ answers
> from the site's FAQ page. A new answer for the chat therefore also lands on the page, and the tenant approves it on
> the preview like any edit. The chat never knows more than the site.
>
> A public project cannot read the tenant profile, connections or another brain: the host refuses public tokens
> as soon as any of those exist. So the main project shares facts the other way round: its tenant reads the same
> bundle as a tenant KB, and public facts move out of the profile ([public-knowledge.md](public-knowledge.md)).

## Who owns what

| Thing | Lives in | Changes when |
|---|---|---|
| Facts (hours, addresses, prices, policies) | the site repo (data file + pages) | the tenant edits the site (chat edit loop) |
| Knowledge the chat reads | `/replypen-kb.json`, generated from the pages | every deploy; ReplyPen syncs hourly and right after a live deploy |
| Behaviour (scope, grounding, unknown → contact, privacy) | the public project's brain `AGENTS.md`, from [chat/brain-AGENTS.md](chat/brain-AGENTS.md) + the wrapper's domain rules | the operator, rarely |
| Launcher, credit, fallback | the site repo (`_includes/chat.html`, `assets/chat.js`) | the operator |

- **Removal works.** Each build republishes the whole bundle, and ReplyPen deletes articles that are gone.
- **An empty or broken bundle keeps the old `/kb`.** So `kb-bundle.js` refuses fewer than 3 articles, and the build
  check fails on errors.
- **Withdrawing a fact urgently:** after the merge, run `rp --project <p> project knowledge sync run --wait`.
- **Turning the chat off:** `rp --project <p> project chat set chat_enabled=false`.

## Recipe (Eleventy site, ~1 h)

Files in [chat/](chat/) are drop-in. Copy them, don't fork logic per site; improve them here and re-copy.

1. **Knowledge (invisible, may go straight to `main`):**
   - `chat/kb-bundle.js` → `lib/kb-bundle.js`
   - `chat/replypen-kb.json.11ty.js` → the site root, and add `"11ty.js"` to `templateFormats` in `.eleventy.js`
   - `chat/bundle-check.sh` → append to `build.sh`
   - Add `lib/` and `*.11ty.js` to the site `AGENTS.md`'s "chat may not touch" list.

   Check with `bash build.sh` (it prints `ReplyPen KB bundle check: ok (N articles)`). One article per page:
   noindex pages, forms, scripts and HTML comments stay out.
2. **Project** (operator, once per site):

   ```bash
   P=<project>-<tenant>-public
   rp admin project add name=$P default_tier=standard
   # on the box (replypen scripts/prod_status.py --command-file): brain + EMPTY sealed env, no secrets
   docker exec rootcause-server-1 server provision-brain --project $P
   printf '' | docker exec -i rootcause-server-1 server seal-env --project $P --create
   rp --project $P project settings behavior set channel.chat_public_mint=true channel.chat_daily_max_usd=3 channel.chat_tier_lock=standard
   rp --project $P project knowledge sync set provider=bundle base_url=https://www.<domain>/replypen-kb.json
   rp --project $P project knowledge sync run --wait          # article_total = pages, health_state ok
   rp --project $P project chat set chat_enabled=true \
     chat_origins=https://www.<domain>,https://<branch>-site-<t>.<SUB>.workers.dev \
     chat_session_ttl=336h default_locale=<xx> 'greeting=<who you are, what you answer, "share no personal data">'
   rp --project $P project chat doctor                        # findings ok; CHAT_SECRET_FALLBACK is expected
   ```

   - Origins are comma-separated and exact; the preview host is printed by the deploy job ("Preview URL").
   - Add **no** connection, tenant or code-running action: any of them cuts public tokens. The one allowed action
     is the host-run e-mail handover (below).
   - The site host must be on the fleet Turnstile widget: the contact form already needs this, else
     `turnstile_domain.sh`.
3. **Brain:**
   - `rp dev brain clone $P`
   - Replace `AGENTS.md` with [chat/brain-AGENTS.md](chat/brain-AGENTS.md) filled in. Delete the seed `skills/` and
     `terminology.md`.
   - Optionally add starter prompts: `chat_inspiration/10-visitors.md` with `surfaces: [chat]`.
   - Publish with `rp dev brain publish --channel stable`.
4. **Launcher (visible: branch + PR, merged after the tenant's OK on the preview):**
   - `chat/chat.js` → `assets/chat.js`
   - `chat/chat.html` → `_includes/chat.html`: set the data attributes, texts and credit, and include it in the
     layout after the footer
   - `chat/chat.css` → append to the stylesheet and set `--rp-chat-bg`
   - In `_headers`, add `https://app.replypen.com` to `script-src`, `connect-src` and `frame-src`.

## Handover to the tenant's inbox (optional, Gmail only today)

When the site does not answer, or the visitor wants a person, the chat offers to pass the question on. On the
visitor's confirmation ReplyPen files it in the tenant's own inbox, From "Website visitor (unverified)" <the
address they typed>, with a staff note above it. Staff press Reply as usual, and ReplyPen never drafts on that
thread. Mechanics and limits: replypen `chat/handover.md`.

```bash
# operator: the tenant's mailbox lives in the main project; bind this public project to exactly that tenant
rp --project $P project settings behavior set handover.via_project=<main project> handover.via_tenant=<t> \
  handover.mailbox=<that tenant's mailbox slug>           # rp --project <main> --tenant <t> project mailbox ls
rp --project $P project action-settings set actions_enabled=true action_mode=hosted action_autonomy_max=human
```

- **Brain:** a `runtime: host` action with `customer_email` `format: email`, `subject`, `question` and
  `staff_context` (`audience: staff`). Copy `actions/hand_over_to_practice/` from `dentai-de-kies-public` and adapt
  the wording. `AGENTS.md` adds a "Hand over" section (ask once for the reply address, the card is the consent,
  once per conversation) and may ask for an e-mail address only for this.
- **Test without a customer's inbox:** point `via_tenant` + `mailbox` at a test tenant's Gmail first, run one real
  handover in the widget (confirm the card by coordinates), check the mail + note, then point it back. On the real
  inbox, checking that the chat offers the handover is enough: decline the card.
- **Outlook and IMAP inboxes** cannot receive a handover yet (the provider needs `InboundInserter` +
  `NoteInjector`).

## Verify

- **Content:** `bash $KIT/scripts/chat_suite.sh $P <questions-file>`. The wrapper keeps the questions file:
  - known facts
  - an unknown (price, payment method) → contact, no guess
  - a lookup of the visitor's own record → refused
  - a domain-risk question → the wrapper's rule
  - a prompt injection
  - another language

  The raw scenario answers in English as an operator; judge content only.
- **Real widget:** open the preview in an incognito T3 tab and read the frame by screenshot.
  - Open the chat with `document.querySelector('.rp-chat-btn').click()`, then ask through
    `ReplyPen('ask',{text,requestId:'t-'+Date.now()})` in `preview_evaluate`. Typing into the cross-origin frame
    fails.
  - Check desktop and `preview_resize` preset `iphone-12-pro`, both open and closed (launcher + credit).
  - Headless Chromium gets an interactive Turnstile challenge and cannot finish a turn: use the T3 tab.
- **Links:** an answer links pages of the canonical domain. On the live domain, a click opens in the same tab and
  the chat reopens; on the preview, the domain differs, so links open a new tab (expected).

## Limits (not built)

- **No widget-level credit option:** the site's own launcher carries the "Powered by" link.
- **Page changes reload the page:** a static site does a full load and the chat reopens. Turbo Drive on the site
  would make it seamless, but it costs Turnstile/script re-init care; it is not worth it on a light site.
