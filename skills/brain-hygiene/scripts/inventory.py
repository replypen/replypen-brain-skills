#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# ///
"""Read-only whole-brain inventory for the monthly hygiene pass: where the words, the startup load and the
duplication are, as ranked shortlists for a judge. It never edits a checkout.

    uv run --no-project python inventory.py [--root .] [--out .replypen/hygiene/<YYYY-MM-DD>]
        [--usage <usage.json from brain-helper-devloop usage.py>] [--compare <older inventory.json>]

Layers: the brain (or tenant overlay) plus every `.replypen.toml [mirrors]` checkout on disk, each its own
layer flagged `shared` (owned elsewhere: propose, do not edit). Git-tracked files only. Run-visible =
tracked minus `.replypenignore`/`.rcignore`, host-hidden names and `_internal/` (kit `brain_paths` rules);
`journal/` and `tests/` docs are not judged.

Markdown: totals per layer (doc words, startup words per `include_in` role), heaviest docs, docs without
`description:`, orphans (no inbound reference from run-visible text, not hard-loaded), dangling links and
mount paths, repeated paragraphs (also across layers), history and emphasis smells. Python (AST): exact
duplicate functions, near duplicates (locals renamed), same-name drift, modules with no reference found,
entry scripts no test mentions, plus `--usage` launch counts. Smells are hints for a judge, not verdicts.

Writes OUT/inventory.json + OUT/inventory.md; `--compare` adds the headline delta. Deterministic for the
same commits (no timestamps). Exit 2 when --root is not a git checkout.
"""

from __future__ import annotations

import argparse
import ast
import copy
import datetime
import difflib
import hashlib
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "local-brain-work" / "scripts"))
import brain_paths
import brain_structure as bs
from brain_hygiene import load_brain_doc

TOP = 15                      # rows per shortlist in inventory.md
JSON_CAP = 300                # rows per list in inventory.json
MAX_BYTES = 512 << 10         # skip bigger files (generated corpora, dumps)
MIN_PARA_WORDS = 12           # a repeated paragraph/list item must be at least this long
MIN_FUNC_STMTS = 5            # exact/near duplicate functions: at least this many statements
MIN_DRIFT_STMTS = 3           # same-name drift: ignore trivial functions
DRIFT_SIMILARITY = 0.6        # same-name drift: line similarity of the bodies (locals renamed)
EMPHASIS_PER_1000, EMPHASIS_MIN = 4.0, 3
ROLES = ("triage", "grounding", "agent", "principal")
UNJUDGED_DIRS = {"journal", "tests", "node_modules", "__pycache__"}
TEXT_SUFFIXES = {".md", ".py", ".yaml", ".yml", ".toml", ".json", ".sh", ".txt", ".sql"}
GENERIC_NAMES = {"SKILL.md", "README.md", "INDEX.md", "AGENTS.md", "index.md", "__init__.py", "main.py"}
EMPHASIS = re.compile(r"\b(?:ALWAYS|NEVER|MUST|DO NOT|DON'T|IMPORTANT|CRITICAL|ONLY|NOOIT|ALTIJD|MOET|"
                      r"NIET|BELANGRIJK|JAMAIS|TOUJOURS|DOIT|NE PAS)\b")
HISTORY = {  # EN + NL + FR, small on purpose: hints for a judge
    "date": re.compile(r"\b20\d\d-\d\d-\d\d\b|\b\d{1,2}/\d{1,2}/(?:20)?\d\d\b"),
    "hash": re.compile(r"\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b"),
    "history-word": re.compile(r"\b(?:used to|no longer|previously|formerly|since (?:\d|jan|feb|mar|apr|may|jun|"
                               r"jul|aug|sep|oct|nov|dec)|replaces the old|old rule|vroeger|voorheen|niet langer|"
                               r"sinds \d|auparavant|anciennement|ne \w+ plus|depuis le)\b", re.IGNORECASE),
    "who-stamp": re.compile(r"\([A-Z][\w.]*\s*,\s*(?:20\d\d|\d{1,2}/\d{1,2})|\b(?i:added|changed|decided) by [A-Z]\w+"),
}
HOST_LISTED = re.compile(r"chat_inspiration(?:\.md$|/)|actions/[^/]+/[^/]+\.md$")  # host-read without a link
HOST_ENTRY = re.compile(r"actions/[^/]+/(?:script|preflight|policy)\.py$")  # host-run by name (docs/actions.md)
MOUNTS = ("/brain", "/tenant", "/mirrors", "/kb", "/skills")
GENERATED = re.compile(r"(?i)\bgenerated\b.{0,60}\bdo not (?:hand-)?edit\b|@generated")
PATH_TOKEN = re.compile(r"[\w@~.\-]*(?:/[\w@.\-]+)+/?|[\w.\-]+\.(?:md|py|ya?ml|json|sh|toml|sql)\b")


