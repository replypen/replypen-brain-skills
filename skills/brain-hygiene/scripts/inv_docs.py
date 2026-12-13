"""Markdown side of inventory.py: per-doc words/chars/roles, startup per plane vs budget, repeated text,
dangling links, no-inbound-link docs, history and emphasis smells, wording pins, `--terms` hits."""

from __future__ import annotations

import ast
import hashlib
import re
from collections import defaultdict
from pathlib import Path

import brain_paths
import brain_structure as bs
from brain_hygiene import (
    STARTUP_AGENTS_MD_NOTICE,
    STARTUP_DOC_NOTICE,
    STARTUP_TOTAL_NOTICE,
    _frontmatter_list,
)
from inv_layers import (
    GENERIC_NAMES,
    TEXT_SUFFIXES,
    Layer,
    is_test,
    resolve_link,
    suffixes,
)

MIN_PARA_WORDS = 12           # a repeated paragraph/list item must be at least this long
MIN_PIN_WORDS = 5             # a test string literal this long found verbatim in a doc pins its wording
EMPHASIS_PER_1000, EMPHASIS_MIN = 4.0, 3
ROLES = ("triage", "grounding", "agent", "principal")
# Startup budget per plane, chars (docs/brain-model.md §Startup context budget, the startup-size gate's
# constants). `principal` runs are answer-writer runs on the embedded-chat surface: AGENTS.md + agent +
# principal docs, `surfaces:`-limited ones included (the gate leaves those out of the agent sum), same budget.
PLANE_BUDGET = {"triage": None, "grounding": None, "agent": STARTUP_TOTAL_NOTICE, "principal": STARTUP_TOTAL_NOTICE}
UNJUDGED_DIRS = {"journal", "tests", "node_modules", "__pycache__"}
EMPHASIS = re.compile(r"\b(?:ALWAYS|NEVER|MUST|DO NOT|DON'T|IMPORTANT|CRITICAL|ONLY|NOOIT|ALTIJD|MOET|"
                      r"NIET|BELANGRIJK|JAMAIS|TOUJOURS|DOIT|NE PAS)\b")
# History = a history word, a who/when stamp, a run/commit id or a score stamp. A date alone is a fact,
# and state words ("no longer shared", "niet langer", "vroeger komen") describe the customer's world.
HISTORY_WORDS = {
    "en": r"(?:we|they|it|this|that|(?-i:[A-Z][a-z]+)) used to|previously|formerly|replaces the old|old rule",
    "nl": r"voorheen|vroeger was|werd vervangen|tot voor kort",
    "fr": r"auparavant|anciennement|jusqu'à récemment",
}
HEX_ID = r"`?(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}(?:-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})?`?"
HISTORY = {
    "history-word": re.compile(r"\b(?:" + "|".join(HISTORY_WORDS.values()) + r")\b", re.IGNORECASE),
    "who-stamp": re.compile(r"\([A-Z][\w.]*\s*,\s*(?:20\d\d|\d{1,2}/\d{1,2})|\(\s*20\d\d-\d\d-\d\d\s*,\s*[A-Z]"
                            r"|\b(?i:added|changed|decided) by [A-Z]\w+"),
    "run-id": re.compile(r"(?i:\b(?:runs?|commits?|sha)\b).*?(?<![\w/#.\-])" + HEX_ID + r"(?![\w/]|\.\w)"
                         r"|(?<![\w/#.\-])" + HEX_ID + r"(?![\w/]|\.\w).*?(?i:\b(?:runs?|commits?)\b)"),
    "score-stamp": re.compile(r"\b\d+/\d+[- ]scored\b|\bscored \d+/\d+", re.IGNORECASE),
}
CODE_LINE = re.compile(r"^\s*(?:[-*+]\s+)?(?:\$ |>>> |(?:SELECT|WITH|FROM|WHERE|INSERT|UPDATE|DELETE|AND)\b"
                       r"|(?:uv|python3?|rp|rc|git|curl|bash)\s)")
HOST_LISTED = re.compile(r"chat_inspiration(?:\.md$|/)|actions/[^/]+/[^/]+\.md$")  # host-read without a link


def prose_lines(text: str) -> list[str]:
    """Lines with fenced/indented code and frontmatter blanked, inline code kept, numbering kept."""
    lines = [raw if bs.CODE_SPAN_RE.sub("", raw) == free else ""
             for raw, free in zip(text.splitlines(), bs.code_free_lines(text))]
    if lines and lines[0].strip() == "---":
        end = next((i for i, x in enumerate(lines[1:], 1) if x.strip() == "---"), 0)
        lines[:end + 1] = [""] * (end + 1)
    return lines


