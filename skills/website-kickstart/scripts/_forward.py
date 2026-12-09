"""website-kickstart moved to replypen/replypen-skills. These stubs keep the old commands working
(customers' self-service instructions run `uv run -q …/replypen-brain-skills/skills/website-kickstart/scripts/
kickstart_site.py …`) and add ReplyPen's fleet file (hosting accounts + credit lines) as `--fleet`.

The core runs from the replypen-skills checkout next to this kit (else ~/code/replypen/replypen-skills, cloned
when missing), fast-forwarded first so a stub run gets current code like the old `git pull` + run did.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FLEET = HERE.parent / "fleet.json"
REPO_URL = "https://github.com/replypen/replypen-skills.git"
SKILL = Path("skills/website-kickstart/scripts")


def core_checkout() -> Path:
    """The first existing checkout (fast-forwarded first: one from before the move lacks the skill), else a clone."""
    sibling = HERE.parents[3] / "replypen-skills"  # <kit>/skills/website-kickstart/scripts → <kit>/..
    target = Path.home() / "code/replypen/replypen-skills"
    stale = []
    for path in dict.fromkeys((sibling, target)):
        if (path / ".git").exists():
            refresh(path)
            if (path / SKILL).is_dir():
                return path
            stale.append(path)
    if stale:  # never clone over an existing checkout
        sys.exit(f"{stale[0]} has no {SKILL} even after a pull: update it (git -C {stale[0]} pull), then rerun")
    print(f"website-kickstart moved: cloning {REPO_URL} to {target}", file=sys.stderr)
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "clone", "-q", REPO_URL, str(target)], check=True)
    return target


def refresh(checkout: Path) -> None:
    """Best effort: a fast-forward only; local work, another branch or no network keeps what is there."""
    try:
        r = subprocess.run(["git", "-C", str(checkout), "pull", "--ff-only", "-q"], capture_output=True, text=True,
                           timeout=60)
    except (OSError, subprocess.TimeoutExpired) as err:
        print(f"note: could not update {checkout} ({err}); running it as is", file=sys.stderr)
        return
    if r.returncode:
        print(f"note: could not update {checkout} ({(r.stderr or r.stdout).strip()[:200]}); running it as is",
              file=sys.stderr)


def command(script: str, argv: list[str], checkout: Path) -> list[str]:
    uv = shutil.which("uv") or "uv"
    return [uv, "run", "-q", "--no-project", str(checkout / SKILL / script), "--fleet", str(FLEET), *argv]


def main(script: str) -> None:
    checkout = core_checkout()
    cmd = command(script, sys.argv[1:], checkout)
    os.execvp(cmd[0], cmd)
