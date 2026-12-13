"""inventory.py on a tiny synthetic brain + shared mirror (git repos in tmp_path)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "inventory.py"
PARA = "Check the booking record before you answer and quote the exact status the registry returns today."
NORM = '''
def norm(value):
    """Shared helper, copied."""
    text = str(value or "").strip()
    if not text:
        return None
    parts = text.split()
    joined = " ".join(parts)
    return joined.lower()
'''


def write(root: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")


def commit(root: Path) -> None:
    git = ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
    if not (root / ".git").exists():
        subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-qm", "x", "--allow-empty"], check=True)


def money(extra: str) -> str:
    return f'''
def fmt_money(cents):
    euros = cents / 100
    sign = "-" if euros < 0 else ""
    {extra}
    return f"{{sign}}EUR {{abs(euros):.2f}}"
'''


def make(tmp: Path) -> Path:
    brain, common = tmp / "brain", tmp / "common"
    write(common, {
        "skills/shared/SKILL.md": "---\ndescription: shared helpers\n---\nRun `skills/shared/scripts/b.py`.\n",
        "skills/shared/scripts/b.py": NORM,
        "docs/c.md": f"---\ndescription: c\n---\n# C\n\n{PARA}\n",
    })
    commit(common)
    write(brain, {
        ".replypen.toml": 'project = "demo"\n\n[mirrors]\ncommon = "../common"\n',
        "AGENTS.md": "# Demo\n\n| Symptom | Open |\n|---|---|\n| booking | `playbooks/a.md` |\n| money | `skills/x/SKILL.md` |\n",
        "schema.md": "---\ninclude_in: [agent]\ndescription: schema map\n---\nTable bookings has id, status and created_at columns.\n",
        "playbooks/a.md": f"---\ndescription: bookings\n---\n# A\n\n{PARA}\n\nThe registry used to send a PDF.\n",
        "notes/lonely.md": "---\ndescription: nobody links me\n---\nJust a note.\n",
        "skills/x/SKILL.md": "---\ndescription: x\n---\nRun `skills/x/scripts/a.py` or `skills/x/scripts/m.py`.\n",
        "skills/x/scripts/a.py": NORM + money("") + "\nif __name__ == '__main__':\n    print(norm('A'))\n",
        "skills/x/scripts/m.py": money("euros = round(euros, 2)") + "\nif __name__ == '__main__':\n    print(fmt_money(1))\n",
        "tests/test_a.py": "import a\n",
    })
    commit(brain)
    return brain


def run(brain: Path, out: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), "--root", str(brain), "--out", str(out), *extra],
                          check=False, capture_output=True, text=True)


def test_inventory_findings(tmp_path):
    brain = make(tmp_path)
    proc = run(brain, tmp_path / "out")
    assert proc.returncode == 0, proc.stderr
    rep = json.loads((tmp_path / "out" / "inventory.json").read_text())
    py, docs = rep["python"], rep["docs"]

    assert rep["headline"]["layers"]["common"]["shared"] is True
    assert {"brain:skills/x/scripts/a.py::norm", "common:skills/shared/scripts/b.py::norm"} == \
        set(py["exact"][0]["sites"]) and py["exact"][0]["cross_layer"]
    assert [g["name"] for g in py["drift"]] == ["fmt_money"]

    orphans = {f"{d['layer']}:{d['path']}" for d in docs["orphans"]}
    assert "brain:notes/lonely.md" in orphans
    assert "brain:schema.md" not in orphans and "brain:AGENTS.md" not in orphans  # hard-loaded
    assert rep["headline"]["startup_words_agent"] > 0

    rep_text = [g for g in docs["repeats"] if g["cross_layer"]]
    assert rep_text and set(rep_text[0]["sites"]) == {"brain:playbooks/a.md", "common:docs/c.md"}

    smells = {d["path"]: [s["kind"] for s in d["history"]] for d in docs["docs"] if d["history"]}
    assert smells == {"playbooks/a.md": ["history-word"]}
    assert "## Duplicate functions" in (tmp_path / "out" / "inventory.md").read_text()


def test_compare_prints_delta(tmp_path):
    brain = make(tmp_path)
    assert run(brain, tmp_path / "before").returncode == 0
    (brain / "notes" / "lonely.md").unlink()
    commit(brain)
    proc = run(brain, tmp_path / "after", "--compare", str(tmp_path / "before" / "inventory.json"))
    assert proc.returncode == 0, proc.stderr
    before = json.loads((tmp_path / "before" / "inventory.json").read_text())["headline"]["orphans"]
    assert f"orphans: {before} -> {before - 1} (-1)" in proc.stdout
    assert f"| orphans | {before} | {before - 1} | -1 |" in (tmp_path / "after" / "inventory.md").read_text()


def test_not_a_git_checkout(tmp_path):
    proc = run(tmp_path, tmp_path / "out")
    assert proc.returncode == 2
    assert "not a git checkout" in proc.stderr
