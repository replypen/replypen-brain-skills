from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
SYNC = SCRIPTS.parents[1] / "brain-git-sync" / "scripts" / "brain_git_sync.py"
sys.path.insert(0, str(SCRIPTS))
import brain_hygiene  # noqa: E402

# The 2026-09-25 DentAI failure shape: an unresolved merge committed into a published SKILL.md.
LAPTOP = "/Users/" + "pj"  # built at runtime, like the markers below
# Markers built at runtime so this fixture never trips the whole-tree conflict scan itself.
CONFLICTED_SKILL = f"""---
name: scheduling
description: Plan appointments.
---
{"<" * 7} HEAD
Boek maximaal 3 momenten.
{"=" * 7}
Boek maximaal 5 momenten.
{">" * 7} origin/main
"""

FIXTURES = {
    "conflict": {"skills/scheduling/SKILL.md": CONFLICTED_SKILL},
    "placeholder": {"playbooks/a.md": "Bel {{ contact_phone }} of {{ nope }}.\n",
                    "projection.yaml": "placeholders:\n  contact_phone: { type: string }\n"
                                       "templated_globs:\n  - \"playbooks/**/*.md\"\n"},
    "abs-path": {"skills/x/SKILL.md": f"Run {LAPTOP}/code/x.py first.\n"},
    "links": {"AGENTS.md": "See [gone](playbooks/missing.md).\n"},
    "em-dash": {"actions/refund/manifest.yaml": "id: refund\ndescription: Refund\n"
                                                "display_name: \"Terugbetaling — snel\"\n"},
    "mermaid": {"skills/x/SKILL.md": "```mermaid\ngraph TD\n  A-->>>((B\n```\n"},
    "description": {"skills/cases/x.md": f"---\nname: x\ndescription: \"{'w' * 1025}\"\n---\nBody.\n"},
    # kampkompas-staff knowledge/, 2026-09: an editing transcript's closing tags left in the doc.
    "tool-markup": {"knowledge/criteria.md": "Criteria.\n</content>\n</invoke>\n"},
}


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True,
                          text=True).stdout.strip()


def make_brain(root: Path, files: dict[str, str]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "t@example.com")
    git(root, "config", "user.name", "Test")
    for rel, text in {"AGENTS.md": "# Router\n", "skills/.keep": "", **files}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, "utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "fixture")
    return root


def rules(root: Path, files: list[str] | None = None) -> set[str]:
    return {f.message.split(":", 1)[0] for f in brain_hygiene.check(root, files)
            if f.severity != "NOTICE"}


def test_clean_brain_passes(tmp_path: Path) -> None:
    root = make_brain(tmp_path, {
        "playbooks/a.md": "Placeholder docs use `{{ key }}` in code. See [router](../AGENTS.md).\n",
        "docs/flow.md": "Tom — plain prose may use em dashes.\n",
        "_internal/notes.md": f"{LAPTOP}/code and {{{{ nope }}}} are maintainer-only.\n",
    })
    assert rules(root) == set()


@pytest.mark.parametrize("rule", sorted(FIXTURES))
def test_each_failure_is_rejected(tmp_path: Path, rule: str) -> None:
    if rule == "mermaid" and not os.environ.get("RP_TEST_MERMAID"):
        # A ~16 s mermaid-cli cold start; the release gate sets it. The fast lane keeps the message contract
        # in test_mermaid_renderer_failure_names_the_install_command.
        pytest.skip("RP_TEST_MERMAID=1 renders a real diagram")
    root = make_brain(tmp_path, FIXTURES[rule])
    findings = brain_hygiene.check(root)
    if rule == "mermaid" and brain_hygiene._mermaid_renderer() is None:
        assert any("mermaid: skipped" in f.message for f in findings)
        pytest.skip("no mermaid renderer on PATH")
    if rule == "mermaid" and any("renderer failed" in f.message for f in findings):
        pytest.skip("mermaid renderer cannot start here")
    assert rule in rules(root)


def test_action_readme_fails_unless_run_hidden(tmp_path: Path) -> None:
    root = make_brain(tmp_path, {
        "actions/refund/manifest.yaml": "id: refund\ndescription: Refund.\n",
        "actions/refund/README.md": "# refund\n",
        "actions/refund/PLAYBOOK.md": "---\ndescription: d\n---\nrules\n",
        "actions/README.md": "# registry\n",
    })
    assert [f.path for f in brain_hygiene.check(root) if f.message.startswith("action-readme")] == \
        ["actions/refund/README.md"]
    (root / ".replypenignore").write_text("actions/*/README.md\n")
    git(root, "add", "-A")
    assert "action-readme" not in rules(root)


def test_action_size_notices_without_blocking(tmp_path: Path) -> None:
    pytest.importorskip("yaml")
    manifest = (f"id: refund\ndescription: >-\n  {'word ' * 200}\nparams:\n  - name: invoice\n"
                f"    type: string\n    description: {'x ' * 200}\n  - name: amount\n    type: number\n"
                "    description: Amount in euro.\n")
    root = make_brain(tmp_path, {"actions/refund/manifest.yaml": manifest})
    notices = [f.message for f in brain_hygiene.check(root) if f.severity == "NOTICE"
               and f.message.startswith("action-size")]
    assert len(notices) == 2 and "`invoice`" in notices[1]
    assert rules(root) == set()


def test_startup_size_judges_the_hard_loaded_set(tmp_path: Path) -> None:
    """AGENTS.md + agent-tagged docs are pasted into every run: per-file and whole-set NOTICEs; grounding-only,
    run-hidden and untouched sets stay silent."""
    tagged = lambda roles, n: f"---\ndescription: d\ninclude_in: [{roles}]\n---\n" + "x" * n
    root = make_brain(tmp_path, {
        "AGENTS.md": "# Router\n" + "r" * 9000,
        "playbooks/rules.md": tagged("agent", 4500),
        "skills/records/schema.md": tagged("grounding", 9000),
        "_internal/old.md": tagged("agent", 9000),
        ".replypenignore": "_internal/\n",
        "skills/other.md": "---\ndescription: d\n---\nbody\n",
        "playbooks/chat.md": "---\ndescription: d\ninclude_in: [agent]\nsurfaces: [chat]\n---\n" + "c" * 3000,
        "playbooks/chat2.md": "---\ndescription: d\ninclude_in:\n  - agent\nsurfaces:\n  - chat\n---\n" + "c" * 3000,
    })
    notices = lambda files=None: [(f.path, f.message) for f in brain_hygiene.check(root, files, mermaid=False)
                                  if f.message.startswith("startup-size")]
    found = notices()
    assert [p for p, _ in found] == ["AGENTS.md", "playbooks/rules.md", "AGENTS.md"]
    assert "hard-loaded set is" in found[2][1]
    assert not any(s in found[2][1] for s in ("schema.md", "_internal", "chat.md", "chat2.md"))  # surface-limited: per file only
    assert notices(["skills/other.md"]) == []  # a change outside the set is not judged
    assert len(notices(["playbooks/rules.md"])) == 3
    assert rules(root) == set()


