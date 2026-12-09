#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10"]
# ///
"""One tenant's design-proposal page: the directions, before vs after, and the findability gain (playbook § 2b).

    uv run $KIT/scripts/proposal_page.py <proposal.json> --out <site checkout>/voorstellen
    … --base ""        # relative image paths, to open the page from disk (default: absolute /voorstellen/img/…,
                       # which works with and without a trailing slash on the page URL)

Writes `<out>/index.html` + `<out>/proposal.js` + `<out>/img/*.webp` (static, no build step; the site's password gate covers it).
Before/after and findability describe the first direction (A, the one measured); `equal` says so on the page.
One page per tenant, never several tenants on one page: the page is meant to be shared with that tenant.
Never shows judge or council scores (they steer the choice); the findability numbers are measurements, not opinions.

proposal.json (paths relative to the file):
{
  "tenant": "Tandartspraktijk Molaar", "by": "DentAI", "lang": "nl",
  "layout": "primary",            # primary = A big, B/C below as other ideas (DentAI); equal = equal columns (KampAdmin)
  "brand": "#00505a",             # accent; darkened automatically until it reads on white
  "logo": "logo.png",             # optional
  "intro": "…",                   # optional lead under the title
  "fixes": ["…"],                 # optional, primary layout: 2-3 gains of A as outcomes for the practice ("Bellen en
                                  # online plannen staan meteen bovenaan"), not comparisons; absent → A's plus, headed
                                  # "Waarom deze versie"
  "directions": [{"letter": "A", "name": "Vertrouwd", "url": "https://…", "pitch": "…", "origin": "…",
                  "plus": ["…"], "minus": ["…"], "desktop": "a-desktop.jpg", "phone": "a-phone.jpg",
                  "full": "a-desktop-full.jpg",          # whole page, computer (2560 px wide = sharp at 2x)
                  "phone_full": "a-phone-full.jpg"}],    # optional: whole page, phone; the zoom gets Computer | Gsm
  "before_after": {"url": "https://…", "before_desktop": "…png", "after_desktop": "…png", "old_label": "molaar.be",
                   "note": "…",                                  # optional: under the home pair (what stayed the same)
                   "changes": [{"title": "…", "note": "…", "row": 2}],   # optional: first 4 shown; row = the report's
                                                                   # row number → deep link url#r<row>
                   "where": "Startpagina"},                      # optional; the whole block is optional
  "findability": {"scores": "scores.json", "url": "https://…"},   # optional: findability-score's scores.json [old, new]
  "credit": {"html": "<div class=\"made-by\">…</div>", "css": "/assets/made-by.css"},   # optional: the company's
                                  # required credit line (trusted markup, inserted before </body>; template comments
                                  # such as a site include's {%- comment -%} are dropped: this page is not rendered)
  "text": {"title": "…"}          # optional overrides of the strings below
}
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
from pathlib import Path

TEXT = {
    "nl": {
        "dec": ",",
        "measured": "Gemeten op versie {letter}: {name}.",
        "private": "Privé voorstel voor {tenant}: alleen voor u, niet publiek en niet vindbaar in zoekmachines.",
        "title_primary": "Uw nieuwe website",
        "title_equal": "Uw nieuwe website: kies een stijl",
        "proposal": "Ons voorstel",
        "better": "Wat er beter wordt",
        "why": "Waarom deze versie",
        "open": "Open de nieuwe website",
        "ba_cta": "Bekijk voor en na",
        "view_desktop": "Computer",
        "view_phone": "Gsm",
        "zoom_phone": "Vergroot de gsm-versie",
        "open_short": "Open deze versie",
        "close": "Sluiten",
        "origin": "Waar komt dit vandaan",
        "plus": "Sterk",
        "minus": "Let op",
        "ba_title": "Voor en na",
        "ba_lead": "Uw huidige website naast de nieuwe versie.",
        "ba_lead_old": "Uw huidige website ({old}) naast de nieuwe versie.",
        "ba_desktop": "Op een computer",
        "ba_changes": "Wat er verandert",
        "ba_and_more": "En nog {n} andere punten, in het verslag.",
        "ba_img_now": "{where}, huidige website, {device}",
        "ba_img_new": "{where}, nieuwe versie, {device}",
        "dev_desktop": "computer",
        "dev_phone": "gsm",
        "proof": "Vindbaarheidstest, score op 100",
        "proof_more": "Bekijk alle metingen",
        "zoom": "Vergroot voorbeeld",
        "details": "Sterk en let op",
        "new_tab": "(opent in een nieuw venster)",
        "ba_home": "Startpagina",
        "ba_now": "Nu",
        "ba_new": "Nieuw",
        "ba_more": "Alle pagina's naast elkaar, met wat er veranderde en waarom",
        "fx_title": "Beter gevonden, sneller geladen",
        "fx_lead": "Dezelfde test op uw huidige website en op de nieuwe versie. Het zijn testscores, geen plaats in Google: ze tonen hoe goed zoekmachines en AI-assistenten uw site kunnen lezen.",
        "fx_find": "Gevonden worden",
        "fx_load": "Laden op de gsm",
        "fx_was": "nu",
        "fx_is": "nieuw",
        "fx_google": "Vindbaar in Google",
        "fx_google_note": "Score op 100 in onze vindbaarheidstest",
        "fx_ai": "Vindbaar in AI-assistenten",
        "fx_ai_note": "Score op 100: hoe goed ChatGPT, Google AI en Perplexity uw praktijk kunnen vinden en beschrijven",
        "fx_speed": "Snelheid",
        "fx_speed_note": "Google Lighthouse, score op 100",
        "fx_lcp": "Hoofdbeeld zichtbaar na",
        "fx_lcp_note": "Seconden, minder is beter",
        "fx_mb": "Gewicht startpagina",
        "fx_mb_note": "Megabyte, minder is beter",
        "fx_up": "+{n}",
        "fx_faster": "{n} s sneller",
        "fx_lighter": "{n}% lichter",
        "fx_more": "Het volledige rapport, punt per punt",
        "other_title": "Liever een andere stijl?",
        "other_lead": "Dezelfde teksten, foto's en kleuren, anders opgebouwd. Elke versie is klikbaar.",
        "direction": "Versie",
        "desktop_alt": "Startpagina, versie {letter}, op een computer",
        "phone_alt": "Dezelfde startpagina op een gsm",
        "footer": "Voorstel van {by}. Alle teksten, foto's en gegevens komen van uw huidige website.",
    },
    "en": {
        "dec": ".",
        "measured": "Measured on version {letter}: {name}.",
        "private": "Private proposal for {tenant}: for you only, not public and not findable in search engines.",
        "title_primary": "Your new website",
        "title_equal": "Your new website: pick a style",
        "proposal": "Our proposal",
        "better": "What gets better",
        "why": "Why this version",
        "open": "Open the new website",
        "ba_cta": "See before and after",
        "view_desktop": "Computer",
        "view_phone": "Phone",
        "zoom_phone": "Enlarge the phone version",
        "open_short": "Open this version",
        "close": "Close",
        "origin": "Where this comes from",
        "plus": "Strong",
        "minus": "Mind",
        "ba_title": "Before and after",
        "ba_lead": "Your current website next to the new version.",
        "ba_lead_old": "Your current website ({old}) next to the new version.",
        "ba_desktop": "On a computer",
        "ba_changes": "What changes",
        "ba_and_more": "And {n} more points, in the report.",
        "ba_img_now": "{where}, current website, {device}",
        "ba_img_new": "{where}, new version, {device}",
        "dev_desktop": "computer",
        "dev_phone": "phone",
        "proof": "Findability test, score out of 100",
        "proof_more": "See every measurement",
        "zoom": "Enlarge preview",
        "details": "Strong points and caveats",
        "new_tab": "(opens in a new window)",
        "ba_home": "Home page",
        "ba_now": "Now",
        "ba_new": "New",
        "ba_more": "Every page side by side, with what changed and why",
        "fx_title": "Found more easily, loads faster",
        "fx_lead": "The same test on your current website and on the new version. These are test scores, not a Google ranking: they show how well search engines and AI assistants can read your site.",
        "fx_find": "Being found",
        "fx_load": "Loading on a phone",
        "fx_was": "now",
        "fx_is": "new",
        "fx_google": "Findable in Google",
        "fx_google_note": "Score out of 100 in our findability test",
        "fx_ai": "Findable in AI assistants",
        "fx_ai_note": "Score out of 100: how well ChatGPT, Google AI and Perplexity can find and describe your practice",
        "fx_speed": "Speed",
        "fx_speed_note": "Google Lighthouse, score out of 100",
        "fx_lcp": "Main image visible after",
        "fx_lcp_note": "Seconds, lower is better",
        "fx_mb": "Home page weight",
        "fx_mb_note": "Megabytes, lower is better",
        "fx_up": "+{n}",
        "fx_faster": "{n} s faster",
        "fx_lighter": "{n}% lighter",
        "fx_more": "The full report, point by point",
        "other_title": "Prefer another style?",
        "other_lead": "The same texts, photos and colours, built differently. Every version is clickable.",
        "direction": "Version",
        "desktop_alt": "Home page, version {letter}, on a computer",
        "phone_alt": "The same home page on a phone",
        "footer": "Proposal by {by}. All texts, photos and facts come from your current website.",
    },
}
DESKTOP = (1280, 800)
PHONE = (390, 844)


def e(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


# ---- colour: an accent that reads on white (WCAG 4.5:1) ----
def _lum(hexc: str) -> float:
    r, g, b = (int(hexc[i:i + 2], 16) / 255 for i in (1, 3, 5))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4  # noqa: E731
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def readable(hexc: str) -> str:
    hexc = hexc if len(hexc) == 7 else "#1f5f8b"
    r, g, b = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
    while 1.05 / (_lum(f"#{r:02x}{g:02x}{b:02x}") + 0.05) < 4.5:
        r, g, b = (int(c * 0.9) for c in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


# ---- images ----
class Images:
    def __init__(self, base: Path, out: Path, prefix: str = ""):
        self.base, self.dir, self.prefix = base, out / "img", prefix
        self.dir.mkdir(parents=True, exist_ok=True)

    def put(self, rel: str | None, name: str, crop: tuple[int, int] | None = None, width: int = 1280) -> str | None:
        """Copy one image as WebP; crop = aspect (w, h) taken from the top (an above-the-fold view)."""
        if not rel:
            return None
        src = (self.base / rel).resolve()
        if not src.is_file():
            sys.exit(f"missing image {src}")
        if src.suffix.lower() == ".svg":  # a vector logo stays a vector
            shutil.copyfile(src, self.dir / f"{name}.svg")
            return f"{self.prefix}img/{name}.svg"
        from PIL import Image
        with Image.open(src) as im:
            im = im.convert("RGB")
            if crop:
                h = round(im.width * crop[1] / crop[0])
                im = im.crop((0, 0, im.width, min(h, im.height)))
            if im.width > width:
                im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
            im.save(self.dir / f"{name}.webp", "WEBP", quality=80, method=6)
            self.size = im.size
        return f"{self.prefix}img/{name}.webp"


def ext(url: str, label: str, t: dict, cls: str = "more") -> str:
    """An outbound link: opens in a new tab, says so to screen readers."""
    if not str(url).startswith(("https://", "http://")):
        sys.exit(f"link must be http(s): {url!r}")
    return (f'<a class="{cls}" href="{e(url)}" target="_blank" rel="noopener">{e(label)}'
            f'<span class="vh"> {e(t["new_tab"])}</span>{ARROW if cls == "more" else ""}</a>')


def shots(d: dict, imgs: Images, t: dict, title: str, eager: bool = False) -> tuple[str, str]:
    """The desktop shot with the phone overlapping, plus the full-page dialog (title = its bar label)."""
    L = d["letter"].lower()
    desk = imgs.put(d.get("desktop"), f"{L}-desktop", DESKTOP)
    phone = imgs.put(d.get("phone"), f"{L}-phone", PHONE, width=780)
    full = imgs.put(d.get("full"), f"{L}-full", width=2560)  # sharp on a 2x screen
    full_size = imgs.size if full else (0, 0)
    pfull = imgs.put(d.get("phone_full"), f"{L}-phone-full", width=780) if full else None
    pfull_size = imgs.size if pfull else (0, 0)
    did = f"full-{L}"
    lazy = "" if eager else ' loading="lazy"'
    desk_alt = e(t['desktop_alt'].format(letter=d['letter']))
    phone_img = f'<img class="m" src="{phone}" alt=""{lazy} width="390" height="844">' if phone else ""
    if not full:
        return f'<div class="shots"><img class="d" src="{desk}" alt="{desk_alt}"{lazy} width="1280" height="800">{phone_img}</div>', ""
    # two buttons side by side in one frame (never one inside the other): the computer, and the phone over its corner
    zoom = f'<span class="zoom" aria-hidden="true">{ZOOM}{e(t["zoom"])}</span>'
    phone_btn = (f'<button type="button" class="m-btn" data-full="{did}" data-view="{"phone" if pfull else "desktop"}" '
                 f'aria-label="{e(t["zoom_phone"] if pfull else t["zoom"])}: {e(title)}">{phone_img}</button>' if phone else "")
    pic = f"""<div class="shots"><button type="button" class="d-btn" data-full="{did}" data-view="desktop" aria-label="{e(t["zoom"])}: {e(title)}">
  <img class="d" src="{desk}" alt="{desk_alt}"{lazy} width="1280" height="800">{zoom}</button>
  {phone_btn}
