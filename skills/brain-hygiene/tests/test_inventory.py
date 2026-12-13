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
        "playbooks/a.md": f"---\ndescription: bookings\nupdated: 2026-11-02\n---\n# A\n\n{PARA}\n\n"
                          "It used to send a PDF. Pages no longer shared are skipped.\n\n"
                          "Since 1/6/2026 the law requires consent.\n\n"
                          "An invented click path is a known miss (runs `91b0117d`,\n`d006cc40`).\n\n"
                          "Ask Acme camp nothing.\n\n```bash\nrp ask --since 2026-01-01 previously\n```\n",
        "notes/lonely.md": "---\ndescription: nobody links me\n---\nJust a note.\n",
        "notes/stub.md": "Nobody links me and I have no description.\n",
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
    py, docs, head = rep["python"], rep["docs"], rep["headline"]

    assert list(head["layers"]) == ["brain", "common"] and head["own"] == "brain"           # A: own first
    assert head["layers"]["common"]["shared"] is True
    assert head["layers"]["brain"]["run_visible_doc_words"] > 0
    md = (tmp_path / "out" / "inventory.md").read_text()
    assert md.index("## brain (own layer)") < md.index("## common (shared)")
    assert {"brain:skills/x/scripts/a.py::norm", "common:skills/shared/scripts/b.py::norm"} == \
        set(py["exact"][0]["sites"]) and py["exact"][0]["cross_layer"] and py["exact"][0]["loc_saved"] > 0
    assert [g["name"] for g in py["drift"]] == ["fmt_money"]

    unlinked = {f"{d['layer']}:{d['path']}" for d in docs["no_inbound_link"]}            # E
    reachable = {f"{d['layer']}:{d['path']}" for d in docs["tree_reachable"]}
    assert "brain:notes/lonely.md" in reachable and "brain:notes/stub.md" in unlinked
    assert "brain:schema.md" not in unlinked | reachable and "brain:AGENTS.md" not in unlinked | reachable
    agent = docs["startup"]["brain"]["agent"]                                              # B
    assert agent["chars"] > agent["words"] > 0 and agent["budget"] == 12000

    rep_text = [g for g in docs["repeats"] if g["cross_layer"]]
    assert rep_text and set(rep_text[0]["sites"]) == {"brain:playbooks/a.md", "common:docs/c.md"}

    smells = {(s["path"], s["kind"]) for s in docs["history_smells"]}                      # C
    assert smells == {("playbooks/a.md", "history-word"), ("playbooks/a.md", "run-id")}
    assert "## Duplicate functions" in md


def test_first_use_noise_and_misses(tmp_path):
    """Action plane, sync markers, entry points, two planes, constants, wording pins, --terms."""
    brain = make(tmp_path)
    rx = 'UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}")\n'
    synced = "# >>> frag: verbatim copy\n" + NORM.replace("norm", "frag") + "# <<< frag\n"
    validated = lambda extra: (f"\ndef _validated(p):\n    v = p.get('id')\n    if not v:\n        raise ValueError('id')\n"
                               f"    w = p.get('name')\n    {extra}\n    return v, w\n")
    amount = "\ndef _amount(row):\n    cents = int(row['cents'])\n    if cents < 0:\n        raise ValueError('neg')\n    euros = cents / 100\n    return round(euros, 2)\n"
    entry = "\ndef main():\n    a = 1\n    b = 2\n    c = a + b\n    print(c)\n    return 0\n"
    write(brain, {
        "actions/refund/preflight.py": "import re\n" + rx + amount + synced + validated("") + entry,
        "actions/pay/preflight.py": "import re\n" + rx + amount + synced + entry,
        "actions/refund/script.py": validated("v = str(v)"),
        "actions/tests/test_parity.py": "def test_amount():\n    assert '_amount'\n",
        "tests/test_wording.py": f"def test_pin():\n    assert {PARA[:60]!r} in open('playbooks/a.md').read()\n",
    })
    commit(brain)
    terms = tmp_path / "terms.txt"
    terms.write_text("# other tenants\nAcme Camp\n")
    assert run(brain, tmp_path / "out", "--terms", str(terms)).returncode == 0
    rep = json.loads((tmp_path / "out" / "inventory.json").read_text())
    py, docs = rep["python"], rep["docs"]

    action = [g for g in py["exact"] if "label" in g]                                      # D
    assert [g["sites"] for g in action] == [["brain:actions/pay/preflight.py::_amount",
                                             "brain:actions/refund/preflight.py::_amount"]]
    assert action[0]["parity_test"] and py["exact"][-1] is action[0]                        # listed last
    assert not [g for g in py["exact"] + py["near"] if "frag" in " ".join(g["sites"])]     # synced region
    assert [len(g["sites"]) for g in py["entry_identical"]] == [2]                          # main: summary only
    assert "_validated" not in {g["name"] for g in py["drift"]}                             # two planes
    assert [g["sites"] for g in py["constants"]] == [["brain:actions/pay/preflight.py::UUID_RE",
                                                       "brain:actions/refund/preflight.py::UUID_RE"]]

    pinned = {d["path"]: d["pins"] for d in docs["docs"] if d["pins"]}                     # F
    assert pinned == {"playbooks/a.md": 1}
    assert [(t["path"], t["term"]) for t in rep["terms"]] == [("playbooks/a.md", "Acme camp")]  # G
    assert rep["headline"]["layers"]["brain"]["term_hits"] == 1