def test_code_is_not_a_link_and_not_markup(tmp_path: Path) -> None:
    """A `[title](url)` example in backticks or a fence is prose about links, not a link; leaked tags
    quoted as code are documentation, and run-hidden paths are never judged for them."""
    root = make_brain(tmp_path, {
        "skills/records/links.md": "Write `[title](record_url)` and `![alt](/brain/x/<id>.png)`.\n"
                                   "Quote `</invoke>` when explaining it.\n"
                                   "```md\n[gone](missing.md)\n<parameter name=\"x\">\n```\n",
        "_internal/transcript.md": "</content>\n</invoke>\n",
    })
    assert rules(root) == set()


def test_mismatched_backticks_leave_a_rendered_link(tmp_path: Path) -> None:
    """CommonMark: a 2-backtick run closes only on another 2-backtick run, so this link renders."""
    root = make_brain(tmp_path, {"skills/records/links.md": "``[bad](missing.md)`\n"})
    assert rules(root) == {"links"}


def test_indented_code_is_code_but_wrapped_spans_are_prose(tmp_path: Path) -> None:
    """Tags quoted in a 4-space code block are documentation; indentation under a list item is item
    text. Code spans are single-line: one that wraps a line is judged as prose on purpose (rare, and a
    multi-line match would swallow headings and list items between two unrelated backticks)."""
    root = make_brain(tmp_path, {
        "skills/x/doc.md": "Example:\n\n    </invoke>\n    <parameter name=\"a\">\n",
        "skills/y/doc.md": "- step\n\n    </invoke>\n",
        "skills/z/doc.md": "Quote `the\n</content> tag` across a wrap.\n",
    })
    found = [(f.path, f.message.split(":", 1)[0]) for f in brain_hygiene.check(root)
             if f.severity != "NOTICE"]
    assert found == [("skills/y/doc.md", "tool-markup"), ("skills/z/doc.md", "tool-markup")]


@pytest.mark.parametrize("text, rule", [
    ("`start\n# [bad](missing.md)\nend`\n", "links"),
    ("- `start\n- </invoke>\n- end`\n", "tool-markup"),
])
def test_backticks_on_other_lines_do_not_hide_blocks(tmp_path: Path, text: str, rule: str) -> None:
    """Sol round 2: a backtick on one line and another two lines down are not one code span."""
    root = make_brain(tmp_path, {"skills/x/doc.md": text})
    assert rule in rules(root)


def test_mermaid_renderer_failure_names_the_install_command() -> None:
    detail = "Error: Could not find chrome-headless-shell (ver. 155.0.8059.79). This can occur if either"
    assert brain_hygiene._mermaid_fix(detail) == (
        "; fix: `pnpm dlx @puppeteer/browsers install chrome-headless-shell@155.0.8059.79 "
        "--path ~/.cache/puppeteer`")
    assert brain_hygiene._mermaid_fix("exit 1") == ""


def test_changed_scope_keeps_conflicts_whole_tree(tmp_path: Path) -> None:
    root = make_brain(tmp_path, {**FIXTURES["abs-path"], **FIXTURES["conflict"]})
    assert rules(root, files=[]) == {"conflict"}


def test_git_sync_refuses_to_push_conflict_markers(tmp_path: Path) -> None:
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    brain = make_brain(tmp_path / "brain", {})
    git(brain, "remote", "add", "origin", str(origin))
    git(brain, "push", "-q", "origin", "main")
    before = git(origin, "rev-parse", "main")
    (brain / "skills" / "scheduling").mkdir(parents=True)
    (brain / "skills" / "scheduling" / "SKILL.md").write_text(CONFLICTED_SKILL, "utf-8")
    git(brain, "add", "-A")

    run = subprocess.run([sys.executable, str(SYNC), "--repo", str(brain),
                          "--commit-message", "scheduling: merge"],
                         capture_output=True, text=True)

    assert run.returncode == 2, run.stderr
    assert "brain hygiene gate failed" in run.stderr
    assert "skills/scheduling/SKILL.md:5: hygiene: conflict" in run.stderr
    assert git(origin, "rev-parse", "main") == before


def test_staged_mode_judges_only_the_index(tmp_path: Path) -> None:
    """What the managed pre-commit hook runs: a staged bad file fails, an unstaged one is ignored."""
    root = make_brain(tmp_path, {})
    (root / "a.md").write_text(f"Run {LAPTOP}/x first.\n", "utf-8")
    (root / "b.md").write_text(f"Run {LAPTOP}/y first.\n", "utf-8")
    git(root, "add", "a.md")
    run = subprocess.run([sys.executable, str(SCRIPTS / "brain_hygiene.py"), "--staged",
                          "--root", str(root)], capture_output=True, text=True)
    assert run.returncode == 1
    assert "a.md:1: hygiene: abs-path" in run.stdout and "b.md" not in run.stdout




# --- the git gates: committed/pushed bytes, regressions only ----------------------------------------

KIT = SCRIPTS.parents[2]