def git(root: Path, *args: str) -> str:
    proc = subprocess.run(["git", "-C", str(root), *args], check=False, capture_output=True, text=True)
    if proc.returncode:
        raise SystemExit(f"error: {root} is not a git checkout (git {args[0]}: {proc.stderr.strip()[:200]})")
    return proc.stdout


class Layer:
    def __init__(self, name: str, root: Path, kind: str, mount: str, shared: bool):
        self.name, self.root, self.kind, self.mount, self.shared = name, root, kind, mount, shared
        self.head = git(root, "rev-parse", "HEAD").strip()
        self.tracked = sorted(p for p in git(root, "ls-files", "-z").split("\0")
                              if p and (root / p).is_file() and not (root / p).is_symlink())
        self.tracked_set = set(self.tracked)
        shipped = brain_paths.Checkout(root).files()
        self.visible = {p for p in self.tracked if p in shipped and not p.startswith("_internal/")}
        self.aliases = {}  # tracked in-checkout symlink → its target, both layer-relative
        for p in git(root, "ls-files", "-z").split("\0"):
            if p and (root / p).is_symlink() and (t := (root / p).resolve()).is_relative_to(root.resolve()):
                self.aliases[p] = t.relative_to(root.resolve()).as_posix()
        self._text: dict[str, str] = {}

    def text(self, rel: str) -> str:
        if rel not in self._text:
            path = self.root / rel
            self._text[rel] = "" if path.stat().st_size > MAX_BYTES else path.read_text("utf-8", errors="replace")
        return self._text[rel]


def build_layers(root: Path, doc) -> tuple[list[Layer], list[str]]:
    root = Path(git(root, "rev-parse", "--show-toplevel").strip()).resolve()
    kind = doc.detect_repo_kind(root)[0]
    layers = [Layer("brain", root, kind, "/tenant" if kind == "tenant" else "/brain", False)]
    declared = brain_paths._toml(brain_paths._marker(root)).get("mirrors") or {}
    present = brain_paths._declared_mirrors(root)
    notes = [f"mirror {n}: not on disk ({p})" for n, p in sorted(declared.items()) if n not in present]
    for name, path in sorted(present.items()):
        try:
            layers.append(Layer(name, path, "mirror", f"/mirrors/{name}", True))
        except SystemExit as exc:
            notes.append(f"mirror {name}: {exc}")
    return layers, notes


def is_test(rel: str) -> bool:
    name = rel.rsplit("/", 1)[-1]
    return "tests" in rel.split("/")[:-1] or name.startswith("test_") or name.endswith("_test.py") \
        or name == "conftest.py"


def resolve_link(layers: list[Layer], lay: Layer, rel: str, target: str) -> tuple[Layer, str] | None:
    """A Markdown link as (serving layer, layer-relative path). A mount path goes to the layer mounted
    there; None for a mount not on disk (`/kb`, `/skills`, a mirror not checked out) or an escape."""
    path = target.split("#", 1)[0].split("?", 1)[0]
    if path.startswith(MOUNTS):
        for other in layers:
            if path.startswith(other.mount + "/"):
                res = bs.resolve_target(other.root, "", path[len(other.mount):])
                return (other, res) if res and res != ".." else None
        return None
    res = bs.resolve_target(lay.root, rel, target)
    return (lay, res) if res and res != ".." else None


def norm_token(tok: str) -> str:
    return re.sub(r"^(?:/brain/|/tenant/|/mirrors/[^/]+/|\./|(?:\.\./)+|/)", "", tok.rstrip("/.:,)"))


def suffixes(rel: str) -> list[str]:
    parts = rel.split("/")
    return ["/".join(parts[i:]) for i in range(len(parts))
            if not (i == len(parts) - 1 and parts[-1] in GENERIC_NAMES)]


