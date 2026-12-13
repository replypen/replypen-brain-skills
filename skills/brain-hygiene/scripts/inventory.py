#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# ///
"""Read-only whole-brain inventory for the monthly hygiene pass: where the words, the startup load and the
duplication are, as ranked shortlists for a judge. It never edits a checkout.

    uv run --no-project python inventory.py [--root .] [--out .replypen/hygiene/<YYYY-MM-DD>]
        [--usage <usage.json from brain-helper-devloop usage.py>] [--compare <older inventory.json>]
        [--terms <file, one term per line>]

Layers: the checkout's own (brain or tenant overlay) first, then every `.replypen.toml [mirrors]` checkout
on disk, each flagged `shared` (owned elsewhere: propose, do not edit). Every headline and shortlist is per
layer, own layer first; shared layers get shorter lists. Git-tracked files only. Run-visible = tracked minus
`.replypenignore`/`.rcignore`, host-hidden names and `_internal/` (kit `brain_paths` rules); `journal/` and
`tests/` docs are not judged.

Markdown: run-visible vs hidden doc words, startup chars per plane vs budget, heaviest docs with wording pins
(test literals found verbatim), no-inbound-link docs (tree-reachable through `description:` listed apart),
dangling links and mount paths, repeated paragraphs, history smells (history word, who/when stamp, run or
commit id, score stamp; a date alone is not one), emphasis density, `--terms` hits. Python (AST): identical
functions with loc saved if joined, near duplicates, same-name drift by similarity, duplicated module
constants (action-plane groups labelled and listed last; `# >>>`/`# <<<` synced regions skipped), modules
with no reference found, entry scripts no test mentions, `--usage` launch counts. Hints, not verdicts.

Writes OUT/inventory.json (every list in full) + OUT/inventory.md; `--compare` adds the per-layer headline
delta. Deterministic for the same commits (no timestamps). Exit 2 when --root is not a git checkout.
"""

from __future__ import annotations

import argparse
import datetime
import json
import sys
import warnings
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "local-brain-work" / "scripts")]
from brain_hygiene import load_brain_doc
from inv_docs import ROLES, is_loud, load_terms, scan_docs, term_hits, undescribed
from inv_layers import build_layers, owner, reference_index
from inv_python import ENTRY_NAMES, scan_python

TOP, TOP_SHARED = 15, 5       # rows per layer per shortlist in inventory.md


def headline(layers, d: dict, py: dict, usage: bool, terms: list | None) -> dict:
    def mine(rows, name):
        return [r for r in rows if (r["layer"] if "layer" in r else owner(layers, r["sites"])) == name]

    per = {}
    for lay in layers:
        n = lay.name
        docs, mods, st = mine(d["docs"], n), mine(py["modules"], n), d["startup"][n]
        per[n] = {"shared": lay.shared, "head": lay.head, "files": len(lay.tracked), "visible_files": len(lay.visible),
                  "docs": len(docs), **d["words"][n],
                  **{f"startup_{r}_chars": st[r]["chars"] for r in ROLES}, "agents_md_chars": st["agents_md"]["chars"],
                  "docs_without_description": sum(map(undescribed, docs)),
                  "no_inbound_link": len(mine(d["no_inbound_link"], n)), "tree_reachable": len(mine(d["tree_reachable"], n)),
                  "dangling": len(mine(d["dangling"], n)), "repeated_text": len(mine(d["repeats"], n)),
                  "history_docs": sum(1 for x in docs if x["history"]), "emphasis_docs": sum(1 for x in docs if is_loud(x)),
                  "wording_pinned_docs": sum(1 for x in docs if x["pins"]),
                  "py_files": len(mods), "py_loc": sum(m["loc"] for m in mods),
                  **{k: len(mine(py[src], n)) for k, src in (
                      ("duplicate_functions", "exact"), ("near_duplicates", "near"), ("same_name_drift", "drift"),
                      ("duplicate_constants", "constants"), ("unreferenced_modules", "unreferenced"),
                      ("untested_scripts", "untested"))},
                  **({"zero_launch_helpers": len(mine(py["idle"], n))} if usage else {}),
                  **({"term_hits": len(mine(terms, n))} if terms is not None else {})}
    return {"own": layers[0].name, "layers": per}