def hooked(root: Path, origin: Path | None = None) -> Path:
    """Install the managed wrappers this kit writes (pointing at this checkout) and optionally a bare
    origin; the brain carries a dead-link-free router, one skill and a playbook."""
    for name in ("pre-commit", "pre-push"):
        body = subprocess.run(["bash", str(KIT / "install.sh"), "--print-hook", name], check=True,
                              capture_output=True, text=True, env={**os.environ, "RC_BRAIN_KIT": str(KIT)}).stdout
        hook = Path(git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")) / "hooks" / name
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.write_text(body)
        hook.chmod(0o755)
    if origin:
        git(origin.parent, "init", "-q", "--bare", "-b", "main", str(origin))
        git(root, "remote", "add", "origin", str(origin))
        git(root, "push", "-q", "--no-verify", "origin", "main")
        git(root, "fetch", "-q", "origin")
    return root


def gate_brain(tmp_path: Path, files: dict[str, str] | None = None) -> Path:
    return make_brain(tmp_path / "brain", {
        "AGENTS.md": "# Router\nSee [b](playbooks/b.md).\n",
        "skills/a/SKILL.md": "---\nname: a\ndescription: Use for a.\n---\nSee [b](../../playbooks/b.md).\n",
        "playbooks/b.md": "# B\n", **(files or {})})


def commit(root: Path, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    """Hook output arrives on stderr (git forwards it there): merged into .stdout."""
    return subprocess.run(["git", "-C", str(root), "commit", "-q", "-m", "x", *args], stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True,
                          env={**os.environ, "RP_KIT_AUTOUPDATE": "0", **(env or {})})


def push(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), "push", "-q", "origin", *args], stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True)


def test_commit_gate_judges_the_index_bytes_not_the_worktree(tmp_path: Path) -> None:
    """Partial staging both ways, `commit -a` and `commit <path>` (git's temp index), a spaced name."""
    root = hooked(gate_brain(tmp_path))
    b = root / "playbooks/b.md"
    b.write_text(f"# B\nRun {LAPTOP}/x\n", "utf-8")  # dirty worktree, nothing staged from it
    (root / "playbooks/c.md").write_text("# C\n", "utf-8")
    git(root, "add", "playbooks/c.md")
    assert commit(root).returncode == 0
    git(root, "add", "playbooks/b.md")
    b.write_text("# B\n", "utf-8")  # the bad line is staged, the worktree is clean again
    run = commit(root)
    assert run.returncode == 1 and "playbooks/b.md:2: hygiene: abs-path" in run.stdout, run.stdout
    git(root, "reset", "-q")
    b.write_text(f"# B\nRun {LAPTOP}/x\n", "utf-8")
    assert commit(root, "-a").returncode == 1
    assert commit(root, "playbooks/b.md").returncode == 1
    b.write_text("# B\n", "utf-8")
    (root / "playbooks/with space.md").write_text(f"see {LAPTOP}/z\n", "utf-8")
    git(root, "add", "-A")
    run = commit(root)
    assert run.returncode == 1 and "playbooks/with space.md:1: hygiene: abs-path" in run.stdout


def test_commit_gate_runs_lint_fails_and_ignores_legacy_debt(tmp_path: Path) -> None:
    root = gate_brain(tmp_path, {"stray.py": "print(1)\n", "skills/cases/legacy.md": "x" * 7000})
    hooked(root)
    (root / "stray.py").write_text("print(2)\n", "utf-8")  # touched legacy debt: still not a regression
    (root / "skills/cases/legacy.md").write_text("x" * 7100, "utf-8")
    git(root, "add", "-A")
    assert commit(root).returncode == 0
    (root / "new.py").write_text("print(3)\n", "utf-8")
    git(root, "add", "-A")
    run = commit(root)
    assert run.returncode == 1 and "new.py: lint: script-outside-skills" in run.stdout
    assert "stray.py" not in run.stdout and "legacy.md" not in run.stdout


def test_commit_gate_projection_edit_orphans_a_placeholder_in_an_untouched_doc(tmp_path: Path) -> None:
    root = gate_brain(tmp_path, {"projection.yaml": "placeholders:\n  phone: { type: string }\n",
                                 "playbooks/b.md": "# B\nBel {{ phone }}.\n"})
    (root / "projection.yaml").write_text("placeholders:\n  tel: { type: string }\n", "utf-8")
    git(root, "add", "-A")
    findings = brain_hygiene.gate(root, "HEAD")
    assert [f.render() for f in findings if f.severity != "NOTICE"] == [
        "playbooks/b.md:2: hygiene: placeholder: {{ phone }} is not declared in projection.yaml placeholders"]


def test_commit_gate_in_a_linked_worktree(tmp_path: Path) -> None:
    """Git exports GIT_DIR there; the hooks dir is shared, so the wrapper covers every worktree."""
    root = hooked(gate_brain(tmp_path))
    wt = tmp_path / "wt"
    git(root, "worktree", "add", "-q", "-b", "side", str(wt))
    (wt / "playbooks/b.md").write_text(f"# B\n{LAPTOP}/x\n", "utf-8")
    git(wt, "add", "-A")
    run = commit(wt)
    assert run.returncode == 1 and "playbooks/b.md:2: hygiene: abs-path" in run.stdout, run.stdout
    git(wt, "reset", "-q", "--hard")
    (wt / "playbooks/c.md").write_text("# C\n", "utf-8")
    git(wt, "add", "-A")
    assert commit(wt).returncode == 0
    assert git(root, "status", "--porcelain") == ""  # the main checkout's index and tree untouched


def test_push_gate_blocks_cross_file_regressions_never_debt(tmp_path: Path) -> None:
    root = gate_brain(tmp_path, {"playbooks/old.md": "See [gone](gone.md).\n"})  # legacy dead link
    hooked(root, tmp_path / "origin.git")
    git(root, "rm", "-q", "playbooks/b.md")  # strands links in two untouched files
    assert commit(root, "--no-verify").returncode == 0
    run = push(root, "main")
    assert run.returncode != 0, run.stdout
    assert "AGENTS.md:2: hygiene: links" in run.stdout and "skills/a/SKILL.md:5: hygiene: links" in run.stdout
    assert "old.md" not in run.stdout
    git(root, "reset", "-q", "--hard", "HEAD~1")
    (root / "notes.md").write_text("plain\n", "utf-8")
    git(root, "add", "-A")
    assert commit(root).returncode == 0
    assert push(root, "main").returncode == 0, "legacy dead link must not block"