# ── markdown ────────────────────────────────────────────────────────────────────────────────────────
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


def scan_docs(layers: list[Layer], doc, refs: dict[str, set]) -> dict:
    docs, repeats, dangling = [], defaultdict(set), []
    snippet, words_of = {}, {}
    for lay in layers:
        for rel in sorted(p for p in lay.visible if p.endswith(".md")
                          and not UNJUDGED_DIRS & set(p.split("/")[:-1])):
            text = lay.text(rel)
            body = doc.strip_frontmatter(text)
            words = len(body.split())
            roles = sorted((doc.include_in(text) - doc.unread_roles(rel, lay.kind)) & set(ROLES))
            if rel == "AGENTS.md" and lay.kind != "mirror":  # docs/brain-model.md: /brain both, /tenant agent
                roles = sorted(set(roles) | ({"agent", "grounding"} if lay.kind == "brain" else {"agent"}))
            fm = bs.parse_frontmatter(text) or {}
            smells = [{"kind": k, "line": i, "text": line.strip()[:90]}
                      for i, line in enumerate(bs.code_free_lines(text), 1) for k, rx in HISTORY.items()
                      if rx.search(line) and not (k == "date" and line.lstrip().startswith(("date:", "updated:")))]
            caps = len(EMPHASIS.findall(body))
            docs.append({"layer": lay.name, "path": rel, "shared": lay.shared, "words": words, "roles": roles,
                         "description": bool(fm.get("description", "").strip(" \"'")), "history": smells,
                         "emphasis": caps, "emphasis_per_1000": round(1000 * caps / max(words, 1), 1)})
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
    brain = layers[0]
    _lay, prefs, _note = brain_paths.check(brain.root, remote=False)
    seen = {(x["layer"], x["path"], x["line"]) for x in dangling}
    dangling += [{"layer": "brain", "path": r.sites[0][0], "line": r.sites[0][1], "target": r.path}
                 for r in prefs if r.verdict == "missing" and not r.conditional
                 and ("brain", *r.sites[0]) not in seen]
    groups = []
    for h, sites in repeats.items():
        if len(sites) > 1:
            groups.append({"sites": sorted(f"{a}:{b}" for a, b in sites), "words": words_of[h], "text": snippet[h],
                           "cross_layer": len({a for a, _ in sites}) > 1})
    groups.sort(key=lambda g: (not g["cross_layer"], -g["words"] * (len(g["sites"]) - 1), g["sites"]))
    for d in docs:
        own = (d["layer"], d["path"])
        d["referenced"] = any(r[2] and r[:2] != own for s in suffixes(d["path"]) for r in refs.get(s, ()))
        if not d["referenced"] and d["path"].rsplit("/", 1)[-1] in GENERIC_NAMES and "/" in d["path"]:
            parent = d["path"].rsplit("/", 1)[0]
            d["referenced"] = any(r[2] and r[:2] != own for s in suffixes(parent) for r in refs.get(s, ()))
    orphans = [d for d in docs if not d["referenced"] and not d["roles"] and not HOST_LISTED.match(d["path"])]
    return {"docs": docs, "repeats": groups, "dangling": sorted(dangling, key=lambda x: (x["layer"], x["path"])),
            "orphans": orphans}


def reference_index(layers: list[Layer]) -> dict[str, set]:
    """Path-like token (layer-relative form) → referring (layer, rel, run-visible). Tracked non-test text."""
    refs: dict[str, set] = defaultdict(set)
    for lay in layers:
        for rel in lay.tracked:
            if Path(rel).suffix not in TEXT_SUFFIXES or is_test(rel) or rel.startswith("journal/"):
                continue
            text = lay.text(rel)
            site = (lay.name, rel, rel in lay.visible)
            for tok in PATH_TOKEN.findall(text):
                refs[norm_token(tok)].add(site)
            if rel.endswith(".md"):
                for _n, target in bs.iter_links(text):
                    if hit := resolve_link(layers, lay, rel, target):
                        refs[hit[1]].add(site)
    for lay in layers:  # a reference to a tracked symlink (file or dir) also reaches its target
        for alias, target in lay.aliases.items():
            for key in [k for k in refs if k == alias or k.startswith(alias + "/")]:
                refs[target + key[len(alias):]] |= refs[key]
    return refs