</div>"""
    w, h = (round(v / 2) for v in full_size) if full_size[0] > 1600 else full_size
    panes = (f'<div class="scroll" data-pane="desktop" tabindex="0" aria-label="{desk_alt}">'
             f'<img src="{full}" alt="{desk_alt}" loading="lazy" width="{w}" height="{h}"></div>')
    toggle = ""
    if pfull:
        pw, ph = (round(v / 2) for v in pfull_size)
        phone_alt = e(t['ba_img_new'].format(where=t['ba_home'], device=t['dev_phone']))
        panes += (f'<div class="scroll phone" data-pane="phone" tabindex="0" aria-label="{phone_alt}" hidden>'
                  f'<img src="{pfull}" alt="{phone_alt}" loading="lazy" width="{pw}" height="{ph}"></div>')
        toggle = (f'<span class="views" role="group"><button type="button" data-view="desktop" aria-pressed="true">'
                  f'{e(t["view_desktop"])}</button><button type="button" data-view="phone" aria-pressed="false">'
                  f'{e(t["view_phone"])}</button></span>')
    dialog = f"""<dialog id="{did}" aria-label="{e(title)}">
  <div class="bar"><span>{e(title)}</span>{toggle}<span class="bar-r">{ext(d['url'], t['open_short'], t, 'btn sm-btn')}<button type="button" class="close">{e(t['close'])}</button></span></div>
  {panes}