def test_push_gate_judges_the_pushed_commit_per_ref(tmp_path: Path) -> None:
    """New branch → base origin/main; the worktree's dirt is not judged; HEAD:ref pushes count."""
    root = hooked(gate_brain(tmp_path), tmp_path / "origin.git")
    git(root, "checkout", "-q", "-b", "dev/x")
    (root / "playbooks/b.md").write_text(f"# B\n{LAPTOP}/x\n", "utf-8")
    git(root, "add", "-A")
    assert commit(root, "--no-verify").returncode == 0
    run = push(root, "HEAD:refs/heads/dev/x")
    assert run.returncode != 0 and "dev/x vs origin/main" in run.stdout, run.stdout
    git(root, "checkout", "-q", "main")
    (root / "AGENTS.md").write_text(f"{'<' * 7} HEAD\n", "utf-8")  # uncommitted: not what is pushed
    (root / "notes.md").write_text("ok\n", "utf-8")
    git(root, "add", "notes.md")
    assert commit(root).returncode == 0
    assert push(root, "main").returncode == 0


def test_push_gate_reachability_skips_run_hidden_files(tmp_path: Path) -> None:
    """pro-backup 2026-11-02: a new `_internal/triage/cases/*.md` is run-hidden, so never routed to."""
    root = gate_brain(tmp_path)
    (root / "_internal/triage/cases").mkdir(parents=True)
    (root / "_internal/triage/cases/x.md").write_text("case\n", "utf-8")
    (root / "playbooks/orphan.md").write_text("orphan\n", "utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "cases")
    found = [f.render() for f in brain_hygiene.gate(root, "HEAD~1", "HEAD", cross_file=True)
             if "reachability" in f.message]
    assert found == ["playbooks/orphan.md: hygiene: reachability: routed file is not reachable from the project "
                     "router (AGENTS.md)"]


def test_baseline_keeps_identity_digits_and_follows_renames(tmp_path: Path) -> None:
    """Review S1: `missing1.md` already dead must not mask a newly dead `missing2.md`. S2: renaming an
    unchanged doc with legacy tool markup is not new markup; measurements still don't count."""
    root = gate_brain(tmp_path, {"playbooks/two.md": "[a](missing1.md) [b](missing2.md)\n",
                                 "playbooks/missing2.md": "x\n",
                                 "knowledge/legacy.md": "Criteria.\n</content>\n"})
    git(root, "rm", "-q", "playbooks/missing2.md")
    git(root, "mv", "knowledge/legacy.md", "knowledge/moved.md")
    git(root, "commit", "-qm", "rm")
    found = [f.render() for f in brain_hygiene.gate(root, "HEAD~1", "HEAD", cross_file=True) if f.severity != "NOTICE"]
    assert found == ["playbooks/two.md:1: hygiene: links: link target does not resolve to a tracked path: missing2.md"]
    assert brain_hygiene._key(bs_finding("links: missing1KB.md")) != brain_hygiene._key(bs_finding("links: missing2KB.md"))
    assert brain_hygiene._key(bs_finding("doc-size: 7.1 KB over 6000 bytes")) == \
        brain_hygiene._key(bs_finding("doc-size: 9.4 KB over 6000 bytes"))


def bs_finding(message: str):
    return brain_hygiene.bs.Finding("lint", message, path="a.md")


def test_pushed_refs_skip_deletes_tags_and_no_ops(tmp_path: Path) -> None:
    root = gate_brain(tmp_path)
    head, zero = git(root, "rev-parse", "HEAD"), "0" * 40
    unknown = "1" * 40  # a remote tip this clone never fetched
    assert brain_hygiene._pushed(root, [
        f"refs/heads/main {zero} refs/heads/old {head}",  # delete
        f"refs/tags/v1 {head} refs/tags/v1 {zero}",  # tag
        f"refs/heads/main {head} refs/heads/main {head}",  # no-op
        f"HEAD {head} refs/heads/main {unknown}",
        f"refs/heads/x {head} refs/heads/x {zero}",
    ]) == [("main", head, "origin/main"), ("x", head, "origin/main")]


def test_hook_wrapper_fails_open_without_a_python_311(tmp_path: Path) -> None:
    root = hooked(gate_brain(tmp_path))
    (root / "playbooks/b.md").write_text(f"# B\n{LAPTOP}/x\n", "utf-8")
    git(root, "add", "-A")
    bare = tmp_path / "bin"
    bare.mkdir()
    for tool in ("git", "sh", "env", "cat", "basename", "dirname", "sed", "uname"):
        if found := shutil.which(tool):
            (bare / tool).symlink_to(found)
    run = commit(root, env={"PATH": str(bare)})
    assert run.returncode == 0 and "commit not checked" in run.stdout, run.stdout

# --- doc-spill (6000-byte bash cliff, regression-only NOTICE) -------------------------------------

def _staged_spill(tmp_path: Path, before: dict[str, str], after: dict[str, str]) -> subprocess.CompletedProcess:
    root = make_brain(tmp_path, before)
    for rel, text in after.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, "utf-8")
    git(root, "add", "-A")
    return subprocess.run([sys.executable, str(SCRIPTS / "brain_hygiene.py"), "--staged",
                           "--root", str(root)], capture_output=True, text=True)


def test_doc_spill_fails_a_new_crossing_on_the_whole_file(tmp_path: Path) -> None:
    """`cat` prints the frontmatter too: a 5980-byte body behind a 40-byte header already spills."""
    fm = "---\ndescription: Open for refunds.\n---\n"
    run = _staged_spill(tmp_path, {"skills/cases/a.md": fm + "x" * 5900},
                        {"skills/cases/a.md": fm + "x" * 5980, "skills/cases/b.md": "y" * 6001})
    assert run.returncode == 1, run.stdout
    assert "skills/cases/a.md: hygiene: doc-spill: 5939→6019 bytes" in run.stdout
    assert "skills/cases/b.md: hygiene: doc-spill: new→6001 bytes" in run.stdout
    assert "split into a lean core + detail file linked by an \"Open X for Y\" line" in run.stdout
    assert "NOTICE" not in run.stdout


def test_doc_spill_silent_when_already_over_tagged_or_exempt(tmp_path: Path) -> None:
    tagged = "---\ninclude_in: [agent]\n---\n"
    run = _staged_spill(tmp_path, {"skills/cases/big.md": "x" * 7000},
                        {"skills/cases/big.md": "x" * 9000,
                         "skills/cases/tagged.md": tagged + "x" * 7000,
                         "knowledge/hc/a.md": "---\nsource_url: https://x/a\n---\n" + "x" * 7000,
                         "knowledge/hc/v.md": "---\nvideo_url: https://y/v\n---\n" + "x" * 7000,
                         "docs/long.md": "x" * 7000, "journal/2026-10.md": "x" * 7000,
                         "AGENTS.md": "x" * 7000})
    assert "doc-spill" not in run.stdout  # the commit-time lint may still FAIL these bare fixtures