def delta(old: dict, new: dict) -> list[tuple[str, int, int]]:
    """Per-layer int metrics both files carry, own layer first, shared layers matched by name."""
    out = []
    for name, cur in new["layers"].items():
        prev = (old.get("layers") or {}).get(name)
        if prev is not None:
            out += [(f"{name}.{k}", prev[k], v) for k, v in cur.items()
                    if isinstance(v, int) and not isinstance(v, bool) and isinstance(prev.get(k), int)]
    return out


def render(rep: dict, layers) -> str:
    h, d, py = rep["headline"], rep["docs"], rep["python"]
    order = [lay.name for lay in layers]
    out = ["# Brain hygiene inventory", "",
           "Hints for a judge, not verdicts. Own layer first; `shared` layers are owned elsewhere: propose, do not",
           "edit. Startup = source chars incl. frontmatter as the `startup-size` gate counts them (templated",
           "`rc:branch`/projection files render smaller); `principal` = AGENTS.md + agent + principal docs.",
           "Every list is complete in inventory.json.", ""]
    if rep.get("compare"):
        out += ["## Delta vs " + rep["compare"]["path"], "", "| metric | before | after | Δ |", "|---|--:|--:|--:|"]
        out += [f"| {k} | {a} | {b} | {b - a:+d} |" for k, a, b in rep["compare"]["delta"] if a != b] + [""]
    for name in order:
        v, st = h["layers"][name], d["startup"][name]
        out += [f"## {name} ({'shared' if v['shared'] else 'own layer'})", "", "| metric | value |", "|---|--:|"]
        out += [f"| {k} | {x} |" for k, x in v.items() if isinstance(x, int) and not isinstance(x, bool)]
        if any(st[r]["files"] for r in ROLES):
            out += ["", "| startup plane | files | words | chars | budget |", "|---|--:|--:|--:|--:|"]
            out += [f"| {r} | {st[r]['files']} | {st[r]['words']} | {st[r]['chars']} | {st[r]['budget'] or '—'}"
                    f"{' **over**' if st[r]['budget'] and st[r]['chars'] > st[r]['budget'] else ''} |"
                    for r in ROLES if st[r]["files"]]
            a = st["agents_md"]
            out.append(f"| AGENTS.md | 1 | | {a['chars']} | {a['budget']}{' **over**' if a['chars'] > a['budget'] else ''} |")
            out += [f"| {x['path']} | 1 | | {x['chars']} | {x['budget']} **over** |" for x in st["agent_docs_over"]]
        out.append("")
    out += [f"Note: {n}" for n in rep["notes"]]

    def section(title: str, rows: list, fmt) -> None:
        out.extend(["", f"## {title} ({len(rows)})", ""])
        for name in order:
            sel = [r for r in rows if (r["layer"] if "layer" in r else owner(layers, r["sites"])) == name]
            if not sel:
                continue
            cap = TOP_SHARED if h["layers"][name]["shared"] else TOP
            out.append(f"**{name}**{' · shared' if h['layers'][name]['shared'] else ''} ({len(sel)})")
            out.extend(fmt(r) for r in sel[:cap])
            if len(sel) > cap:
                out.append(f"- … {len(sel) - cap} more in inventory.json")
            out.append("")

    loc = lambda x: f"`{x['layer']}:{x['path']}`"
    sites = lambda g: ", ".join(f"`{s}`" for s in g["sites"][:4]) + (" …" if len(g["sites"]) > 4 else "")
    tags = lambda g: (" · cross-layer" if g["cross_layer"] else "") + (
        f" · {g['label']} · parity test {'found' if g['parity_test'] else 'none'}" if "label" in g else "")
    section("Duplicate functions (identical body, loc saved if joined)", py["exact"],
            lambda g: f"- {g['loc_saved']} loc · {g['stmts']} stmts{tags(g)}: {sites(g)}")
    if py["entry_identical"]:
        e = py["entry_identical"]
        out.append(f"Entry points ({', '.join(sorted(ENTRY_NAMES))}): {len(e)} identical groups, "
                   f"{sum(len(g['sites']) for g in e)} sites, {sum(g['loc_saved'] for g in e)} loc if joined (by design).")
    section("Near duplicates (same body, locals renamed)", py["near"],
            lambda g: f"- {g['loc_saved']} loc · {g['stmts']} stmts{tags(g)}: {sites(g)}")
    section("Same name, different body (drift, most similar first)", py["drift"],
            lambda g: f"- {g['similarity']} `{g['name']}` × {g['variants']} variants{tags(g)}: {sites(g)}")
    section("Duplicated module constants", py["constants"],
            lambda g: f"- ×{len(g['sites'])}{tags(g)}: {sites(g)} = `{g['value'][:70]}`")
    section("Repeated text (2+ files)", d["repeats"],
            lambda g: f"- {g['words']} words{tags(g)}: {sites(g)} — “{g['text']}”")
    pins = lambda x: f" · {x['pins']} wording pins" if x["pins"] else ""
    section("Heaviest docs", sorted(d["docs"], key=lambda x: (-x["words"], x["layer"], x["path"])),
            lambda x: f"- {x['words']} words {loc(x)}" + (f" · hard-loaded {','.join(x['roles'])}" if x["roles"] else "")
            + pins(x))
    section("Most pinned docs (test literals of 5+ words found verbatim: moving to intent is a test change)",
            sorted((x for x in d["docs"] if x["pins"]), key=lambda x: (-x["pins"], x["path"])),
            lambda x: f"- {x['pins']} pins {loc(x)} {x['words']} words")
    section("No inbound link (no description, not hard-loaded)", sorted(d["no_inbound_link"], key=lambda x: -x["words"]),
            lambda x: f"- {loc(x)} {x['words']} words")
    section("Tree-reachable only (has description:, no inbound link)", sorted(d["tree_reachable"], key=lambda x: -x["words"]),
            lambda x: f"- {loc(x)} {x['words']} words")
    section("Dangling references", d["dangling"], lambda x: f"- {loc(x)}:{x['line']} → `{x['target']}`")
    section("Docs without description:", sorted(filter(undescribed, d["docs"]), key=lambda x: -x["words"]),
            lambda x: f"- {loc(x)} {x['words']} words")
    section("History smells (history word, who/when stamp, run/commit id, score stamp)",
            sorted((x for x in d["docs"] if x["history"]), key=lambda x: -len(x["history"])),
            lambda x: f"- {loc(x)} {len(x['history'])}: " + "; ".join(
                f"L{s['line']} {s['kind']} “{s['match']}”" for s in x["history"][:3]))
    section("Emphasis density (ALL-CAPS imperatives per 1000 words)",
            sorted((x for x in d["docs"] if is_loud(x)), key=lambda x: -x["emphasis_per_1000"]),
            lambda x: f"- {loc(x)} {x['emphasis_per_1000']} ({x['emphasis']} in {x['words']} words)")
    if rep.get("terms") is not None:
        section("Term hits in run-visible text (--terms)", rep["terms"],
                lambda x: f"- {loc(x)}:{x['line']} `{x['term']}` — {x['text'][:100]}")
    use = lambda m: f" · launches {m['usage']['launches']}, customer runs {m['usage']['customer_runs']}" if "usage" in m else ""
    section("Modules with no reference found (not imported, path not mentioned)", py["unreferenced"],
            lambda m: f"- {loc(m)} {m['loc']} loc{use(m)}")
    section("Entry scripts no test mentions", py["untested"], lambda m: f"- {loc(m)} {m['loc']} loc{use(m)}")
    if "zero_launch_helpers" in h["layers"][order[0]]:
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
    p.add_argument("--compare", help="an older inventory.json: adds the per-layer headline delta")
    p.add_argument("--terms", help="file, one term per line (e.g. other tenants' names/ids): lists run-visible "
                                   "lines containing one, per layer; never fetched by the script")
    args = p.parse_args(argv)
    warnings.filterwarnings("ignore", category=SyntaxWarning)  # ast.parse of brain code: not our finding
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
    terms = term_hits(layers, load_terms(args.terms)) if args.terms else None
    rep = {"schema": 2, "root": str(layers[0].root), "notes": notes,
           "headline": headline(layers, d, py, bool(usage), terms), "docs": d, "python": py,
           **({"terms": terms} if terms is not None else {})}
    if args.compare:
        rep["compare"] = {"path": args.compare, "delta": delta(json.loads(Path(args.compare).read_text())["headline"],
                                                               rep["headline"])}
    out.mkdir(parents=True, exist_ok=True)
    (out / "inventory.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False, default=sorted) + "\n")
    (out / "inventory.md").write_text(render(rep, layers))
    print(out / "inventory.md", file=sys.stderr)
    if rep.get("compare"):
        print("\n".join(f"{k}: {a} -> {b} ({b - a:+d})" for k, a, b in rep["compare"]["delta"] if a != b) or "no change")
    return 0


if __name__ == "__main__":
    sys.exit(main())