</dialog>"""
    return pic, dialog


def lists(d: dict, t: dict) -> str:
    plus = "".join(f"<li>{e(x)}</li>" for x in d.get("plus", []))
    mins = "".join(f"<li>{e(x)}</li>" for x in d.get("minus", []))
    out = f'<p class="lh">{e(t["plus"])}</p><ul class="plus">{plus}</ul>' if plus else ""
    return out + (f'<p class="lh">{e(t["minus"])}</p><ul class="min">{mins}</ul>' if mins else "")


def card(d: dict, imgs: Images, t: dict, secondary: bool = False) -> tuple[str, str]:
    """One direction. secondary (primary layout, B/C): lighter button, the argument folded away."""
    title = f"{t['direction']} {d['letter']}: {d['name']}"
    pic, dialog = shots(d, imgs, t, title)
    origin = f'<p class="origin"><b>{e(t["origin"])}:</b> {e(d["origin"])}</p>' if d.get("origin") else ""
    why = origin + lists(d, t)
    if secondary and why:
        why = f'<details><summary>{e(t["details"])}</summary><div class="det">{why}</div></details>'
    btn = "btn-alt" if secondary else "btn"
    return f"""<article class="r">
  {pic}
  <div class="in">
    <p class="letter">{e(t['direction'])} {e(d['letter'])}</p>
    <h3>{e(d['name'])}</h3>
    <p class="pitch">{e(d.get('pitch'))}</p>
    {why}
    <p class="knoppen">{ext(d['url'], t['open_short'], t, btn)}</p>
  </div>
