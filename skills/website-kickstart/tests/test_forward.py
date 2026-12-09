"""The stubs keep the old self-service command: same arguments, ReplyPen's fleet file added, core in replypen-skills."""
import importlib.util
import json
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
spec = importlib.util.spec_from_file_location("_forward", SCRIPTS / "_forward.py")
fw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fw)


def test_command_passes_every_argument_after_the_fleet_file(tmp_path):
    argv = ["dentai-org", "x", "--self-service", "--project", "dentai", "--tenant", "x", "--name", "Praktijk X"]
    cmd = fw.command("kickstart_site.py", argv, tmp_path)
    assert cmd[1:4] == ["run", "-q", "--no-project"]
    assert cmd[4] == str(tmp_path / "skills/website-kickstart/scripts/kickstart_site.py")
    assert cmd[5:7] == ["--fleet", str(fw.FLEET)] and cmd[7:] == argv


def test_core_checkout_updates_a_sibling_from_before_the_move(tmp_path, monkeypatch):
    """An existing replypen-skills checkout without the skill yet is pulled, never cloned over."""
    kit = tmp_path / "replypen-brain-skills/skills/website-kickstart/scripts"
    kit.mkdir(parents=True)
    core = tmp_path / "replypen-skills"
    (core / ".git").mkdir(parents=True)
    pulled = []
    monkeypatch.setattr(fw, "HERE", kit)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "nohome")
    monkeypatch.setattr(fw, "refresh", lambda path: (pulled.append(path), (path / fw.SKILL).mkdir(parents=True)))
    monkeypatch.setattr(fw.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("cloned")))
    assert fw.core_checkout() == core and pulled == [core]


def test_fleet_file_has_hosting_and_credit_lines_for_each_company():
    fleet = json.loads(fw.FLEET.read_text())
    assert set(fleet) == {"hosting", "credit_lines"}
    for org in fleet["hosting"].values():
        assert len(org["account_id"]) == 32 and org["workers_subdomain"] and org["deploy_token_env"]
    for line in fleet["credit_lines"].values():
        assert {"name", "text", "html", "css"} <= set(line) and line["name"] in line["html"]