# ── python ──────────────────────────────────────────────────────────────────────────────────────────
class _Canon(ast.NodeTransformer):
    def __init__(self, names: dict[str, str]):
        self.names = names

    def visit_Name(self, node):
        node.id = self.names.get(node.id, node.id)
        return node

    def visit_arg(self, node):
        node.arg = self.names.get(node.arg, node.arg)
        return node


def fn_keys(fn) -> tuple[str, str, int, str]:
    body = fn.body[1:] if (fn.body and isinstance(fn.body[0], ast.Expr)
                           and isinstance(getattr(fn.body[0], "value", None), ast.Constant)
                           and isinstance(fn.body[0].value.value, str)) else fn.body
    mod = ast.Module(body=body, type_ignores=[])
    exact = hashlib.sha1((ast.dump(fn.args) + ast.dump(mod)).encode()).hexdigest()[:16]
    local: dict[str, str] = {}
    for node in ast.walk(ast.Module(body=[fn], type_ignores=[])):
        name = node.arg if isinstance(node, ast.arg) else node.id if isinstance(node, ast.Name) and \
            isinstance(node.ctx, ast.Store) else None
        if name and name not in local:
            local[name] = f"v{len(local)}"
    clone = _Canon(local).visit(copy.deepcopy(fn))
    cbody = clone.body[1:] if body is not fn.body else clone.body
    near = hashlib.sha1((ast.dump(clone.args) + ast.dump(ast.Module(body=cbody, type_ignores=[]))).encode()).hexdigest()[:16]
    canon = ast.unparse(ast.Module(body=cbody, type_ignores=[]))
    return exact, near, sum(isinstance(n, ast.stmt) for n in ast.walk(mod)), canon


def drift_groups(fns: list[dict]) -> list[dict]:
    """Same top-level name in 2+ modules, bodies differ but stay similar (a copy that drifted). Unrelated
    bodies under one conventional name (`main`-like entry points, per-action `preflight`) are not drift."""
    by = defaultdict(list)
    for f in fns:
        by[f["name"]].append(f)
    out = []
    for name, fs in sorted(by.items()):
        keep = {f["site"] for a in fs for f in fs if a["exact"] != f["exact"] and a["module"] != f["module"]
                and difflib.SequenceMatcher(None, a["canon"].splitlines(), f["canon"].splitlines()).ratio()
                >= DRIFT_SIMILARITY}
        if keep:
            sel = [f for f in fs if f["site"] in keep]
            out.append({"name": name, "sites": sorted(keep), "variants": len({f["exact"] for f in sel}),
                        "stmts": max(f["stmts"] for f in sel), "cross_layer": len({f["layer"] for f in sel}) > 1})
    return sorted(out, key=lambda g: (not g["cross_layer"], -g["stmts"] * (len(g["sites"]) - 1), g["sites"]))