</article>""", dialog


def proof(fx: dict | None, base: Path, t: dict) -> str:
    """Two measured gains under the hero (Google, AI-assistenten), pointing to the full measurements below."""
    if not fx:
        return ""
    old, new = (x.get("totals", {}) for x in json.loads((base / fx["scores"]).read_text())[:2])
    rows = "".join(
        f'<li><span class="pl">{e(label)}</span> {fromto(old.get(k), new.get(k), t)}</li>'
        for k, label in (("google", t["fx_google"]), ("ai", t["fx_ai"]))
        if old.get(k) is not None and new.get(k) is not None)
    if not rows:
        return ""
    return f"""<div class="proof"><p class="sm">{e(t['proof'])}</p><ul>{rows}</ul>
<a href="#fx-t">{e(t['proof_more'])}</a></div>"""


def hero(d: dict, imgs: Images, t: dict, fixes: list[str], fx: dict | None, base: Path,
         ba_url: str | None = None) -> tuple[str, str]:
    pic, dialog = shots(d, imgs, t, f"{t['proposal']}: {d['name']}", eager=True)
    head = t["better"] if fixes else t["why"]
    items = "".join(f"<li>{e(x)}</li>" for x in (fixes or d.get("plus", [])))
    # DOM order = phone order (pitch + action, preview, reasons); desktop puts the preview left of both
    return f"""<section class="hero" aria-labelledby="hero-t">
  <div class="hero-head">
    <p class="letter">{e(t['proposal'])}</p>
    <h2 id="hero-t">{e(d['name'])}</h2>
    <p class="pitch">{e(d.get('pitch'))}</p>
    <p class="knoppen">{ext(d['url'], t['open'], t, 'btn big')}{ext(ba_url, t['ba_cta'], t, 'btn-alt big') if ba_url else ''}</p>
  </div>
  <div class="hero-pic">{pic}</div>
  <div class="hero-rest">
    {f'<h3 class="sm">{e(head)}</h3><ul class="check">{items}</ul>' if items else ''}
    {proof(fx, base, t)}
  </div>
</section>""", dialog


def before_after(ba: dict, imgs: Images, t: dict, measured: str = "") -> str:
    if not ba:
        return ""
    bd = imgs.put(ba.get("before_desktop"), "voor-desktop", DESKTOP)
    ad = imgs.put(ba.get("after_desktop"), "na-desktop", DESKTOP)
    where = ba.get("where") or t["ba_home"]

    def pair(b, a, cls, w, h, device):
        if not (b and a):
            return ""
        alt = lambda k: t[k].format(where=where, device=device)  # noqa: E731
        return f"""<div class="pair {cls}">
  <figure><figcaption>{e(t['ba_now'])}</figcaption><img src="{b}" alt="{e(alt('ba_img_now'))}" loading="lazy" width="{w}" height="{h}"></figure>
  <figure><figcaption class="new">{e(t['ba_new'])}</figcaption><img src="{a}" alt="{e(alt('ba_img_new'))}" loading="lazy" width="{w}" height="{h}"></figure>
</div>"""
    desk = pair(bd, ad, "desk", 1280, 800, t["dev_desktop"])
    changes = ba.get("changes") or []
    shown, rest = changes[:4], len(changes[4:])
    def head(c):  # a change with its report row number deep-links into the report (#r<n>)
        if c.get("row") and ba.get("url"):
            return ext(f'{ba["url"].split("#")[0]}#r{int(c["row"])}', c["title"], t, "rowlink")
        return f'<b>{e(c["title"])}</b>'
    items = "".join(f'<li>{head(c)} {e(c.get("note"))}</li>' for c in shown)
    more = ext(ba["url"], t["ba_more"], t, "btn") if ba.get("url") else ""
    side = ""
    if items or more:
        side = f"""<div class="ba-side">
  {f'<h3 class="sm">{e(t["ba_changes"])}</h3><ul class="changes">{items}</ul>' if items else ''}
  {f'<p class="tn">{e(t["ba_and_more"].format(n=rest))}</p>' if rest and more else ''}
  {f'<p class="knoppen">{more}</p>' if more else ''}
</div>"""
    lead = t["ba_lead_old"].format(old=ba["old_label"]) if ba.get("old_label") else t["ba_lead"]
    note = f'<p class="ba-note">{e(ba["note"])}</p>' if ba.get("note") else ""
    desk_block = f'<h3 class="sm">{e(where)} · {e(t["ba_desktop"])}</h3>{desk}{note}' if desk else note
    return f"""<section class="blok" aria-labelledby="ba-t">
  <h2 id="ba-t">{e(t['ba_title'])}</h2>
  <p class="lead">{e(lead)}{(' ' + e(measured)) if measured else ''}</p>
  {desk_block}
  {side}
