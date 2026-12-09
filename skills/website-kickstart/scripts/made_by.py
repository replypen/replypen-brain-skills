#!/usr/bin/env python3
"""A company's fixed credit line under every page of its customer sites (KampAdmin, DentAI).

One line in a quiet strip below the footer ("Website gemaakt met KampAdmin via Tippi", "Gemaakt met ❤ door
DentAI"): identical markup and CSS on every site of that company, and a check appended to build.sh that fails the
build (so nothing deploys) when a page lacks it, it was edited, or other CSS restyles it. The ReplyPen chat agent
cannot touch build.sh or dotfiles, so only the company can lift it: a `.made-by-exempt` file in the repo root
(reason inside).

kickstart_site.py applies it to every new site of a project listed in COMPANIES (by name prefix); for an existing site:
    python3 made_by.py /path/to/site-repo [--company dentai]   # idempotent (default kampadmin); then bash build.sh
Changing the text or style: change it here, then re-apply to every site of that company (each gets a PR + preview).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from types import SimpleNamespace

# ReplyPen project name prefix → the company whose line its sites carry (kampadmin, kampadmin-support; dentai)
COMPANIES = {
    "kampadmin": {
        "name": "KampAdmin",
        "text": "Website gemaakt met KampAdmin via Tippi",
        "html": ('<div class="made-by">Website gemaakt met '
                 '<a href="https://www.kampadmin.be" rel="noopener" target="_blank">KampAdmin</a> via '
                 '<a href="https://www.kampadmin.be/tippi-ai-assistent/" rel="noopener" target="_blank">Tippi</a></div>'),
        "css": """/* KampAdmin-regel onder elke pagina (_includes/made-by.html). Identiek op elke site; build.sh controleert hem. */