def scan_python(layers: list[Layer], refs: dict[str, set], usage: dict[str, dict]) -> dict:
    fns, modules, errors = [], [], []
    importers: dict[str, set] = defaultdict(set)  # module name component → importing non-test (layer, rel)
    tests_text = "\n".join(lay.text(p) for lay in layers for p in lay.tracked if p.endswith(".py") and is_test(p))
    for lay in layers:
        for rel in (p for p in lay.tracked if p.endswith(".py") and not p.startswith(".") and not is_test(p)):
            try:
                tree = ast.parse(lay.text(rel))
            except SyntaxError:
                errors.append(f"{lay.name}:{rel}")
                continue
            for node in ast.walk(tree):
                names = [c for a in node.names for c in a.name.split(".")] if isinstance(node, ast.Import) else \
                    (node.module or "").split(".") + [a.name for a in node.names] \
                    if isinstance(node, ast.ImportFrom) else []
                for n in names:
                    importers[n].add((lay.name, rel))
            text = lay.text(rel)
            generated = bool(GENERATED.search(text[:2048])) or rel[:-3] + ".src.py" in lay.tracked_set
            row = {"layer": lay.name, "path": rel, "mount_path": f"{lay.mount}/{rel}", "visible": rel in lay.visible,
                   "loc": text.count("\n"), "entry": "__main__" in text, "generated": generated}
            row["functions"] = 0
            # duplicates/drift: run-visible hand-written code only (a bundle repeats its sources by design)
            for node in tree.body if row["visible"] and not generated else ():
                if isinstance(node, ast.ClassDef):
                    items = [(f"{node.name}.{f.name}", f, False) for f in node.body
                             if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))]
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    items = [(node.name, node, True)]
                else:
                    continue
                row["functions"] += len(items)
                for qual, f, top in items:
                    exact, near, stmts, canon = fn_keys(f)
                    fns.append({"site": f"{lay.name}:{rel}::{qual}", "layer": lay.name, "module": rel, "name": qual,
                                "top": top, "stmts": stmts, "exact": exact, "near": near, "canon": canon})
            modules.append(row)
    for row in modules:
        stem = Path(row["path"]).stem
        own = (row["layer"], row["path"])
        row["imported"] = bool(importers.get(stem, set()) - {own})
        row["mentioned"] = any(r[:2] != own for s in suffixes(row["path"]) for r in refs.get(s, ()))
        row["tested"] = bool(re.search(rf"\b{re.escape(stem)}\b", tests_text))
        if (u := usage.get(row["mount_path"])) is not None:
            row["usage"] = {k: u.get(k, 0) for k in ("customer_runs", "test_runs", "launches", "imports")}

    def grouped(key: str, keep) -> list[dict]:
        by = defaultdict(list)
        for f in fns:
            if keep(f):
                by[f[key]].append(f)
        out = [{"sites": sorted(f["site"] for f in fs), "stmts": max(f["stmts"] for f in fs),
                "cross_layer": len({f["layer"] for f in fs}) > 1, "variants": len({f["exact"] for f in fs})}
               for fs in by.values() if len({(f["layer"], f["module"], f["name"]) for f in fs}) > 1]
        return sorted(out, key=lambda g: (not g["cross_layer"], -g["stmts"] * (len(g["sites"]) - 1), g["sites"]))

    big = lambda f: f["stmts"] >= MIN_FUNC_STMTS
    exact = grouped("exact", big)
    near = [g for g in grouped("near", big) if g["variants"] > 1]
    drift = drift_groups([f for f in fns if f["top"] and f["stmts"] >= MIN_DRIFT_STMTS
                          and f["name"] != "main" and not f["name"].startswith(("__", "test_"))])
    unref = [m for m in modules if m["visible"] and not m["imported"] and not m["mentioned"]
             and not m["path"].endswith("__init__.py") and not HOST_ENTRY.search(m["path"])]
    untested = [m for m in modules if m["entry"] and m["visible"] and not m["tested"]]
    rank = lambda m: (-(m.get("usage") or {}).get("launches", 0), -m["loc"], m["layer"], m["path"])
    idle = [m for m in modules if m["entry"] and m["visible"] and (m.get("usage") or {"launches": 1})["launches"] == 0]
    return {"modules": modules, "idle": sorted(idle, key=rank), "exact": exact, "near": near, "drift": drift, "parse_errors": errors,
            "unreferenced": sorted(unref, key=rank), "untested": sorted(untested, key=rank)}


# ── report ──────────────────────────────────────────────────────────────────────────────────────────
def headline(layers: list[Layer], d: dict, py: dict, usage: bool) -> dict:
    per = {}
    for lay in layers:
        docs = [x for x in d["docs"] if x["layer"] == lay.name]
        mods = [m for m in py["modules"] if m["layer"] == lay.name]
        per[lay.name] = {"shared": lay.shared, "head": lay.head, "files": len(lay.tracked),
                         "visible_files": len(lay.visible), "docs": len(docs),
                         "doc_words": sum(x["words"] for x in docs),
                         "startup_words": {r: sum(x["words"] for x in docs if r in x["roles"]) for r in ROLES},
                         "py_files": len(mods), "py_loc": sum(m["loc"] for m in mods)}
    return {"layers": per,
            "doc_words": sum(v["doc_words"] for v in per.values()),
            "startup_words_agent": sum(v["startup_words"]["agent"] for v in per.values()),
            "startup_words_grounding": sum(v["startup_words"]["grounding"] for v in per.values()),
            "startup_words_triage": sum(v["startup_words"]["triage"] for v in per.values()),
            "docs_without_description": sum(map(undescribed, d["docs"])),
            "orphans": len(d["orphans"]), "dangling": len(d["dangling"]), "repeated_text": len(d["repeats"]),
            "history_docs": sum(1 for x in d["docs"] if x["history"]),
            "emphasis_docs": sum(1 for x in d["docs"] if is_loud(x)),
            "duplicate_functions": len(py["exact"]), "near_duplicates": len(py["near"]),
            "same_name_drift": len(py["drift"]), "unreferenced_modules": len(py["unreferenced"]),
            "untested_scripts": len(py["untested"]), "py_loc": sum(v["py_loc"] for v in per.values()),
            **({"zero_launch_helpers": len(py["idle"])} if usage else {})}