</section>"""


DEC = {"sep": ","}  # set per page in build() from the language


def num(x, dec=0) -> str:
    return f"{x:.{dec}f}".replace(".", DEC["sep"])


def fromto(a: str, b: str, t: dict, unit: str = "", labels: bool = False) -> str:
    """old → new; labels = a visible 'nu' / 'nieuw' over each number (else screen-reader only)."""
    u = f'<span class="u">{e(unit)}</span>' if unit else ""
    lab = lambda k: f'<small>{e(t[k])}</small>' if labels else f'<span class="vh">{e(t[k])} </span>'  # noqa: E731
    return (f'<span class="ft"><span class="v">{lab("fx_was")}<span class="old">{e(a)}</span></span>'
            f'<span class="arr" aria-hidden="true">→</span>'
            f'<span class="v">{lab("fx_is")}<span><strong>{e(b)}</strong>{u}</span></span></span>')


def findability(fx: dict, base: Path, t: dict, measured: str = "") -> str:
    if not fx:
        return ""
    old, new = json.loads((base / fx["scores"]).read_text())[:2]
    ot, nt = old.get("totals", {}), new.get("totals", {})
    os_, ns = old.get("speed") or {}, new.get("speed") or {}
    if os_.get("source") != ns.get("source"):  # e.g. Lighthouse vs a weight fallback: not comparable
        os_, ns = {}, {}

    def tile(label, a, b, note="", unit="", delta=""):
        if a is None or b is None:
            return ""
        chip = f'<p class="chip">{e(delta)}</p>' if delta else ""
        return f"""<div class="tile"><p class="tl">{e(label).replace("-", "\u2011")}</p>
  <p class="tv">{fromto(a, b, t, unit, labels=True)}</p>{chip}
  {f'<p class="tn">{e(note)}</p>' if note else ''}</div>"""

    def up(a, b):
        return t["fx_up"].format(n=b - a) if a is not None and b is not None and b > a else ""
    pct = lambda v: None if v is None else round(v * 100)  # noqa: E731
    lo, ln, mo, mn = os_.get("lcp_s"), ns.get("lcp_s"), os_.get("mb"), ns.get("mb")
    # weight: two decimals, so the % shown matches the numbers shown
    f = lambda x, d: None if x is None else num(x, d)  # noqa: E731
    lcp = tile(t["fx_lcp"], f(lo, 1), f(ln, 1), t["fx_lcp_note"], "s",
               t["fx_faster"].format(n=num(round(lo, 1) - round(ln, 1), 1))
               if lo is not None and ln is not None and round(lo, 1) > round(ln, 1) else "")
    mb = tile(t["fx_mb"], f(mo, 2), f(mn, 2), t["fx_mb_note"], "MB",
              t["fx_lighter"].format(n=round((1 - mn / mo) * 100)) if mo and mn is not None and mn < mo else "")
    find = "".join([
        tile(t["fx_google"], ot.get("google"), nt.get("google"), t["fx_google_note"], delta=up(ot.get("google"), nt.get("google"))),
        tile(t["fx_ai"], ot.get("ai"), nt.get("ai"), t["fx_ai_note"], delta=up(ot.get("ai"), nt.get("ai"))),
    ])
    so, sn = pct(os_.get("score")), pct(ns.get("score"))
    load = tile(t["fx_speed"], so, sn, t["fx_speed_note"], delta=up(so, sn)) + lcp + mb
    groups = "".join(f'<div class="grp g{n}"><h3 class="sm">{e(h)}</h3><div class="tiles">{x}</div></div>'
                     for h, x, n in ((t["fx_find"], find, 2), (t["fx_load"], load, 3)) if x)
    more = f"<p>{ext(fx['url'], t['fx_more'], t)}</p>" if fx.get("url") else ""
    return f"""<section class="blok" aria-labelledby="fx-t">
  <h2 id="fx-t">{e(t['fx_title'])}</h2>
  <p class="lead">{e(t['fx_lead'])}{(' ' + e(measured)) if measured else ''}</p>
  <div class="fx">{groups}</div>
  {more}
