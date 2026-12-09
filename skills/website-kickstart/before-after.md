# Before / after: the old-vs-new report of a website proposal

Every proposal on a tenant's existing site ships one before/after report. It shows, section by section, what the
tenant gets and why it is better, and it is the evidence behind the council and the Loom
([playbook § 2](playbook.md#2-teaser-preview-their-own-site-refreshed), steps 8 and 13).

> [!IMPORTANT]
> **A = the tenant's live site on its real domain** (`https://www.<domain>`). **B = our preview** on the
> workers.dev URL. Never our own earlier iteration as "before": an iteration-vs-iteration pair is an internal
> note, never a row in the tenant-facing report.

## Recipe

Built with the global `ui-before-after` skill: one `scenes.json`, `ui-shoot` on both base URLs, `ui-compare`.

```bash
ui-shoot scenes.json --base-url https://www.<domain> --out shots/A-1280 --annotate-before --crop-map
ui-shoot scenes.json --base-url https://www.<domain> --out shots/A-390 --viewport 390x844 --annotate-before --crop-map
ui-shoot scenes.json --base-url https://site-$T.$SUB.workers.dev --out shots/B-1280 --annotate --crop-map
ui-shoot scenes.json --base-url https://site-$T.$SUB.workers.dev --out shots/B-390 --viewport 390x844 --annotate --crop-map
ui-compare manifest.json --out <report dir> --strict     # exit 0 = no SIGNAL/PROVENANCE problems
```

One scene per row; each row pairs `[A-1280, A-390]` with `[B-1280, B-390]`. The two sites have different markup,
so every selector is a list: the preview's selector first, the old site's second (first visible match wins).

## High signal: which rows

| Row | Rule |
|---|---|
| A changed section | one row each (hero, booking, urgent help, team, a treatment page's body, contact, a form …), a **region** or **element** shot of just that section, never the page |
| Header + menu | **once**, in its own row (submenu or phone menu opened) |
| Footer | **once**, in its own row |
| Overview | at most one full-page row, `"overview": true`, no numbers |
| Unchanged section | no row; one line in the intro ("same as before: …") |

8-12 rows is typical. Every numbered caption line has a drawn callout: a `mark` step in the scene plus
`--annotate` on B, `"side": "before"` and `--annotate-before` for something removed. A row with one callout
gets no numbers; a row without callouts gets one plain sentence.

<details><summary>Scene patterns that work</summary>

- Region: `{"shot": "", "targets": ["section.hero", ".old-hero"], "region": ["section.hero", ".old-hero"]}`;
  keep each shot under 2 viewports (`max_screens` ≤ 1.9) or `ui-compare --strict` flags it.
- Width-specific framing: an `eval` step tags elements (`e.dataset.t='1'`) differently below 600 px, then
  `"targets": ["[data-t]"], "region": ["[data-t]"]`. A phone crop then shows the moved block and its neighbour,
  not three screens of unchanged text.
- A phone-only element (a menu button) gets its tag only on the phone run; the desktop run skips the mark.
- Open state: `eval` opens the submenu / phone menu / a `<details>` before the shot, on both sides. With a full-screen
  phone menu open, hide `main` and the footer in the same `eval`, so the crop ends where the screen does.

</details>

## Captions

In the tenant's language, plain words, one line per callout: what changed and why it is better for a visitor
("Urgent help now sits at the top with a call button; before it was at the bottom of the page"). No jargon, no
names of our tools or vendors' internals; the tenant's own product names as they know them.
Manifest top level: `"lang": "nl"` (the page's own words in Dutch), `"labels": {"before": "Nu (<old domain>)"}`,
`"brand"` = the proposal's brand hex, and `"back": {"href": "https://site-$T.$SUB.workers.dev/voorstellen", "label":
"Terug naar het voorstel"}` (the proposal page; no password in the link, the reader's gate cookie is set).
`ui-compare` lines every section up with its twin on its own (a section the other site lacks gets a "missing" cell;
"whole" shows the pair unsplit); with the AI hub key it never cuts inside a section.
The proposal page deep-links its "Wat er verandert" items into rows (`<report url>#r<n>`, n = the `## n · …`
section of the report's `README.md`): keep row numbers stable, or regenerate the proposal page after renumbering.

## Who sees it, where it lives

- **Owner of the account** first, with the Loom (old vs new side by side is its first scene).
- **The tenant** gets a **link**, not a file (opening a downloaded HTML file is a hurdle for a non-technical owner),
  once the owner agrees, next to the findability report. It shows only the tenant's own public site:
  ```bash
  uv run $KIT/scripts/publish_report.py <report dir> --org <hosting.json key> --slug $T   # prints the address
  ```
  An unlisted, noindex Worker on the company's sites account (`report-$T-<random>.$SUB.workers.dev`), images as
  separate lazy-loaded WebP (a phone shows the first rows at once). A republish keeps the address
  (`published.json` in the report dir); `--teardown` takes it down. `before-after.html` stays the offline copy.
  The findability page goes the same way (`publish_report.py <page>.html --slug $T-vindbaarheid`): the mail
  carries links, no HTML attachments.
- Working files (scenes, shots) stay with the proposal (owner's machine or the company's shared drive), not in the
  site repo and not in public material. `compact.html` renders inline in chat for a quick review.

## Known traps

| Trap | Fix |
|---|---|
| Cookie wall, chat bubble or pop-up on the old site | dismiss or remove it with an `eval` in the scene, on both sides |
| Lazy images blank in the crop | `ui-shoot` loads every lazy image before each shot and mark; content that only appears on scroll (a fade-in, an infinite list) still needs an `eval` |
| Old site slower | `goto` waits for network idle; add a `wait` after heavy embeds (maps, video) |
| Preview behind the site's password gate | shoot a copy of the scenes with a first scene `{"name": "gate", "steps": [{"goto": "/?toegang=<password>"}]}` (one browser context: the cookie carries over; password in the site repo's `site-access.json`); never commit that copy |
| Sticky header over a crop | region and element shots hide fixed/sticky chrome; check the result anyway |
| Old float layout: a container has 0 height, the shot fails | `display:flow-root` on that container in an `eval` (no visual change) |
| Old dropdown parked off-screen (`top:-999999px`) | position it under its menu item in the `eval` before marking |
| Badge covers neighbouring text | move each badge to a free spot beside its ring in an `eval` after the marks; never mark a whole column when one button changed |
| Fixed-height old footer: content overflows the crop | add the footer's columns as extra `targets` |
| Old site rate-limits (429 after one page a minute) | `ui-shoot --pause 70` between scenes; a blocked scene reruns alone with `--only` (shots merge). Iterate scenes and marks on the preview first and shoot the old site last, once: every scene edit invalidates its old shots |
| Old site's JS menu does not open from a scripted click | probe once, then set the open state directly in an `eval` (its `open` class or `display:block`) |
| A section fades in on scroll and shoots blank | force it visible in an `eval` (`opacity:1; transform:none` on the animated blocks) on both sides; check slowly before calling an old-site block missing |

Look at every compact image yourself: each callout on the right element, each crop showing its section whole.