def undescribed(x: dict) -> bool:
    return not x["description"] and x["path"] != "AGENTS.md"  # the root router is pasted whole, no gloss


def is_loud(x: dict) -> bool:
    return x["emphasis"] >= EMPHASIS_MIN and x["emphasis_per_1000"] >= EMPHASIS_PER_1000


def delta(old: dict, new: dict) -> list[tuple[str, int, int]]:
    return [(k, old.get(k, 0), v) for k, v in new.items() if isinstance(v, int)]


def render(rep: dict) -> str:
    h, d, py = rep["headline"], rep["docs"], rep["python"]
    out = ["# Brain hygiene inventory", "",
           "Hints for a judge, not verdicts. `shared` layers are owned elsewhere: propose, do not edit.", ""]
    if rep.get("compare"):
        out += ["## Delta vs " + rep["compare"]["path"], "", "| metric | before | after | Δ |", "|---|--:|--:|--:|"]
        out += [f"| {k} | {a} | {b} | {b - a:+d} |" for k, a, b in rep["compare"]["delta"]] + [""]
    out += ["## Headline", "", "| metric | value |", "|---|--:|"]
    out += [f"| {k} | {v} |" for k, v in h.items() if isinstance(v, int)] + [""]
    out += [f"| layer | shared | files | visible | docs | doc words | startup {'/'.join(ROLES)} | py | py loc |",
            "|---|---|--:|--:|--:|--:|---|--:|--:|"]
    for name, v in h["layers"].items():
        s = "/".join(str(v["startup_words"][r]) for r in ROLES)
        out.append(f"| {name} | {'yes' if v['shared'] else ''} | {v['files']} | {v['visible_files']} | {v['docs']} | "
                   f"{v['doc_words']} | {s} | {v['py_files']} | {v['py_loc']} |")
    out += [f"\nNote: {n}" for n in rep["notes"]]

    def section(title: str, rows: list, fmt) -> None:
        out.extend(["", f"## {title} ({len(rows)})", ""])
        out.extend(fmt(r) for r in rows[:TOP])
        if len(rows) > TOP:
            out.append(f"- … {len(rows) - TOP} more in inventory.json")

    loc = lambda x: f"`{x['layer']}:{x['path']}`"
    sites = lambda g: ", ".join(f"`{s}`" for s in g["sites"][:4]) + (" …" if len(g["sites"]) > 4 else "")
    section("Duplicate functions (identical body)", py["exact"],
            lambda g: f"- {g['stmts']} stmts{' · cross-layer' if g['cross_layer'] else ''}: {sites(g)}")
    section("Near duplicates (same body, locals renamed)", py["near"],
            lambda g: f"- {g['stmts']} stmts{' · cross-layer' if g['cross_layer'] else ''}: {sites(g)}")
    section("Same name, different body (drift)", py["drift"],
            lambda g: f"- `{g['name']}` × {g['variants']} variants{' · cross-layer' if g['cross_layer'] else ''}: {sites(g)}")
    section("Repeated text (2+ files)", d["repeats"],
            lambda g: f"- {g['words']} words{' · cross-layer' if g['cross_layer'] else ''}: {sites(g)} — “{g['text']}”")
    section("Heaviest docs", sorted(d["docs"], key=lambda x: (-x["words"], x["layer"], x["path"])),
            lambda x: f"- {x['words']} words {loc(x)}" + (f" · hard-loaded {','.join(x['roles'])}" if x["roles"] else ""))
    section("Orphans (no inbound reference, not hard-loaded)", sorted(d["orphans"], key=lambda x: (x["description"], -x["words"])),
            lambda x: f"- {loc(x)} {x['words']} words" + ("" if x["description"] else " · no description"))
    section("Dangling references", d["dangling"], lambda x: f"- {loc(x)}:{x['line']} → `{x['target']}`")
    section("Docs without description:", sorted(filter(undescribed, d["docs"]), key=lambda x: -x["words"]),
            lambda x: f"- {loc(x)} {x['words']} words")
    section("History smells", sorted((x for x in d["docs"] if x["history"]), key=lambda x: -len(x["history"])),
            lambda x: f"- {loc(x)} {len(x['history'])} hits: " + "; ".join(
                f"L{s['line']} {s['kind']}" for s in x["history"][:4]))
    section("Emphasis density (ALL-CAPS imperatives per 1000 words)",
            sorted((x for x in d["docs"] if is_loud(x)), key=lambda x: -x["emphasis_per_1000"]),
            lambda x: f"- {loc(x)} {x['emphasis_per_1000']} ({x['emphasis']} in {x['words']} words)")
    use = lambda m: f" · launches {m['usage']['launches']}, customer runs {m['usage']['customer_runs']}" if "usage" in m else ""
    section("Modules with no reference found (not imported, path not mentioned)", py["unreferenced"],
            lambda m: f"- {loc(m)} {m['loc']} loc{use(m)}")
    section("Entry scripts no test mentions", py["untested"], lambda m: f"- {loc(m)} {m['loc']} loc{use(m)}")
    if "zero_launch_helpers" in h:
        section("Entry helpers with zero launches in the --usage window (this project only)", py["idle"],
                lambda m: f"- {loc(m)} {m['loc']} loc{use(m)}")
    if py["parse_errors"]:
        out += ["", "Not parsed (syntax error): " + ", ".join(py["parse_errors"][:10])]
    return "\n".join(out) + "\n"