def test_review_round_false_positives(tmp_path):
    """Mount links, symlink aliases, inline literals, host action entry points, AGENTS.md roles."""
    brain = make(tmp_path)
    write(tmp_path / "common", {"docs/live.md": "---\ndescription: live\n---\nLive.\n"})
    commit(tmp_path / "common")
    rule = "When the booking is {} you send the customer the standard reply with the exact amount and date."
    write(brain, {
        "playbooks/b.md": f"---\ndescription: b\n---\n# B\n\n{rule.format('`confirmed`')}\n\n"
                          "Open [live](/mirrors/common/docs/live.md).\n",
        "playbooks/c.md": f"---\ndescription: c\n---\n# C\n\n{rule.format('`cancelled`')}\n",
        "real/target.md": "---\ndescription: reached through an alias\n---\nTarget.\n",
        "actions/refund/manifest.yaml": "description: refund\n",
        "actions/refund/preflight.py": "import json\nprint(json.dumps({}))\n",
        "AGENTS.md": (brain / "AGENTS.md").read_text() + "| alias | `docs/alias.md` |\n| b | `playbooks/b.md` `playbooks/c.md` |\n",
    })
    (brain / "docs").mkdir()
    (brain / "docs" / "alias.md").symlink_to("../real/target.md")
    commit(brain)
    assert run(brain, tmp_path / "out").returncode == 0
    rep = json.loads((tmp_path / "out" / "inventory.json").read_text())
    docs, py = rep["docs"], rep["python"]
    assert not [x for x in docs["dangling"] if "live.md" in x["target"]]                       # S2
    assert "real/target.md" not in {x["path"] for x in docs["no_inbound_link"] + docs["tree_reachable"]}  # S3
    assert not [g for g in docs["repeats"] if "playbooks/b.md" in " ".join(g["sites"])]        # S4
    assert "actions/refund/preflight.py" not in {m["path"] for m in py["unreferenced"]}         # S5
    agents = next(x for x in docs["docs"] if x["layer"] == "brain" and x["path"] == "AGENTS.md")
    assert agents["roles"] == ["agent", "grounding"]                                            # S7


def test_compare_refuses_to_overwrite_baseline(tmp_path):
    brain = make(tmp_path)
    assert run(brain, tmp_path / "base").returncode == 0
    proc = run(brain, tmp_path / "base", "--compare", str(tmp_path / "base" / "inventory.json"))
    assert proc.returncode == 2 and "--out" in proc.stderr


def test_compare_prints_delta(tmp_path):
    brain = make(tmp_path)
    assert run(brain, tmp_path / "before").returncode == 0
    (brain / "notes" / "stub.md").unlink()
    commit(brain)
    proc = run(brain, tmp_path / "after", "--compare", str(tmp_path / "before" / "inventory.json"))
    assert proc.returncode == 0, proc.stderr
    before = json.loads((tmp_path / "before" / "inventory.json").read_text())["headline"]["layers"]["brain"]
    n = before["no_inbound_link"]
    assert f"brain.no_inbound_link: {n} -> {n - 1} (-1)" in proc.stdout
    assert f"| brain.no_inbound_link | {n} | {n - 1} | -1 |" in (tmp_path / "after" / "inventory.md").read_text()
    assert "common." not in proc.stdout                                                     # shared unchanged


def test_not_a_git_checkout(tmp_path):
    proc = run(tmp_path, tmp_path / "out")
    assert proc.returncode == 2
    assert "not a git checkout" in proc.stderr