def test_doc_spill_measures_what_the_publish_lint_measures(tmp_path: Path) -> None:
    """One measure with lint `doc-size`: a templated doc at its longest render (5900 raw bytes, a long
    default fills it past 6000), and a `[triage]` tag a tenant overlay's triage never reads."""
    projection = ("placeholders:\n  name: { type: string, default: \"" + "n" * 300 + "\" }\n"
                  "  sig:\n    type: string\n    default: '" + "s" * 300 + "'\n")
    root = make_brain(tmp_path / "brain", {"projection.yaml": projection, "skills/cases/a.md": "x" * 10})
    (root / "skills/cases/a.md").write_text("x" * 5880 + "{{ name }}{{ sig }}", "utf-8")
    git(root, "add", "-A")
    spills = [f.message for f in brain_hygiene.check(root, None, "HEAD") if f.message.startswith("doc-spill")]
    assert spills == ["doc-spill: 10→6480 bytes; a bash read past 6000 shows only a 2000+1000-char preview: "
                      "split into a lean core + detail file linked by an \"Open X for Y\" line"]

    tenant = make_brain(tmp_path / "tenant", {".replypen.toml": "project = \"p\"\ntenant = \"t\"\n"})
    (tenant / "skills/cases").mkdir(parents=True)
    (tenant / "skills/cases/rule.md").write_text("---\ninclude_in: [triage]\n---\n" + "x" * 6000, "utf-8")
    (tenant / "skills/cases/agent.md").write_text("---\ninclude_in: [agent]\n---\n" + "x" * 6000, "utf-8")
    git(tenant, "add", "-A")
    assert [f.path for f in brain_hygiene.check(tenant, None, "HEAD")
            if f.message.startswith("doc-spill")] == ["skills/cases/rule.md"]


@pytest.mark.parametrize("decoder", ["pyyaml", "stdlib"])
def test_doc_spill_decodes_yaml_escapes_like_the_publish_lint(tmp_path: Path, monkeypatch, decoder: str) -> None:
    """`\\u0061` ×100 renders as 100 bytes, not 600: escaped defaults must not block a push the lint passes."""
    if decoder == "stdlib":
        monkeypatch.setitem(sys.modules, "yaml", None)  # the gate also runs without PyYAML
    projection = ("placeholders:\n  name: { type: string, default: \"" + "\\u0061" * 100 + "\\\"q\\\"\" }\n"
                  "  sig:\n    type: string\n    default: 'it''s'\n# `default:` is the \"else\" (a comment)\n")
    root = make_brain(tmp_path / "brain", {"projection.yaml": projection, "skills/cases/a.md": "x" * 10})
    defaults = {k: v["default"] for k, v in brain_hygiene._projection_spec(root)["placeholders"].items()}
    assert defaults == {"name": "a" * 100 + '"q"', "sig": "it's"}
    (root / "skills/cases/a.md").write_text("x" * 5880 + "{{ name }}{{ sig }}", "utf-8")  # 5987 rendered
    git(root, "add", "-A")
    assert not [f for f in brain_hygiene.check(root, None, "HEAD") if f.message.startswith("doc-spill")]


def test_unconstructible_projection_default_does_not_abort_the_gate(tmp_path: Path) -> None:
    """A default PyYAML cannot build (2026-02-30, hour 25) falls back to the line scan, never crashes the whole gate."""
    projection = "placeholders:\n  day:\n    default: 2026-02-30\n  at:\n    default: 2026-10-23T25:00:00\n"
    root = make_brain(tmp_path / "brain", {"projection.yaml": projection, "skills/cases/a.md": "x" * 10})
    assert set(brain_hygiene._projection_spec(root)["placeholders"]) == {"day", "at"}
    (root / "skills/cases/a.md").write_text("y" * 20, "utf-8")
    git(root, "add", "-A")
    assert not [f for f in brain_hygiene.check(root, None, "HEAD") if f.message.startswith("doc-spill")]