def history_smells(text: str) -> list[dict]:
    out = []
    for i, line in enumerate(prose_lines(text), 1):
        if not line.strip() or CODE_LINE.match(line):
            continue
        free = bs.CODE_SPAN_RE.sub("", line)  # words inside inline code are literals, ids are not
        for kind, rx in HISTORY.items():
            if m := rx.search(line if kind == "run-id" else free):
                out.append({"line": i, "kind": kind, "match": m.group(0)[:60], "text": line.strip()[:160]})
                break
    return out


def doc_units(text: str):
    """Paragraphs, list items and table rows outside code, as (normalised, raw) pairs."""
    unit = lambda raw: (" ".join(re.sub(r"[`*_>#|\[\]()]", " ", raw).lower().split()), raw)
    buf: list[str] = []
    # code blocks blanked, inline code kept: rules that differ only in a literal value are not repeats
    lines = [raw if bs.CODE_SPAN_RE.sub("", raw) == free else ""
             for raw, free in zip(text.splitlines(), bs.code_free_lines(text))]
    for line in lines + [""]:
        s = line.strip()
        if not s or s.startswith(("#", "|")) or bs.LIST_ITEM_RE.match(line):
            if buf:
                yield unit(" ".join(buf))
                buf = []
            if s.startswith("|"):
                yield unit(s)
            if not s or s.startswith(("#", "|")):
                continue
        buf.append(re.sub(r"^(?:[-*+]|\d{1,9}[.)])\s+", "", s))


def test_literals(lay: Layer) -> set[str]:
    """String literals of MIN_PIN_WORDS+ words in the layer's test .py files."""
    out = set()
    for rel in (p for p in lay.tracked if p.endswith(".py") and is_test(p)):
        try:
            tree = ast.parse(lay.text(rel))
        except SyntaxError:
            continue
        out |= {n.value.strip() for n in ast.walk(tree) if isinstance(n, ast.Constant)
                and isinstance(n.value, str) and len(n.value.split()) >= MIN_PIN_WORDS}
    return out


def startup(lay: Layer, docs: list[dict]) -> dict:
    """Hard-loaded source chars/words per plane; a `surfaces:`-limited doc counts only on `principal`."""
    mine = [d for d in docs if d["layer"] == lay.name]
    out = {}
    for plane in ROLES:
        want = {"agent", "principal"} if plane == "principal" else {plane}
        sel = [d for d in mine if want & set(d["roles"]) and (plane == "principal" or not d["surfaces"])]
        out[plane] = {"files": len(sel), "words": sum(d["words"] for d in sel),
                      "chars": sum(d["chars"] for d in sel), "budget": PLANE_BUDGET[plane]}
    agents = next((d for d in mine if d["path"] == "AGENTS.md" and d["roles"]), None)
    out["agents_md"] = {"chars": agents["chars"] if agents else 0, "budget": STARTUP_AGENTS_MD_NOTICE}
    out["agent_docs_over"] = [{"path": d["path"], "chars": d["chars"], "budget": STARTUP_DOC_NOTICE} for d in mine
                              if d["path"] != "AGENTS.md" and {"agent", "principal"} & set(d["roles"])
                              and d["chars"] > STARTUP_DOC_NOTICE]
    return out


