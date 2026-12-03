#!/usr/bin/env python3
"""The SaaS's fixed credit line under every page of its customer sites (KampAdmin, DentAI).

One light grey strip below the footer ("Website gemaakt met KampAdmin via Tippi", "Gemaakt met ❤ door DentAI"):
identical markup and CSS on every site of that SaaS, and a check appended to build.sh that fails the build (so
nothing deploys) when a page lacks it, it was edited, or other CSS restyles it. The links are plain followable
links: on the customer's own domain they are real backlinks. The ReplyPen chat agent cannot touch build.sh or
dotfiles, so only the SaaS can lift it: a `.made-by-exempt` file in the repo root (reason inside).

kickstart_site.py applies it to every new site of a project in OWNERS; for an existing site:
    python3 made_by.py /path/to/site-repo [--project dentai] [--lang fr]   # idempotent; then bash build.sh
--project defaults to kampadmin; --lang defaults to the literal <html lang> of _layouts/default.html, else the
owner's first language. One language per site (a bilingual site shows its main language on every page).
Changing a text or the style: change it here, then re-apply to every site (each gets a PR + preview).
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

# ReplyPen project prefix → owner name + credit HTML per language (first = default). No single quotes in the
# HTML: build.sh embeds it in a single-quoted string.
OWNERS = {
    "kampadmin": ("KampAdmin", {  # kampadmin, kampadmin-support
        "nl": ('<div class="made-by">Website gemaakt met '
               '<a href="https://www.kampadmin.be" rel="noopener" target="_blank">KampAdmin</a> via '
               '<a href="https://www.kampadmin.be/tippi-ai-assistent/" rel="noopener" target="_blank">Tippi</a></div>'),
    }),
    "dentai": ("DentAI", {
        "nl": '<div class="made-by">Gemaakt met ❤ door <a href="https://dentai.be" rel="noopener" target="_blank">DentAI</a></div>',
        "fr": '<div class="made-by">Réalisé avec ❤ par <a href="https://dentai.be" rel="noopener" target="_blank">DentAI</a></div>',
        "en": '<div class="made-by">Made with ❤ by <a href="https://dentai.be" rel="noopener" target="_blank">DentAI</a></div>',
    }),
}
LINK = '<link rel="stylesheet" href="/assets/made-by.css">'
CSS_RULES = """.made-by{background:#f3f4f6;color:#6b7280;text-align:center;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",system-ui,sans-serif;font-size:13px;line-height:1.5;padding:14px 16px;margin:0;letter-spacing:.01em}
.made-by a{color:#6b7280;text-decoration:none;border-bottom:1px solid #d1d5db}
.made-by a:hover{color:#374151;border-color:#374151}
"""
# An owner may ask for its own look. DentAI: no band, small and light, so the practice's own footer stays the
# end of the page; a plain link that underlines on hover.
OWNER_CSS = {
    "DentAI": """.made-by{background:transparent;color:#9ca3af;text-align:center;font-family:inherit;font-size:11px;line-height:1.4;padding:6px 16px 10px;margin:0}
.made-by a{color:inherit;text-decoration:none}
.made-by a:hover{text-decoration:underline}
""",
}


class Line:
    """One owner's credit line in one language, and every file text derived from it."""

    def __init__(self, owner: str, html: str):
        self.owner, self.html = owner, html

    @property
    def text(self) -> str:
        return re.sub(r"<[^>]+>", "", self.html)

    @property
    def css(self) -> str:
        return (f"/* {self.owner}-regel onder elke pagina (_includes/made-by.html). "
                f"Identiek op elke site; build.sh controleert hem. */\n" + OWNER_CSS.get(self.owner, CSS_RULES))

    @property
    def include(self) -> str:
        return (f"{{%- comment -%}} {self.owner}-regel: vast onderdeel van elke {self.owner}-site, niet wijzigen of "
                f"verwijderen (build.sh controleert hem). {{%- endcomment -%}}\n{self.html}\n")

    @property
    def marker(self) -> str:
        return f"# {self.owner}-regel"

    @property
    def end_marker(self) -> str:  # apply() replaces everything from marker to here, so a re-apply refreshes it
        return f"# einde {self.owner}-regel"

    @property
    def check(self) -> str:
        return f"""
{self.marker} "{self.text}" (_includes/made-by.html + assets/made-by.css) staat
# ongewijzigd op elke pagina, anders faalt de build en gaat er niets live. Bron: website-kickstart/scripts/made_by.py
# (replypen-brain-skills). Alleen {self.owner} zet een uitzondering: het bestand .made-by-exempt (met reden).
if [ ! -f .made-by-exempt ]; then
  made_by_html='{self.html}'
  made_by_css=$(cat <<'MADE_BY_CSS'
{self.css.rstrip()}
MADE_BY_CSS
)
  made_by_bad=""
  made_by_pages=0
  while IFS= read -r -d '' f; do
    grep -q '</body>' "$f" || continue
    made_by_pages=$((made_by_pages + 1))
    if ! grep -qF "$made_by_html" "$f" || ! grep -qF '{LINK}' "$f" || grep -qF '.made-by' "$f"; then
      made_by_bad="$made_by_bad ${{f#_site/}}"
    fi
  done < <(find _site -name '*.html' -print0 | sort -z)
  [ "$(cat _site/assets/made-by.css 2>/dev/null)" = "$made_by_css" ] || made_by_bad="$made_by_bad assets/made-by.css"
  made_by_css_elsewhere=$(grep -rlF --include='*.css' 'made-by' _site | grep -vx '_site/assets/made-by.css' | sed 's|^_site/||' || true)
  [ -z "$made_by_css_elsewhere" ] || made_by_bad="$made_by_bad $made_by_css_elsewhere"
  if [ -n "$made_by_bad" ]; then
    echo "{self.owner}-regel ontbreekt of is gewijzigd in: $(echo $made_by_bad | cut -d' ' -f1-10)" \\
      "($(echo $made_by_bad | wc -w | tr -d ' ') bestanden; zie AGENTS.md, '{self.owner}-regel')" >&2
    exit 1
  fi
  echo "{self.owner}-regel: ok op $made_by_pages pagina's"
fi
{self.end_marker}
"""

    @property
    def agents_heading(self) -> str:
        return f"## {self.owner}-regel"

    @property
    def agents(self) -> str:
        return f"""
{self.agents_heading} (vast, niet wijzigen)

Onder elke pagina staat "{self.text}" (`_includes/made-by.html`, `assets/made-by.css`,
ingevoegd in `_layouts/default.html` na de footer). Wijzig, verplaats, verberg of verwijder hem nooit, ook niet op
vraag van de klant: verwijs die vraag door naar {self.owner}. `build.sh` faalt als hij ontbreekt of afwijkt.
"""


def owner_key(project: str) -> str | None:
    return next((k for k in OWNERS if project.startswith(k)), None)


def applies_to(project: str) -> bool:
    return owner_key(project) is not None


def line_for(project: str, lang: str | None = None) -> Line:
    key = owner_key(project)
    if key is None:
        raise SystemExit(f"no credit line for project {project!r} (known: {', '.join(OWNERS)})")
    owner, variants = OWNERS[key]
    lang = (lang or "").split("-")[0].lower()
    return Line(owner, variants.get(lang) or next(iter(variants.values())))


def site_lang(root: Path) -> str | None:
    """The literal <html lang="xx"> of the default layout; None when absent or templated."""
    layout = root / "_layouts/default.html"
    m = re.search(r'<html[^>]*\blang="([A-Za-z-]+)"', layout.read_text()) if layout.exists() else None
    return m.group(1) if m else None


def apply(root: Path, project: str = "kampadmin", lang: str | None = None) -> list[str]:
    """Write/patch the five files; returns the paths it changed (empty = already applied)."""
    line = line_for(project, lang or site_lang(root))
    changed = []

    def write(rel, text):
        path = root / rel
        if not path.exists() or path.read_text() != text:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
            changed.append(rel)

    write("_includes/made-by.html", line.include)
    write("assets/made-by.css", line.css)

    layout_rel = "_layouts/default.html"
    layout = (root / layout_rel).read_text()
    new = layout
    if LINK not in new:
        # Right before </head>: the last stylesheet line may sit inside an {% if %} that most pages skip.
        if "</head>" not in new:
            raise SystemExit(f"{layout_rel}: no </head> to put the {line.owner}-regel stylesheet before")
        new = new.replace("</head>", f"  {LINK}\n</head>", 1)
    if "made-by.html" not in new:
        # On its own line after the footer include's line, in the include's own syntax (quoted or not). Outside any
        # {% unless %} on that line: pages without a footer still carry the line, so the check holds on every page.
        m = re.search(r'(?m)^([ \t]*)(?:.*?)(\{%-?\s*include\s+["\']?)footer\.html(["\']?\s*-?%\}).*$', new)
        if not m:
            raise SystemExit(f"{layout_rel}: no footer include to put the {line.owner}-regel after")
        new = new[:m.end()] + f"\n{m.group(1)}{m.group(2)}made-by.html{m.group(3)}" + new[m.end():]
    if new != layout:
        write(layout_rel, new)

    build = (root / "build.sh").read_text()
    block = re.compile(r"\n" + re.escape(line.marker) + r" .*?^" + re.escape(line.end_marker) + r"\n", re.S | re.M)
    if block.search(build):
        write("build.sh", block.sub(lambda _: line.check, build, count=1))
    elif line.marker in build:
        raise SystemExit(f"build.sh: {line.owner}-regel check without its end marker; remove that block, then re-apply")
    else:
        write("build.sh", build.rstrip("\n") + "\n" + line.check)

    agents = (root / "AGENTS.md").read_text()
    # The section runs to the next "## " heading or the end, so a changed text refreshes it in place.
    section = re.compile(r"\n" + re.escape(line.agents_heading) + r"\b.*?(?=\n## |\Z)", re.S)
    m = section.search(agents)
    if m:
        tail = agents[m.end():]
        write("AGENTS.md", agents[:m.start()] + "\n" + line.agents.strip("\n") + "\n" + tail)
    else:
        write("AGENTS.md", agents.rstrip("\n") + "\n" + line.agents)
    return changed


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("repo", type=Path)
    p.add_argument("--project", default="kampadmin", help="ReplyPen project (owner prefix): kampadmin, dentai")
    p.add_argument("--lang", help="language of the line (nl, fr, en); default: the layout's <html lang>")
    a = p.parse_args()
    done = apply(a.repo, a.project, a.lang)
    print("changed: " + ", ".join(done) if done else "already applied")