def test_doc_spill_follows_renames(tmp_path: Path) -> None:
    """Moving an unchanged legacy 7000-byte doc is not a new crossing."""
    root = make_brain(tmp_path, {"skills/cases/legacy.md": "x" * 7000})
    git(root, "mv", "skills/cases/legacy.md", "skills/cases/renamed.md")
    run = subprocess.run([sys.executable, str(SCRIPTS / "brain_hygiene.py"), "--staged",
                          "--root", str(root)], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout
    assert "doc-spill" not in run.stdout


def test_doc_spill_all_mode_compares_against_base_and_needs_one(tmp_path: Path) -> None:
    """`--all` judges every file against `--base`; with no resolvable base no crossing is provable."""
    root = make_brain(tmp_path, {"skills/cases/a.md": "x" * 5000, "skills/cases/old.md": "x" * 7000})
    git(root, "branch", "base")
    (root / "skills/cases/a.md").write_text("x" * 6500, "utf-8")
    git(root, "commit", "-qam", "grow")

    spills = lambda base: [f.path for f in brain_hygiene.check(root, None, base)  # noqa: E731
                           if f.message.startswith("doc-spill")]
    assert spills("base") == ["skills/cases/a.md"]
    assert spills("HEAD") == []
    assert spills("origin/main") == []  # no remote in this fixture


# --- chat-inspiration --------------------------------------------------------------------------

GOOD_INSPIRATION = """---
surfaces: [chat, dashboard_chat]
---
## 📝 Inschrijvingen
- **Wachtlijst** — Welke kampen hebben een wachtlijst?
- **Gezocht** - Zoek de inschrijvingen van [naam].
## 🧑‍🏫 Monitoren {#monitoren}
- **Dichtbij:** Geef me monitoren die in de buurt van [stad] wonen.
* **Rollen**: Welke rollen hebben we?
"""
HEADER = "---\nsurfaces: [chat, dashboard_chat]\n---\n"
REAL_BRAINS = Path(__file__).resolve().parents[4]


def ci(text: str) -> tuple[set[str], set[str]]:
    """(ERROR messages, NOTICE messages) of parse_chat_inspiration, rule prefix stripped."""
    _, found = brain_hygiene.parse_chat_inspiration(text)
    msgs = {sev: {f.message.removeprefix("chat-inspiration: ") for f in found if f.severity == sev}
            for sev in ("ERROR", "NOTICE")}
    return msgs["ERROR"], msgs["NOTICE"]


def test_chat_inspiration_good_file_parses_clean() -> None:
    cats, found = brain_hygiene.parse_chat_inspiration(GOOD_INSPIRATION)
    assert found == []
    assert [c["id"] for c in cats] == ["inschrijvingen", "monitoren"]
    assert [p["title"] for c in cats for p in c["prompts"]] == ["Wachtlijst", "Gezocht", "Dichtbij", "Rollen"]
    assert cats[1]["prompts"][0]["placeholders"] == ["[stad]"]


@pytest.mark.parametrize("text, needle", [
    ("---\ndescription: x\n---\n## A\n- **T** — p\n", "no frontmatter `surfaces:`"),
    ("## A\n- **T** — p\n", "no frontmatter `surfaces:`"),
    ("---\nsurfaces: [dashboard_chat]\n---\n## A\n- **T** — p\n", "lacks `chat`"),
    (HEADER + "Just prose.\n", "no prompt parsed"),
    (HEADER + "## A\n", "no prompt parsed"),
    (HEADER + "## A\n- **T** — p\n- **Empty** —\n", "bullet yields no prompt"),
    (HEADER + "## A\n- **T** — " + "x" * 501 + "\n", "cap 500"),
    (HEADER + "## A\n- **" + "t" * 81 + "** — p\n", "cap 80"),
    (HEADER + "".join(f"## Cat {i}\n- **T** — p{i}\n" for i in range(21)), "20-category cap"),
    (HEADER + "## A\n" + "".join(f"- **T{i}** — p{i}\n" for i in range(51)), "50-prompt cap"),
    (HEADER + "## A\n- **T** — p\n## B {#a}\n- **U** — q\n", "duplicate category id 'a'"),
    (HEADER + "## A\n- **T** — Monitoren in [stad\n", "unbalanced or invalid"),
    (HEADER + "## A\n- **T** — Monitoren in [a [b]]\n", "unbalanced or invalid"),
    (HEADER + "## 📝\n- **T** — p\n## B\n- **U** — q\n", "heading yields no category"),
])
def test_chat_inspiration_fails(text: str, needle: str) -> None:
    errors, _ = ci(text)
    assert any(needle in m for m in errors), errors


@pytest.mark.parametrize("text, needle", [
    (HEADER + "## A\n- **T** — " + "x" * 161 + "\n", "cards read best under 160"),
    (HEADER + "## A\n- Welke kampen hebben een wachtlijst?\n", "no bold title"),
    (HEADER + "## A\n- **T** — p\n## B\n", "category 'b' has no prompts"),
    (HEADER + "## A\n- **T** — Same text\n- **U** — same TEXT\n", "duplicate prompt text"),
    (HEADER + "## A\n- **T** — p\n### Sub\n- **U** — q\n", "under a sub-heading"),
])
def test_chat_inspiration_warns_without_blocking(text: str, needle: str) -> None:
    errors, notices = ci(text)
    assert errors == set()
    assert any(needle in m for m in notices), notices


def test_chat_inspiration_long_title_words_are_fine() -> None:
    assert ci(HEADER + "## A\n- **One two three four five six** — p\n") == (set(), set())


def test_chat_inspiration_runs_in_check_scoped_to_root_file(tmp_path: Path) -> None:
    bad = HEADER + "## A\n- **T** — Monitoren in [stad\n"
    root = make_brain(tmp_path, {"chat_inspiration.md": bad, "docs/chat_inspiration.md": bad})
    found = [f for f in brain_hygiene.check(root) if "chat-inspiration" in f.message]
    assert [(f.path, f.line) for f in found] == [("chat_inspiration.md", 5)]
    assert rules(root, files=[]) == set()  # changed-file scoped like the other rules


@pytest.mark.parametrize("brain", ["kampadmin-support", "dentai", "pro-backup"])
def test_real_brain_galleries_have_no_fail(brain: str) -> None:
    root = REAL_BRAINS / f"replypen-brain-{brain}"
    if not (rels := brain_hygiene.chat_inspiration_files(root)):
        pytest.skip(f"{root} has no gallery checked out")
    cats, found = brain_hygiene.parse_chat_inspiration_set(
        [(rel, (root / rel).read_text("utf-8")) for rel in rels], root)
    assert cats and [f.render() for f in found if f.severity != "NOTICE"] == []


def test_chat_inspiration_split_set(tmp_path: Path) -> None:
    root = make_brain(tmp_path, {
        "chat_inspiration/10-a.md": HEADER + "## 📝 A\n- **One** — one\n",
        "chat_inspiration/20-a.md": HEADER + "## 📝 A\n- **Two** — two\n",
        "chat_inspiration/30-b.md": HEADER + "## B\n- **One** — b one\n",
        "chat_inspiration/recipes/x.md": "# not gallery\n- loose bullet\n",
    })
    assert brain_hygiene.chat_inspiration_files(root) == [
        "chat_inspiration/10-a.md", "chat_inspiration/20-a.md", "chat_inspiration/30-b.md"]
    found = [f for f in brain_hygiene.check(root) if "chat-inspiration" in f.message]
    assert found == []  # a continuation in another file is fine; recipes/ is not parsed
    (root / "chat_inspiration/20-a.md").write_text(HEADER + "## 📝 A\n- **One** — again\n", "utf-8")
    found = [f for f in brain_hygiene.check(root) if "chat-inspiration" in f.message]
    assert [(f.path, "duplicate card id" in f.message) for f in found] == [("chat_inspiration/20-a.md", True)]
    assert brain_hygiene.is_chat_inspiration_path("chat_inspiration/10-a.md")
    assert not brain_hygiene.is_chat_inspiration_path("chat_inspiration/recipes/x.md")


def test_chat_inspiration_long_inline_notes_notice() -> None:
    note = "  - " + "x" * 250 + "\n"
    errors, notices = ci(HEADER + "## A\n- **Short** — p\n" + note * 2 + "- **Long** — q\n" + note * 3)
    assert errors == set() and len([n for n in notices if "inline notes" in n]) == 1
    assert any("'Long' carries 750 chars" in n for n in notices)


# --- chat-inspiration author notes + skill pointers (grammar v2; host internal/chatinspiration) ---

GRAMMAR_EXAMPLE = """---
surfaces: [chat, dashboard_chat]
---
## 📝 Inschrijvingen
skills: records, /mirrors/kampadmin-replypen-common/skills/columns
Elke lijst: één rij per inschrijving, status als eerste kolom.
- **Wachtlijst bekijken** — Voor welke activiteiten staat er een wachtlijst?
  - skills: subscription-stats
  - `registrations.waitlist_position IS NOT NULL`; sluit geannuleerde uit; aantal per activiteit.
  - Valkuil: een kind kan op meerdere wachtlijsten staan, tel per activiteit, niet per kind.
- **Bijna volzet** — Welke activiteiten zijn bijna volzet?
"""
CAT_NOTE = "Elke lijst: één rij per inschrijving, status als eerste kolom."
CAT_SKILLS = ["/brain/skills/records/SKILL.md",
              "/mirrors/kampadmin-replypen-common/skills/columns/SKILL.md"]


def test_chat_inspiration_grammar_example_notes_and_skills() -> None:
    cats, found = brain_hygiene.parse_chat_inspiration(GRAMMAR_EXAMPLE)
    assert found == []
    (cat,) = cats
    assert cat["notes"] == [CAT_NOTE] and cat["skills"] == CAT_SKILLS
    wait, full = cat["prompts"]
    assert [p["title"] for p in cat["prompts"]] == ["Wachtlijst bekijken", "Bijna volzet"]
    assert wait["skills"] == CAT_SKILLS + ["/brain/skills/subscription-stats/SKILL.md"]
    assert wait["notes"] == [
        CAT_NOTE,
        "`registrations.waitlist_position IS NOT NULL`; sluit geannuleerde uit; aantal per activiteit.",
        "Valkuil: een kind kan op meerdere wachtlijsten staan, tel per activiteit, niet per kind."]
    assert full["notes"] == [CAT_NOTE] and full["skills"] == CAT_SKILLS


@pytest.mark.parametrize("entry, path", [
    ("records", "/brain/skills/records/SKILL.md"),
    ("/skills/xlsx", "/skills/xlsx/SKILL.md"),
    ("/tenant/skills/a/guide.md", "/tenant/skills/a/guide.md"),
    ("skills/records", None), ("/etc/passwd", None), ("/brain/../x", None), ("my skill", None),
])
def test_chat_inspiration_skill_path(entry: str, path: str | None) -> None:
    assert brain_hygiene.ci_skill_path(entry) == path


def test_chat_inspiration_skill_caps_category_first() -> None:
    text = HEADER + "## A\nskills: " + ", ".join(f"c{i}" for i in range(5)) + "\n" \
        + "- **T** — p\n  - skills: c0, p1, p2\n"
    cats, found = brain_hygiene.parse_chat_inspiration(text)
    names = [s.split("/")[3] for s in cats[0]["prompts"][0]["skills"]]
    assert names == ["c0", "c1", "c2", "c3", "c4", "p1"]
    assert any("drops ['/brain/skills/p2/SKILL.md']" in f.message for f in found)


@pytest.mark.parametrize("text, needle", [
    (HEADER + "## A\n- **T** — p\nmore prompt text\n", "plain line after the category's first prompt"),
    (HEADER + "## A\n- **T** — p\n  - skills: ../x\n", "skill pointer '../x'"),
    (HEADER + "## A\n- **T** — p\n  - skills: /opt/x\n", "skill pointer '/opt/x'"),
    (HEADER + "## A\n- **T** — p\n  - " + "n" * 301 + "\n", "cap 300"),
    (HEADER + "## A\n" + "".join(f"note {i}\n" for i in range(5)) + "- **T** — p\n"
     + "".join(f"  - own {i}\n" for i in range(4)), "drops ['own 3']"),
    (HEADER + "## A\n" + "".join(f"note {i}\n" for i in range(9)) + "- **T** — p\n",
     "category 'a' has 9 notes (cap 8)"),
    (HEADER + "## A\n- **T** — p\n- skills: records\n", "top-level bullet starting `skills:`"),
])
def test_chat_inspiration_note_errors(text: str, needle: str) -> None:
    errors, _ = ci(text)
    assert any(needle in m for m in errors), errors


@pytest.mark.parametrize("text, needle", [
    (HEADER + "## A\n  - stray\n- **T** — p\n", "indented bullet before the category's first prompt"),
    (HEADER + "## A\n- **T** — p\n  - Skill: records\n", "'Skill:', read as a note"),
    (HEADER + "## A\n- **T** — p\n  - skills: x\n- **U** — q\n", "prompt 'U' has no skill pointer"),
])
def test_chat_inspiration_note_notices(text: str, needle: str) -> None:
    errors, notices = ci(text)
    assert errors == set()
    assert any(needle in m for m in notices), notices


def test_chat_inspiration_no_skill_notice_when_feature_unused() -> None:
    assert ci(HEADER + "## A\n- **T** — p\n  - a note\n") == (set(), set())


def test_chat_inspiration_missing_bare_skill_needs_root(tmp_path: Path) -> None:
    text = HEADER + "## A\nskills: present, absent\n- **T** — p\n"
    (tmp_path / "skills" / "present").mkdir(parents=True)
    (tmp_path / "skills" / "present" / "SKILL.md").write_text("x")
    _, found = brain_hygiene.parse_chat_inspiration(text, root=tmp_path)
    assert [f.message for f in found if f.severity == "ERROR"] == [
        ("chat-inspiration: skill 'absent' has no skills/absent/SKILL.md in this brain; the agent "
         "would be pointed at a missing file; fix: fix the name or add the skill")]
    assert ci(text) == (set(), set())  # no root: existence unchecked


@pytest.mark.parametrize("entry,want", [
    ("/brain///x/", "/brain/x/SKILL.md"),
    ("/brain/notes.md/", "/brain/notes.md"),
    ("/mirrors/r/skills/a", "/mirrors/r/skills/a/SKILL.md"),
    ("/brain", None),
    ("/brain//", None),
    ("/brain/../etc", None),
])
def test_chat_inspiration_skill_path_normalises_before_checks(entry: str, want: str | None) -> None:
    # Lockstep with Go SkillPath (TestSkillPathNormalisesBeforeChecks).
    assert brain_hygiene.ci_skill_path(entry) == want


def test_chat_inspiration_duplicate_card_id_fails() -> None:
    text = ("---\nsurfaces: [chat]\n---\n## Cat\n- **Same** — first\n  - skills: /skills/x\n"
            "- **Same** — second\n- **Other** — third\n")
    _, found = brain_hygiene.parse_chat_inspiration(text)
    errors = [f for f in found if f.severity == "ERROR"]
    assert len(errors) == 1 and "duplicate card id" in errors[0].message and errors[0].line == 7


def test_git_sync_gates_a_knowledge_only_brain(tmp_path: Path) -> None:
    """No skills/ or actions/: `.rootcause.toml` `project =` plus a run journal still makes it a brain,
    so the push gate runs. A source repo that only scopes `rc` (no journal) stays ungated."""
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    brain = tmp_path / "brain"
    brain.mkdir()
    git(brain, "init", "-q", "-b", "main")
    git(brain, "config", "user.email", "t@example.com")
    git(brain, "config", "user.name", "Test")
    for rel, text in {".rootcause.toml": 'project = "helpdesk"\n', "journal/.keep": "",
                      "AGENTS.md": "# Router\n"}.items():
        (brain / rel).parent.mkdir(parents=True, exist_ok=True)
        (brain / rel).write_text(text, "utf-8")
    git(brain, "add", "-A")
    git(brain, "commit", "-q", "-m", "fixture")
    git(brain, "remote", "add", "origin", str(origin))
    git(brain, "push", "-q", "origin", "main")
    (brain / "knowledge").mkdir()
    (brain / "knowledge" / "a.md").write_text(CONFLICTED_SKILL, "utf-8")
    git(brain, "add", "-A")

    run = subprocess.run([sys.executable, str(SYNC), "--repo", str(brain), "--commit-message", "kb"],
                         capture_output=True, text=True)

    assert run.returncode == 2, run.stderr
    assert "knowledge/a.md:5: hygiene: conflict" in run.stderr


def test_chat_inspiration_deleted_part_revalidates_set(tmp_path: Path) -> None:
    root = make_brain(tmp_path, {"chat_inspiration.md": HEADER + "## A\n",
                                 "chat_inspiration/10-a.md": HEADER + "## A\n- **One** — one\n"})
    (root / "chat_inspiration/recipes").mkdir()
    git(root, "mv", "chat_inspiration/10-a.md", "chat_inspiration/recipes/10-a.md")
    found = [f for f in brain_hygiene.check(root, ["chat_inspiration/recipes/10-a.md"], "HEAD")
             if "chat-inspiration" in f.message and f.severity != "NOTICE"]
    assert any("no prompt parsed" in f.message for f in found)


def test_chat_inspiration_cap_finding_names_the_continuation_file() -> None:
    notes = "".join(f"note {i}\n" for i in range(8))
    _, found = brain_hygiene.parse_chat_inspiration_set([
        ("chat_inspiration/10-a.md", HEADER + "## A\n" + notes + "- **One** — one\n"),
        ("chat_inspiration/20-a.md", HEADER + "## A\nnote 9\n- **Two** — two\n")])
    (cap,) = [f for f in found if "has 9 notes" in f.message]
    assert (cap.path, cap.line) == ("chat_inspiration/20-a.md", 5)


def test_symlinked_doc_resolves_links_from_its_target(tmp_path: Path) -> None:
    """Kit 2026-11-09: `.claude/CLAUDE.md -> ../AGENTS.md`; a new AGENTS.md link was judged from `.claude/`."""
    root = gate_brain(tmp_path)
    (root / ".claude").mkdir()
    (root / ".claude/CLAUDE.md").symlink_to("../AGENTS.md")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "alias")
    (root / "docs").mkdir()
    (root / "docs/new.md").write_text("# New\n", "utf-8")
    (root / "AGENTS.md").write_text("# Router\nSee [b](playbooks/b.md) and [n](docs/new.md).\n", "utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "link")
    found = [f.render() for f in brain_hygiene.gate(root, "HEAD~1", "HEAD", cross_file=True) if "links" in f.message]
    assert found == []


def test_chat_inspiration_prompt_key() -> None:
    """`{#key}` after the bold title (Go keyPrefixRE): stripped from the prompt, lowered, project-unique."""
    text = HEADER + "## A\n- **Failed** {#Backup-Failed} \u2014 Why did it fail?\n- **Plain** \u2014 p\n"
    cats, found = brain_hygiene.parse_chat_inspiration(text)
    assert [f for f in found if f.severity == "ERROR"] == []
    p = cats[0]["prompts"]
    assert (p[0]["key"], p[0]["prompt"], p[0]["title"]) == ("backup-failed", "Why did it fail?", "Failed")
    assert p[1]["key"] == ""


@pytest.mark.parametrize("text, needle", [
    (HEADER + "## A\n- **One** {#k} \u2014 a\n## B\n- **Two** {#K} \u2014 b\n", "duplicate prompt key 'k'"),
    (HEADER + "## A\n- **One** {#abcdef123456} \u2014 a\n", "12 hex digits"),
    (HEADER + "## A\n- **One** {#bad key} \u2014 a\n", "malformed prompt key"),
])
def test_chat_inspiration_prompt_key_errors(text: str, needle: str) -> None:
    errors, _ = ci(text)
    assert any(needle in m for m in errors), errors


def test_chat_inspiration_prompt_key_unique_across_split_set() -> None:
    _, found = brain_hygiene.parse_chat_inspiration_set([
        ("chat_inspiration/10-a.md", HEADER + "## A\n- **One** {#k} \u2014 a\n"),
        ("chat_inspiration/20-b.md", HEADER + "## B\n- **Two** {#k} \u2014 b\n")])
    assert any("duplicate prompt key" in f.message and f.path == "chat_inspiration/20-b.md" for f in found)


def test_history_hash_is_a_notice(tmp_path: Path) -> None:
    root = make_brain(tmp_path, {
        "playbooks/a.md": "Zoek vanaf vandaag, zoals voor 1a0a9a2.\n"
                          "Run `abc1234def` in code, id 52263dd5-1111-2222-3333-444455556666,\n"
                          "colour #a1b2c3d, url https://x.test/a1b2c3d4e5 and plain words deadbeef.\n",
        "_internal/log.md": "Fixed in 9f9d999.\n",
    })
    found = [(f.path, f.line, f.severity) for f in brain_hygiene.check(root)
             if f.message.startswith("history:")]
    assert found == [("playbooks/a.md", 1, "NOTICE")]