def scan_docs(layers: list[Layer], doc, refs: dict[str, set]) -> dict:
    docs, repeats, dangling, words = [], defaultdict(set), [], {}
    snippet, words_of = {}, {}
    for lay in layers:
        pins = test_literals(lay)
        mds = [p for p in lay.tracked if p.endswith(".md")]
        sizes = {p: len(doc.strip_frontmatter(lay.text(p)).split()) for p in mds}
        words[lay.name] = {"run_visible_doc_words": sum(n for p, n in sizes.items() if p in lay.visible),
                           "hidden_doc_words": sum(n for p, n in sizes.items() if p not in lay.visible)}
        for rel in sorted(p for p in mds if p in lay.visible and not UNJUDGED_DIRS & set(p.split("/")[:-1])):
            text = lay.text(rel)
            body = doc.strip_frontmatter(text)
            n = len(body.split())
            roles = sorted((doc.include_in(text) - doc.unread_roles(rel, lay.kind)) & set(ROLES))
            if rel == "AGENTS.md" and lay.kind != "mirror":  # docs/brain-model.md: /brain both, /tenant agent
                roles = sorted(set(roles) | ({"agent", "grounding"} if lay.kind == "brain" else {"agent"}))
            fm = bs.parse_frontmatter(text) or {}
            caps = len(EMPHASIS.findall(body))
            docs.append({"layer": lay.name, "path": rel, "shared": lay.shared, "words": n, "chars": len(text),
                         "roles": roles, "surfaces": bool(_frontmatter_list(doc, text, "surfaces")),
                         "description": bool(fm.get("description", "").strip(" \"'")),
                         "history": history_smells(text), "pins": sum(1 for s in pins if s in text),
                         "emphasis": caps, "emphasis_per_1000": round(1000 * caps / max(n, 1), 1)})
            for key, raw in doc_units(body):
                if len(key.split()) >= MIN_PARA_WORDS:
                    h = hashlib.sha1(key.encode()).hexdigest()[:16]
                    repeats[h].add((lay.name, rel))
                    snippet.setdefault(h, raw[:110])
                    words_of[h] = len(key.split())
            for lineno, target in bs.iter_links(text):
                if bs.EXTERNAL_RE.match(target) or target.startswith("#"):
                    continue
                hit = resolve_link(layers, lay, rel, target)
                if hit and not (hit[0].root / hit[1]).exists():
                    dangling.append({"layer": lay.name, "path": rel, "line": lineno, "target": target})
    _lay, prefs, _note = brain_paths.check(layers[0].root, remote=False)
    seen = {(x["layer"], x["path"], x["line"]) for x in dangling}
    dangling += [{"layer": "brain", "path": r.sites[0][0], "line": r.sites[0][1], "target": r.path}
                 for r in prefs if r.verdict == "missing" and not r.conditional
                 and ("brain", *r.sites[0]) not in seen]
    groups = [{"sites": sorted(f"{a}:{b}" for a, b in sites), "words": words_of[h], "text": snippet[h],
               "cross_layer": len({a for a, _ in sites}) > 1} for h, sites in repeats.items() if len(sites) > 1]
    groups.sort(key=lambda g: (not g["cross_layer"], -g["words"] * (len(g["sites"]) - 1), g["sites"]))
    for d in docs:
        own = (d["layer"], d["path"])
        d["referenced"] = any(r[2] and r[:2] != own for s in suffixes(d["path"]) for r in refs.get(s, ()))
        if not d["referenced"] and d["path"].rsplit("/", 1)[-1] in GENERIC_NAMES and "/" in d["path"]:
            parent = d["path"].rsplit("/", 1)[0]
            d["referenced"] = any(r[2] and r[:2] != own for s in suffixes(parent) for r in refs.get(s, ()))
    unlinked = [d for d in docs if not d["referenced"] and not d["roles"] and not HOST_LISTED.match(d["path"])]
    return {"docs": docs, "repeats": groups, "dangling": sorted(dangling, key=lambda x: (x["layer"], x["path"])),
            "no_inbound_link": [d for d in unlinked if not d["description"]],
            "tree_reachable": [d for d in unlinked if d["description"]],
            "history_smells": [{"layer": d["layer"], "path": d["path"], **s} for d in docs for s in d["history"]],
            "words": words, "startup": {lay.name: startup(lay, docs) for lay in layers}}


def load_terms(path: str | None) -> list[str]:
    if not path:
        return []
    lines = Path(path).read_text("utf-8").splitlines()
    return sorted({t.strip() for t in lines if t.strip() and not t.lstrip().startswith("#")}, key=lambda t: (-len(t), t))


def term_hits(layers: list[Layer], terms: list[str]) -> list[dict]:
    """Run-visible text lines (tests excluded) that contain a term, whole-word, case-insensitive."""
    if not terms:
        return []
    rx = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, terms)) + r")(?!\w)", re.IGNORECASE)
    out = []
    for lay in layers:
        for rel in sorted(p for p in lay.visible if Path(p).suffix in TEXT_SUFFIXES and not is_test(p)):
            for i, line in enumerate(lay.text(rel).splitlines(), 1):
                if m := rx.search(line):
                    out.append({"layer": lay.name, "path": rel, "line": i, "term": m.group(0), "text": line.strip()[:160]})
    return out


def is_loud(x: dict) -> bool:
    return x["emphasis"] >= EMPHASIS_MIN and x["emphasis_per_1000"] >= EMPHASIS_PER_1000


def undescribed(x: dict) -> bool:
    return not x["description"] and x["path"] != "AGENTS.md"  # the root router is pasted whole, no gloss