</section>"""


CSS = """
:root{--bg:#fff;--ink:#1c2430;--soft:#566070;--line:#e3e7ed;--edge:#7d8796;--tint:#f5f7fa;--brand:%(brand)s;--plus:#2f7a35;--min:#a3261b}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%%;scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
img{max-width:100%%;height:auto;display:block}
a{color:var(--brand)}
.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.wrap{width:min(1200px,100%% - 32px);margin:0 auto}
.private{background:var(--tint);border-bottom:1px solid var(--line);font-size:14px;color:var(--soft);padding:9px 0}
.private .wrap{display:flex;gap:8px;align-items:center}
.private svg{flex:none}
header.top{padding:36px 0 8px;display:flex;gap:24px;align-items:center;flex-wrap:wrap}
header.top img{max-height:64px;width:auto}
h1{font-size:clamp(30px,4.2vw,46px);line-height:1.1;margin:0;letter-spacing:-.02em}
.intro{font-size:19px;color:var(--soft);max-width:68ch;margin:10px 0 0}
h2{font-size:clamp(24px,3vw,32px);line-height:1.15;letter-spacing:-.01em;margin:0 0 6px}
h3{margin:0}
.lead{color:var(--soft);margin:0 0 24px;max-width:68ch}
.letter{font-weight:700;font-size:13px;letter-spacing:.08em;text-transform:uppercase;color:var(--soft);margin:0 0 4px}
.pitch{font-size:18px;font-weight:500;margin:6px 0 12px}
.origin{font-size:15px;color:var(--soft);margin:0 0 12px}
.origin b{color:var(--ink);font-weight:600}
ul{padding-left:20px;margin:0 0 12px}
.lh{font-size:13px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--soft);margin:10px 0 2px}
.plus li::marker{content:"+  ";color:var(--plus);font-weight:800}
.min li::marker{content:"-  ";color:var(--min);font-weight:800}
.check{padding-left:0;list-style:none}
.check li{position:relative;padding-left:28px;margin:6px 0}
.check li::before{content:"";position:absolute;left:4px;top:.45em;width:12px;height:7px;border-left:2.5px solid var(--brand);border-bottom:2.5px solid var(--brand);transform:rotate(-45deg)}
.sm{font-size:14px;font-weight:700;text-transform:uppercase;letter-spacing:.06em;color:var(--soft);margin:18px 0 8px}
.knoppen{display:flex;gap:10px;flex-wrap:wrap;margin:16px 0 0}
.btn,.btn-alt{font:inherit;font-weight:700;font-size:16px;text-decoration:none;padding:11px 18px;border-radius:999px;cursor:pointer;display:inline-flex;align-items:center;min-height:44px}
.btn{background:var(--brand);color:#fff;border:1px solid var(--brand)}
.btn:hover{filter:brightness(.92)}
.btn.big,.btn-alt.big{font-size:17px;padding:13px 22px}
.btn-alt{background:#fff;color:var(--brand);border:2px solid var(--brand)}
.btn-alt:hover{background:var(--tint)}
:is(a,button,summary,[tabindex]):focus-visible{outline:3px solid var(--brand);outline-offset:2px}
.rowlink{font-weight:700;color:var(--ink)}
.more{display:inline-flex;align-items:center;gap:8px;min-height:44px;font-weight:700;text-decoration:none;border-bottom:2px solid currentColor;padding:4px 0}
.more:hover{gap:12px}
.more svg{flex:none}
.shots{position:relative;display:block;width:100%%;background:var(--tint);padding:14px 14px 0;margin:0;border:0;font:inherit;border-radius:14px 14px 0 0}
.d-btn,.m-btn{display:block;width:100%%;padding:0;margin:0;border:0;background:none;font:inherit;cursor:zoom-in}
.m-btn{position:absolute;right:14px;bottom:-18px;width:24%%}
.shots .m-btn .m{position:static;width:100%%}
.d-btn:focus-visible,.m-btn:focus-visible{outline-offset:2px}
.shots .d{width:100%%;aspect-ratio:1280/800;object-fit:cover;object-position:top;border-radius:8px 8px 0 0;box-shadow:0 2px 12px rgba(0,0,0,.12);-webkit-mask-image:linear-gradient(#000 78%%,transparent);mask-image:linear-gradient(#000 78%%,transparent)}
.shots .m{position:absolute;right:14px;bottom:-18px;width:24%%;aspect-ratio:390/844;object-fit:cover;object-position:top;border-radius:12px;border:3px solid #1c2430;box-shadow:0 6px 18px rgba(0,0,0,.22);background:#fff}
.zoom{position:absolute;left:24px;bottom:14px;display:inline-flex;gap:6px;align-items:center;background:rgba(28,36,48,.82);color:#fff;font-size:13px;font-weight:600;padding:6px 10px;border-radius:999px}
button.shots:hover .zoom{background:var(--ink)}
.hero{display:grid;grid-template-columns:1.35fr 1fr;grid-template-areas:"pic head" "pic rest";grid-template-rows:auto 1fr;column-gap:36px;margin:28px 0 8px}
.hero-head{grid-area:head;align-self:end}
.hero-pic{grid-area:pic;align-self:center}
.hero-rest{grid-area:rest}
.hero-rest .sm{margin-top:22px}
.hero .shots{border-radius:16px;padding:18px 18px 0}
.hero-head h2{font-size:clamp(28px,3.4vw,38px)}
.slot{margin-top:56px;padding:36px 32px;border-radius:16px;background:var(--tint);text-align:center}
.slot .pitch{max-width:60ch;margin:6px auto 0}
.slot .knoppen{justify-content:center}
.proof{margin:22px 0 0;padding:14px 16px;border:1px solid var(--line);border-radius:12px;background:var(--tint)}
.proof .sm{margin:0 0 6px;font-size:12px}
.proof ul{list-style:none;padding:0;margin:0 0 6px}
.proof li{display:flex;justify-content:space-between;align-items:baseline;gap:12px;padding:3px 0}
.proof .pl{font-weight:600}
.proof strong{font-size:22px}
.proof .old{font-size:16px}
.proof a{font-size:15px;font-weight:700}
.ft{display:inline-flex;align-items:baseline;gap:8px;white-space:nowrap;font-variant-numeric:tabular-nums}
.ft .old{color:var(--soft)}
.ft .arr{color:var(--soft)}
.ft strong{color:var(--brand);line-height:1.1}
.ft .u{color:var(--brand);font-weight:700;margin-left:4px}
.blok{padding:44px 0 8px;border-top:1px solid var(--line);margin-top:44px}
.pair{display:grid;gap:18px;margin:0 0 12px;align-items:end}
.pair.desk{grid-template-columns:1fr 1fr}
.pair figure{margin:0}
.pair figcaption{font-weight:700;font-size:13px;letter-spacing:.06em;text-transform:uppercase;color:var(--soft);margin:0 0 6px}
.pair figcaption.new{color:var(--brand)}
.pair img{border:1px solid var(--line);border-radius:8px;width:100%%;object-fit:cover;object-position:top}
.pair.desk img{aspect-ratio:1280/800}
.ba-note{color:var(--soft);font-size:15px;margin:0 0 8px;max-width:72ch}
.ba-side{max-width:none;margin-top:18px}
.changes{list-style:none;padding:0;margin:0 0 10px;columns:2 360px;column-gap:40px}
.changes li{break-inside:avoid}
.changes li{padding:10px 0;border-bottom:1px solid var(--line);font-size:16px}
.changes b{display:block}
.fx{display:grid;grid-template-columns:2fr 3fr;gap:24px;margin:0 0 12px}
.fx>*{min-width:0}
.grp{display:flex;flex-direction:column}
.grp .tiles{flex:1}
.fx .sm{margin-top:0}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}
.tile{border:1px solid var(--line);border-radius:14px;padding:16px 18px;background:#fff;display:flex;flex-direction:column}
.tl{margin:0;font-weight:600;line-height:1.3;min-height:2.6em;text-wrap:balance}
.ft .v{display:inline-flex;flex-direction:column}
.ft small{font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:var(--soft);font-weight:600;line-height:1.4}
.tv{margin:8px 0 0}
.tv .ft{align-items:stretch}
.tv .ft .v{justify-content:space-between}
.tv .arr{align-self:flex-end}
.tv .arr{padding-bottom:4px}
.tv .old{font-size:22px;min-width:2.2ch}
.tv strong{font-size:32px}
.tv .u{font-size:18px}
.chip{align-self:flex-start;margin:8px 0 0;font-size:13px;font-weight:700;color:#24662a;background:#eaf4ea;border-radius:999px;padding:2px 9px;white-space:nowrap}
.tn{margin:6px 0 0;font-size:14px;color:var(--soft)}
.tile .tn{margin-top:10px}
.richtingen{display:grid;grid-template-columns:repeat(var(--n,3),minmax(0,1fr));gap:22px}
.r{border:1px solid var(--line);border-radius:16px;overflow:hidden;display:flex;flex-direction:column;background:#fff}
.r .shots{border-radius:0}
.r .in{padding:30px 20px 22px;display:flex;flex-direction:column;flex:1}
.r h3{font-size:24px;letter-spacing:-.01em}
.r .knoppen{margin-top:auto;padding-top:8px}
.r ul{font-size:15px}
details{margin:0 0 12px;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
summary{cursor:pointer;font-weight:600;padding:10px 0;min-height:44px;display:flex;align-items:center;color:var(--ink);list-style:none}
summary::-webkit-details-marker{display:none}
summary::after{content:"+";margin-left:auto;font-size:22px;font-weight:400;color:var(--soft);line-height:1}
details[open] summary::after{content:"\\2212"}
.det{padding:0 0 4px}
dialog{border:0;padding:0;border-radius:12px;width:min(1300px,96vw);max-height:92vh;box-shadow:0 10px 40px rgba(0,0,0,.35)}
dialog[open]{display:flex;flex-direction:column}
dialog::backdrop{background:rgba(15,20,30,.7)}
dialog .bar{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px 12px;background:#fff;padding:10px 14px;border-bottom:1px solid var(--line);font-weight:700}
dialog .bar-r{display:flex;gap:8px;flex:none}
dialog .sm-btn{font-size:15px;padding:6px 14px;min-height:40px}
dialog .close{font:inherit;border:1px solid var(--edge);background:#fff;border-radius:999px;padding:6px 14px;cursor:pointer;min-height:40px}
dialog .scroll{overflow:auto;flex:1 1 auto;min-height:0}  /* the rest of the dialog, however tall its bar wraps */
dialog .scroll.phone{background:var(--tint);padding:16px}
dialog .scroll.phone img{width:390px;max-width:100%%;margin:0 auto;border-radius:22px;border:3px solid #1c2430}
dialog .views{display:inline-flex;padding:3px;border:1px solid var(--line);border-radius:999px;background:var(--tint)}
dialog .views button{font:inherit;font-size:15px;font-weight:650;border:0;background:transparent;color:var(--soft);border-radius:999px;padding:6px 14px;min-height:36px;cursor:pointer}
dialog .views [aria-pressed="true"]{background:var(--brand);color:#fff}
footer{color:var(--soft);font-size:14px;padding:48px 0 40px;border-top:1px solid var(--line);margin-top:48px}
@media (max-width:900px){
  .hero{grid-template-columns:1fr;grid-template-areas:"head" "pic" "rest";row-gap:20px}
  .hero-head .knoppen{margin-bottom:4px}
  .richtingen{grid-template-columns:1fr}
  .fx{grid-template-columns:1fr;gap:20px}
}
@media (max-width:600px){
  .pair.desk{grid-template-columns:1fr}
  .tiles{grid-template-columns:1fr 1fr;gap:8px}
  .tv .old{font-size:17px} .tile .tn{font-size:13px}
  .tile{padding:12px 16px}
  .tl{min-height:0}
  .tv strong{font-size:24px}
  .zoom{left:18px;bottom:10px;font-size:12px}
  dialog .bar>span:first-child{display:none}
  dialog .bar-r{margin-left:auto}
  .hero-head .btn.big,.hero-head .btn-alt.big{width:100%%;justify-content:center}
}
"""

JS = """
const pane=(d,v)=>{d.querySelectorAll('[data-pane]').forEach(p=>p.hidden=p.dataset.pane!==v);d.querySelectorAll('.views [data-view]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.view===v)))};
document.querySelectorAll('[data-full]').forEach(b=>b.addEventListener('click',()=>{const d=document.getElementById(b.dataset.full);if(!d)return;pane(d,d.querySelector('[data-pane="'+b.dataset.view+'"]')?b.dataset.view:'desktop');d.showModal()}));
document.querySelectorAll('dialog .views [data-view]').forEach(b=>b.addEventListener('click',()=>pane(b.closest('dialog'),b.dataset.view)));
document.querySelectorAll('dialog').forEach(d=>{d.addEventListener('click',e=>{if(e.target===d)d.close()});d.querySelector('.close').addEventListener('click',()=>d.close())});
"""

LOCK = ('<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" '
        'stroke-width="2"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>')
ZOOM = ('<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" '
        'stroke-width="2.2"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4M11 8v6M8 11h6"/></svg>')
ARROW = ('<svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" '
         'stroke-width="2.4"><path d="M7 17L17 7M9 7h8v8"/></svg>')


def build(spec_path: Path, out: Path, url_base: str | None = None) -> Path:
    """url_base: where the folder is served ("/voorstellen/"); default /<out folder>/, "" = relative paths."""
    spec = json.loads(spec_path.read_text())
    base = spec_path.parent
    lang = spec.get("lang", "nl")
    t = {**TEXT.get(lang, TEXT["nl"]), **spec.get("text", {})}
    layout = spec.get("layout", "primary")
    if layout not in ("primary", "equal"):
        sys.exit(f"layout must be primary or equal, not {layout!r}")
    dirs = spec["directions"]
    letters = [str(d.get("letter", "")) for d in dirs]
    if not dirs or any(len(x) != 1 or not x.isascii() or not x.isupper() for x in letters) or len(set(letters)) != len(letters):
        sys.exit(f"directions need unique one-letter A-Z letters, got {letters}")
    DEC["sep"] = t["dec"]
    final, out = out, out.parent / f".{out.name}.building"  # stage: a failed run leaves the old page intact
    shutil.rmtree(out, ignore_errors=True)
    imgs = Images(base, out, f"/{final.name}/" if url_base is None else url_base)
    tenant = spec["tenant"]
    measured = "" if layout == "primary" else t["measured"].format(letter=dirs[0]["letter"], name=dirs[0]["name"])

    logo = imgs.put(spec.get("logo"), "logo", width=480) if spec.get("logo") else None
    dialogs, body = [], []
    if layout == "primary":
        first, rest = dirs[0], dirs[1:]
        ba = spec.get("before_after") or {}
        h, dlg = hero(first, imgs, t, spec.get("fixes", []), spec.get("findability"), base, ba.get("url"))
        body.append(h)
        dialogs.append(dlg)
        body.append(findability(spec.get("findability"), base, t))
        body.append(before_after(ba, imgs, t))
        if rest:
            cards = []
            for d in rest:
                c, dlg = card(d, imgs, t, secondary=True)
                cards.append(c)
                dialogs.append(dlg)
            body.append(f"""<section class="blok" aria-labelledby="other-t">
  <h2 id="other-t">{e(t['other_title'])}</h2>
  <p class="lead">{e(t['other_lead'])}</p>
  <div class="richtingen" style="--n:{len(rest)}">{''.join(cards)}</div>
</section>""")
        body.append(f"""<section class="slot" aria-labelledby="slot-t">
  <p class="letter">{e(t['proposal'])}</p><h2 id="slot-t">{e(first['name'])}</h2>
  <p class="pitch">{e(first.get('pitch'))}</p>
  <p class="knoppen">{ext(first['url'], t['open'], t, 'btn big')}</p>
</section>""")
    else:
        cards = []
        for d in dirs:
            c, dlg = card(d, imgs, t)
            cards.append(c)
            dialogs.append(dlg)
        body.append(f'<div class="richtingen" style="--n:{len(dirs)};margin-top:28px">{"".join(cards)}</div>')
        body.append(before_after(spec.get("before_after"), imgs, t, measured))
        body.append(findability(spec.get("findability"), base, t, measured))

    title = t["title_primary"] if layout == "primary" else t["title_equal"]
    title = spec.get("text", {}).get("title", title)
    logo_html = f'<img src="{logo}" alt="{e(tenant)}" width="240" height="64">' if logo else ""
    intro = f'<p class="intro">{e(spec["intro"])}</p>' if spec.get("intro") else ""
    credit = spec.get("credit") or {}
    page = f"""<!doctype html>
<html lang="{e(lang)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>{e(title)} · {e(tenant)}</title>
<style>{CSS % {"brand": readable(spec.get("brand", "#1f5f8b"))}}</style>
{f'<link rel="stylesheet" href="{e(credit["css"])}">' if credit.get("css") else ''}
</head>
<body>
<div class="private"><div class="wrap">{LOCK}<span>{e(t['private'].format(tenant=tenant))}</span></div></div>
<header class="top wrap">{logo_html}<div><h1>{e(title)}</h1>{intro}</div></header>
<main class="wrap">
{''.join(body)}
</main>
{''.join(dialogs)}
<footer class="wrap">{e(t['footer'].format(by=spec.get('by', '')))}</footer>
<script src="{imgs.prefix}proposal.js" defer></script>
{re.sub(r"\{%-?\s*comment\s*-?%\}.*?\{%-?\s*endcomment\s*-?%\}\s*", "", credit.get("html", ""), flags=re.S)}
</body>
</html>
"""
    (out / "index.html").write_text(page)
    (out / "proposal.js").write_text(JS.strip() + "\n")  # a file, not inline: sites run a CSP without 'unsafe-inline'
    shutil.rmtree(final, ignore_errors=True)
    out.rename(final)
    return final / "index.html"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("spec", type=Path)
    ap.add_argument("--out", type=Path, required=True, help="folder to write (e.g. <site>/voorstellen)")
    ap.add_argument("--base", default=None,
                    help='URL path the folder is served at (default "/<out folder>/"; "" = relative, for file:// previews)')
    a = ap.parse_args()
    print(build(a.spec.resolve(), a.out.resolve(), a.base))


if __name__ == "__main__":
    main()