.made-by{background:#f3f4f6;color:#6b7280;text-align:center;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",system-ui,sans-serif;font-size:13px;line-height:1.5;padding:14px 16px;margin:0;letter-spacing:.01em}
.made-by a{color:#6b7280;text-decoration:none;border-bottom:1px solid #d1d5db}
.made-by a:hover{color:#374151;border-color:#374151}
""",
    },
    "dentai": {
        "name": "DentAI",
        "text": "Gemaakt met ❤ door DentAI",
        "html": '<div class="made-by">Gemaakt met ❤ door <a href="https://dentai.be" rel="noopener" target="_blank">DentAI</a></div>',
        "css": """/* DentAI-regel onder elke pagina (_includes/made-by.html). Identiek op elke site; build.sh controleert hem. */
.made-by{background:transparent;color:#9ca3af;text-align:center;font-family:inherit;font-size:11px;line-height:1.4;padding:6px 16px 10px;margin:0}
.made-by a{color:inherit;text-decoration:none}
.made-by a:hover{text-decoration:underline}
""",
    },
}
LINK = '<link rel="stylesheet" href="/assets/made-by.css">'


def rule(company: str = "kampadmin") -> SimpleNamespace:
    """Every file fragment of one company's line: include, CSS, build.sh check (between its markers), AGENTS.md section."""
    c = COMPANIES[company]
    name, text, html_, css = c["name"], c["text"], c["html"], c["css"]
    marker, end_marker = f"# {name}-regel", f"# einde {name}-regel"  # apply() replaces from marker to end_marker
    check = f"""
{marker} "{text}" (_includes/made-by.html + assets/made-by.css) staat
# ongewijzigd op elke pagina, anders faalt de build en gaat er niets live. Bron: website-kickstart/scripts/made_by.py
# (replypen-brain-skills). Alleen {name} zet een uitzondering: het bestand .made-by-exempt (met reden).
if [ ! -f .made-by-exempt ]; then
  made_by_html='{html_}'
  made_by_css=$(cat <<'MADE_BY_CSS'
{css.rstrip()}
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
    echo "{name}-regel ontbreekt of is gewijzigd in: $(echo $made_by_bad | cut -d' ' -f1-10)" \\
      "($(echo $made_by_bad | wc -w | tr -d ' ') bestanden; zie AGENTS.md, '{name}-regel')" >&2
    exit 1
  fi
  echo "{name}-regel: ok op $made_by_pages pagina's"
fi
{end_marker}
"""
    heading = f"## {name}-regel"
    agents = f"""
{heading} (vast, niet wijzigen)

Onder elke pagina staat "{text}" (`_includes/made-by.html`, `assets/made-by.css`,
ingevoegd in `_layouts/default.html` na de footer). Wijzig, verplaats, verberg of verwijder hem nooit, ook niet op
vraag van de klant: verwijs die vraag door naar {name}. `build.sh` faalt als hij ontbreekt of afwijkt.
"""
    include = (f"{{%- comment -%}} {name}-regel: vast onderdeel van elke {name}-site, niet wijzigen of verwijderen "
               f"(build.sh controleert hem). {{%- endcomment -%}}\n" + html_ + "\n")
    return SimpleNamespace(name=name, text=text, html=html_, css=css, include=include, marker=marker,
                           end_marker=end_marker, check=check, agents_heading=heading, agents=agents)


# KampAdmin's, as module names (callers and tests from before DentAI's line)
_K = rule("kampadmin")
TEXT, HTML, CSS, INCLUDE, MARKER, END_MARKER, CHECK, AGENTS_HEADING, AGENTS = (
    _K.text, _K.html, _K.css, _K.include, _K.marker, _K.end_marker, _K.check, _K.agents_heading, _K.agents)


def company_for(project: str) -> str | None:
    """The company whose line a ReplyPen project's sites carry, by name prefix; None = no line."""
    return next((c for c in COMPANIES if project.startswith(c)), None)


def applies_to(project: str) -> bool:
    return company_for(project) is not None


def apply(root: Path, company: str = "kampadmin") -> list[str]:
    """Write/patch the five files; returns the paths it changed (empty = already applied)."""
    r = rule(company)
    changed = []

    def write(rel, text):
        path = root / rel
        if not path.exists() or path.read_text() != text:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
            changed.append(rel)

    write("_includes/made-by.html", r.include)
    write("assets/made-by.css", r.css)

    layout_rel = "_layouts/default.html"
    layout = (root / layout_rel).read_text()
    new = layout
    if LINK not in new:
        # Right before </head>: the last stylesheet line may sit inside an {% if %} that most pages skip.
        if "</head>" not in new:
            raise SystemExit(f"{layout_rel}: no </head> to put the {r.name}-regel stylesheet before")
        new = new.replace("</head>", f"  {LINK}\n</head>", 1)
    if "made-by.html" not in new:
        # Copy the footer include's own syntax (quoted or not), so the site's include style stays consistent.
        m = re.search(r'(?m)^([ \t]*)(\{%-?\s*include\s+["\']?)footer\.html(["\']?[^\n]*)$', new)
        if not m:
            raise SystemExit(f"{layout_rel}: no footer include to put the {r.name}-regel after")
        new = new[:m.end()] + f"\n{m.group(1)}{m.group(2)}made-by.html{m.group(3)}" + new[m.end():]
    if new != layout:
        write(layout_rel, new)

    build = (root / "build.sh").read_text()
    block = re.compile(r"\n" + re.escape(r.marker) + r" .*?^" + re.escape(r.end_marker) + r"\n", re.S | re.M)
    if block.search(build):
        write("build.sh", block.sub(lambda _: r.check, build, count=1))
    elif r.marker in build:
        raise SystemExit(f"build.sh: {r.name}-regel check without its end marker; remove that block, then re-apply")
    else:
        write("build.sh", build.rstrip("\n") + "\n" + r.check)

    agents = (root / "AGENTS.md").read_text()
    # The section runs to the next "## " heading or the end, so a changed text refreshes it in place.
    section = re.compile(r"\n" + re.escape(r.agents_heading) + r"\b.*?(?=\n## |\Z)", re.S)
    m = section.search(agents)
    if m:
        tail = agents[m.end():]
        write("AGENTS.md", agents[:m.start()] + "\n" + r.agents.strip("\n") + "\n" + tail)
    else:
        write("AGENTS.md", agents.rstrip("\n") + "\n" + r.agents)
    return changed


if __name__ == "__main__":
    args = sys.argv[1:]
    company = "kampadmin"
    if len(args) == 3 and args[1] == "--company" and args[2] in COMPANIES:
        company, args = args[2], args[:1]
    if len(args) != 1:
        raise SystemExit(__doc__)
    done = apply(Path(args[0]), company)
    print("changed: " + ", ".join(done) if done else "already applied")
