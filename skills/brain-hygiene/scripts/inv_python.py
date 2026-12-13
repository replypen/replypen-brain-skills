"""Python side of inventory.py (AST): identical / near-duplicate functions with loc saved if joined,
same-name drift ranked by similarity, duplicated module constants, unreferenced modules, untested entry
scripts, `--usage` launch counts. Action-plane groups are labelled and listed last."""

from __future__ import annotations

import ast
import copy
import difflib
import hashlib
import re
from collections import defaultdict
from pathlib import Path

from inv_layers import Layer, is_test, suffixes

MIN_FUNC_STMTS = 5            # exact/near duplicate functions: at least this many statements
MIN_DRIFT_STMTS = 3           # same-name drift: ignore trivial functions
DRIFT_SIMILARITY = 0.6        # same-name drift: line similarity of the bodies (locals renamed)
MIN_CONST_CHARS = 12          # a duplicated module constant: literal source at least this long
ENTRY_NAMES = {"main", "action_main"}  # entry points: same name by convention, never drift
ACTION_LABEL = "action plane: self-contained by design"
GENERATED = re.compile(r"(?i)\bgenerated\b.{0,60}\bdo not (?:hand-)?edit\b|@generated")
HOST_ENTRY = re.compile(r"actions/[^/]+/(?:script|preflight|policy)\.py$")  # host-run by name (docs/actions.md)
SYNC_START, SYNC_END = re.compile(r"^\s*# >>> "), re.compile(r"^\s*# <<<")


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


def synced_lines(text: str) -> set[int]:
    """Line numbers inside `# >>> name` … `# <<<` regions: a generator's verbatim copy, not hand-written."""
    out, start = set(), None
    for i, line in enumerate(text.splitlines(), 1):
        if start is None and SYNC_START.match(line):
            start = i
        elif start is not None and SYNC_END.match(line):
            out |= set(range(start, i + 1))
            start = None
    return out


def action_dir(module: str) -> str | None:
    """`actions/<name>` for a module inside one action folder; None elsewhere and for a shared
    `actions/_<dir>/` (a brain that has one can join there)."""
    parts = module.split("/")
    return "/".join(parts[:2]) if parts[0] == "actions" and len(parts) > 2 and parts[1][:1] != "_" else None


def two_planes(a: dict, b: dict) -> bool:
    """`preflight*` vs `script*` in one action folder: the read-only check and the write, by design."""
    if not (d := action_dir(a["module"])) or d != action_dir(b["module"]):
        return False
    kinds = {Path(m).name.split(".")[0].split("_")[0] for m in (a["module"], b["module"])}
    return kinds == {"preflight", "script"}


def label(group: dict, members: list[dict], tests_text: str) -> dict:
    if all(action_dir(m["module"]) for m in members):
        group["label"] = ACTION_LABEL
        names = {m["name"].rsplit(".", 1)[-1] for m in members}
        group["parity_test"] = any(re.search(rf"\b{re.escape(n)}\b", tests_text) for n in names)
    return group


def drift_groups(fns: list[dict], tests_text: str) -> list[dict]:
    """Same top-level name in 2+ modules, bodies differ but stay similar (a copy that drifted)."""
    by = defaultdict(list)
    for f in fns:
        by[f["name"]].append(f)
    out = []
    for name, fs in sorted(by.items()):
        best, keep = 0.0, set()
        for i, a in enumerate(fs):
            for f in fs[i + 1:]:
                if a["exact"] == f["exact"] or a["module"] == f["module"] or two_planes(a, f):
                    continue
                ratio = difflib.SequenceMatcher(None, a["canon"].splitlines(), f["canon"].splitlines()).ratio()
                if ratio >= DRIFT_SIMILARITY:
                    keep |= {a["site"], f["site"]}
                    best = max(best, ratio)
        if keep:
            sel = [f for f in fs if f["site"] in keep]
            out.append(label({"name": name, "sites": sorted(keep), "variants": len({f["exact"] for f in sel}),
                              "similarity": round(best, 2), "stmts": max(f["stmts"] for f in sel),
                              "cross_layer": len({f["layer"] for f in sel}) > 1}, sel, tests_text))
    return sorted(out, key=lambda g: ("label" in g, -g["similarity"], g["sites"]))


def constants(tree: ast.Module, synced: set[int]):
    """Module-level `NAME = <literal or re.compile(literal)>` worth sharing, as (name, source)."""
    for node in tree.body:
        if not isinstance(node, (ast.Assign, ast.AnnAssign)) or node.lineno in synced or node.value is None:
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        if len(targets) != 1 or not isinstance(targets[0], ast.Name):
            continue
        value = node.value
        is_rx = isinstance(value, ast.Call) and ast.unparse(value.func) in {"re.compile", "compile"}
        try:
            ast.literal_eval(value.args[0] if is_rx and value.args else value)
        except (ValueError, TypeError, SyntaxError, IndexError):
            continue
        src = ast.unparse(value)
        if len(src) >= MIN_CONST_CHARS:
            yield targets[0].id, src


