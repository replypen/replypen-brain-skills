"""Layers (the checkout's own + each `[mirrors]` checkout), git-tracked text and the reference index that
inv_docs/inv_python share. Part of inventory.py."""

from __future__ import annotations

import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "local-brain-work" / "scripts"))
import brain_paths
import brain_structure as bs

MAX_BYTES = 512 << 10         # skip bigger files (generated corpora, dumps)
TEXT_SUFFIXES = {".md", ".py", ".yaml", ".yml", ".toml", ".json", ".sh", ".txt", ".sql"}
GENERIC_NAMES = {"SKILL.md", "README.md", "INDEX.md", "AGENTS.md", "index.md", "__init__.py", "main.py"}
MOUNTS = ("/brain", "/tenant", "/mirrors", "/kb", "/skills")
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
    """The checkout's own layer first, then each declared mirror on disk (flagged shared)."""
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


def owner(layers: list[Layer], sites: list[str]) -> str:
    """The layer a multi-site group is listed under: the own layer when any site is in it."""
    names = {s.split(":", 1)[0] for s in sites}
    return next(lay.name for lay in layers if lay.name in names)