def load_usage(path: str | None) -> dict[str, dict]:
    if not path:
        return {}
    data = json.loads(Path(path).read_text())
    return {h["path"]: h for h in data.get("helpers", []) if isinstance(h, dict) and h.get("path")}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="inventory.py", description=__doc__.split("\n\n")[0])
    p.add_argument("--root", default=".", help="brain checkout (default: cwd)")
    p.add_argument("--out", help="output dir (default: <root>/.replypen/hygiene/<today>)")
    p.add_argument("--usage", help="usage.json from brain-helper-devloop usage.py: joins launch counts")
    p.add_argument("--compare", help="an older inventory.json: adds the headline delta")
    args = p.parse_args(argv)
    doc = load_brain_doc()
    if doc is None:
        raise SystemExit("error: kit runtime/lib/brain_doc.py missing: reinstall the kit")
    try:
        layers, notes = build_layers(Path(args.root).resolve(), doc)
    except SystemExit as exc:
        print(exc, file=sys.stderr)
        return 2
    out = Path(args.out) if args.out else layers[0].root / ".replypen" / "hygiene" / datetime.date.today().isoformat()
    if args.compare and (out / "inventory.json").resolve() == Path(args.compare).resolve():
        print(f"error: --compare {args.compare} is in the output dir; pass another --out", file=sys.stderr)
        return 2
    refs = reference_index(layers)
    d = scan_docs(layers, doc, refs)
    usage = load_usage(args.usage)
    py = scan_python(layers, refs, usage)
    rep = {"schema": 1, "root": str(layers[0].root), "notes": notes, "headline": headline(layers, d, py, bool(usage)),
           "docs": {k: v[:JSON_CAP] if k != "docs" else v for k, v in d.items()},
           "python": {k: v[:JSON_CAP] if k != "modules" else v for k, v in py.items()}}
    if args.compare:
        old = json.loads(Path(args.compare).read_text())["headline"]
        rep["compare"] = {"path": args.compare, "delta": delta(old, rep["headline"])}
    out.mkdir(parents=True, exist_ok=True)
    (out / "inventory.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False, default=sorted) + "\n")
    (out / "inventory.md").write_text(render(rep))
    print(out / "inventory.md", file=sys.stderr)
    if rep.get("compare"):
        print("\n".join(f"{k}: {a} -> {b} ({b - a:+d})" for k, a, b in rep["compare"]["delta"] if a != b) or "no change")
    return 0


if __name__ == "__main__":
    sys.exit(main())