def scan_python(layers: list[Layer], refs: dict[str, set], usage: dict[str, dict]) -> dict:
    fns, modules, errors, consts = [], [], [], defaultdict(list)
    importers: dict[str, set] = defaultdict(set)  # module name component → importing non-test (layer, rel)
    tests_text = "\n".join(lay.text(p) for lay in layers for p in lay.tracked if p.endswith(".py") and is_test(p))
    for lay in layers:
        for rel in (p for p in lay.tracked if p.endswith(".py") and not p.startswith(".") and not is_test(p)):
            text = lay.text(rel)
            try:
                tree = ast.parse(text)
            except SyntaxError:
                errors.append(f"{lay.name}:{rel}")
                continue
            for node in ast.walk(tree):
                names = [c for a in node.names for c in a.name.split(".")] if isinstance(node, ast.Import) else \
                    (node.module or "").split(".") + [a.name for a in node.names] \
                    if isinstance(node, ast.ImportFrom) else []
                for n in names:
                    importers[n].add((lay.name, rel))
            generated = bool(GENERATED.search(text[:2048])) or rel[:-3] + ".src.py" in lay.tracked_set
            synced = synced_lines(text)
            row = {"layer": lay.name, "path": rel, "mount_path": f"{lay.mount}/{rel}", "visible": rel in lay.visible,
                   "loc": text.count("\n"), "entry": "__main__" in text, "generated": generated,
                   "synced_lines": len(synced), "functions": 0}
            # duplicates/drift: run-visible hand-written code only (a bundle repeats its sources by design)
            hand = row["visible"] and not generated
            for node in tree.body if hand else ():
                if node.lineno in synced:
                    continue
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
                                "top": top, "stmts": stmts, "loc": f.end_lineno - f.lineno + 1,
                                "exact": exact, "near": near, "canon": canon})
            for name, src in constants(tree, synced) if hand else ():
                consts[src].append({"site": f"{lay.name}:{rel}::{name}", "layer": lay.name, "module": rel,
                                    "name": name})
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
        out = []
        for fs in by.values():
            if len({(f["layer"], f["module"], f["name"]) for f in fs}) > 1:
                loc = max(f["loc"] for f in fs)
                out.append(label({"sites": sorted(f["site"] for f in fs), "stmts": max(f["stmts"] for f in fs),
                                  "loc_saved": loc * (len(fs) - 1), "cross_layer": len({f["layer"] for f in fs}) > 1,
                                  "variants": len({f["exact"] for f in fs}),
                                  "entry": all(f["name"].rsplit(".", 1)[-1] in ENTRY_NAMES for f in fs)}, fs, tests_text))
        return sorted(out, key=lambda g: ("label" in g, -g["loc_saved"], g["sites"]))

    big = lambda f: f["stmts"] >= MIN_FUNC_STMTS
    exact = grouped("exact", big)
    near = [g for g in grouped("near", big) if g["variants"] > 1 and not g["entry"]]
    drift = drift_groups([f for f in fns if f["top"] and f["stmts"] >= MIN_DRIFT_STMTS
                          and f["name"] not in ENTRY_NAMES and not f["name"].startswith(("__", "test_"))], tests_text)
    dup_consts = sorted((label({"value": src[:120], "sites": sorted(m["site"] for m in ms),
                                "cross_layer": len({m["layer"] for m in ms}) > 1}, ms, tests_text)
                         for src, ms in consts.items() if len({(m["layer"], m["module"]) for m in ms}) > 1),
                        key=lambda g: ("label" in g, -len(g["sites"]), g["sites"]))
    unref = [m for m in modules if m["visible"] and not m["imported"] and not m["mentioned"]
             and not m["path"].endswith("__init__.py") and not HOST_ENTRY.search(m["path"])]
    untested = [m for m in modules if m["entry"] and m["visible"] and not m["tested"]]
    rank = lambda m: (-(m.get("usage") or {}).get("launches", 0), -m["loc"], m["layer"], m["path"])
    idle = [m for m in modules if m["entry"] and m["visible"] and (m.get("usage") or {"launches": 1})["launches"] == 0]
    return {"modules": modules, "idle": sorted(idle, key=rank), "parse_errors": errors,
            "exact": [g for g in exact if not g["entry"]], "entry_identical": [g for g in exact if g["entry"]],
            "near": near, "drift": drift, "constants": dup_consts,
            "unreferenced": sorted(unref, key=rank), "untested": sorted(untested, key=rank)}
