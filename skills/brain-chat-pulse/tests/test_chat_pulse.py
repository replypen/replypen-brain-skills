import json
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import chat_pulse as cp

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
S1, S2, S3 = ("11111111-0000-0000-0000-000000000001", "22222222-0000-0000-0000-000000000002",
              "33333333-0000-0000-0000-000000000003")


def run(rid, sid, at, **kw):
    return {"run_id": rid, "session_id": sid, "created_at": at, "status": "done", "outcome": "answered",
            "simulation": False, "health": kw.pop("health", {}), **kw}


def fake_rc(calls):
    runs = [run("r1", S1, "2026-12-01T09:00:00Z"), run("r2", S1, "2026-12-01T09:01:00Z"),
            run("r3", S2, "2026-12-02T10:00:00Z", health={"is_fallback": True}),
            run("r4", S3, "2026-12-02T11:00:00Z"), run("sim", S3, "2026-12-02T11:05:00Z", simulation=True)]
    threads = {
        S1: [{"run_id": "r0", "question": "old turn", "answer": "old"},
             {"run_id": "r1", "question": "Why is my backup empty? mail me at a@b.com",
              "answer": "See https://x/runs/1?t=SECRET and https://app.replypen.com/s/SHARETOKEN123"},
             {"run_id": "r2", "question": "still?", "answer": "I can’t share that."},
             {"run_id": "r9", "question": "after cutoff", "answer": "x", "created_at": "2026-12-03T13:00:00Z"}],
        S2: [{"run_id": "r3", "question": "price?", "answer": "$10"}],
        S3: [{"run_id": "r4", "question": "TEST hello", "answer": "hi", "unavailable": True}],
    }
    emails = {"r0": "jane@customer.com", "r1": "jane@customer.com", "r3": None, "r4": "will@team.io"}

    def rc(args):
        calls.append(args)
        if args[:2] == ["fleet", "runs"]:
            return {"runs": runs}
        if args[:3] == ["run", "feedback", "list"]:
            return {"feedback": [{"run_id": "r2", "score": 1, "comment": "wrong, ask x@y.org"},
                                 {"run_id": "r0", "session_id": S1, "score": 2, "run_created_at": "2026-11-01T08:00:00Z"}]}
        if args[:2] == ["run", "thread"]:
            return {"turns": threads[args[2]]}
        if args[:2] == ["run", "trace"]:
            e = emails[args[2]]
            claims = {"email": e} if e else {"user_id": "U-TESTER"} if args[2] == "r3" else {}
            return {"run": {"guards": {"principal_scope": {"claims": claims}}}}
        if args[:2] == ["auth", "status"]:
            return {"logged_in": True}
        raise AssertionError(args)
    return rc


def collected(tmp_path):
    calls = []
    assert cp.main(["collect", "--days", "3", "--internal-domain", "@Team.io", "--out", str(tmp_path)],
                   rc=fake_rc(calls), now=NOW) == 0
    pid = (tmp_path / "latest").read_text()
    return json.loads((tmp_path / "passes" / pid / "sessions.json").read_text()), calls


def test_collect_groups_ranks_and_redacts(tmp_path):
    data, calls = collected(tmp_path)
    ids = [s["session_id"] for s in data["sessions"]]
    assert ids == [S1, S2, S3]  # 👎 first, internal last; the simulation run is dropped
    s1 = data["sessions"][0]
    assert s1["audience"] == "customer" and s1["runs"] == ["r0", "r1", "r2"]  # r0: chatted a month ago, rated in this window
    assert {"👎", "comment", "declined"} <= set(s1["flags"])
    assert data["sessions"][1]["principal"] == {"user_id": "u-tester"}
    assert [t["in_window"] for t in s1["turns"]] == [True, True, True]
    blob = json.dumps(data)
    assert "@" not in blob.replace("[e-mail]", "") and "SECRET" not in blob and "SHARETOKEN" not in blob
    assert "after cutoff" not in blob  # turns after the pass cutoff wait for the next pass
    fb_call = next(a for a in calls if a[:3] == ["run", "feedback", "list"])
    assert "--until" in fb_call
    pid = (tmp_path / "latest").read_text()
    assert oct((tmp_path / "passes" / pid / "sessions.json").stat().st_mode & 0o777) == "0o600"
    assert data["sessions"][1]["audience"] == "unknown" and "fallback model" in data["sessions"][1]["flags"]
    assert cp.audience(("", "u-tester", ""), {"u-tester"}) == "internal"
    assert cp.audience(("x@team.io", "", ""), {"team.io"})
    assert cp.audience(("", "", "dashboard_member"), set()) == "internal" == "internal"
    assert data["sessions"][2]["audience"] == "internal"
    assert "incomplete" in data["sessions"][2]["transcript_error"] and not data["sessions"][0]["transcript_error"]
    assert (tmp_path / ".gitignore").read_text() == "*\n"
    assert any(a[:2] == ["fleet", "runs"] and "--until" in a for a in calls)


def test_window_follows_ledger_and_caps(tmp_path):
    (tmp_path / "ledger.json").write_text(json.dumps({"last_pass_until": "2026-11-30T08:00:00+00:00"}))
    assert cp.window_start(tmp_path, NOW, None, None).isoformat() == "2026-11-30T08:00:00+00:00"
    assert cp.window_start(tmp_path, NOW, 90, None) == NOW - cp.timedelta(days=cp.MAX_DAYS)
    (tmp_path / "ledger.json").unlink()
    assert cp.window_start(tmp_path, NOW, None, None) == NOW - cp.timedelta(days=cp.DEFAULT_DAYS)


def test_render_merges_verdicts_escapes_and_records(tmp_path, capsys):
    collected(tmp_path)
    pdir = tmp_path / "passes" / (tmp_path / "latest").read_text()
    (pdir / "verdicts" / "b.json").write_text("[]")
    (pdir / "verdicts" / "c.json").write_text(json.dumps({S2: {"verdict": "good", "fix": "brain"}}))
    (pdir / "verdicts" / "c2.json").write_text(json.dumps({S2: {"verdict": "good", "evidence": [123],
                                                               "fix": {"place": "brain", "target": 1}}}))
    (pdir / "verdicts" / "a.json").write_text(json.dumps({
        S1: {"verdict": "wrong", "headline": "<b>Missed the empty backup</b>", "problem": "p",
             "fix": {"place": "brain", "target": "skills/x.md", "change": "add rule"}},
        S2: {"verdict": "nonsense"},
        "99999999-0000-0000-0000-000000000009": {"verdict": "good"}}))
    # S2 (unknown audience) has no valid verdict: recording would drop it silently
    assert cp.main(["render", "--out", str(tmp_path), "--record"], now=NOW) == 1
    assert not (tmp_path / "ledger.json").exists()
    page = (pdir / "report.html").read_text()
    assert "&lt;b&gt;Missed" in page and "<b>Missed" not in page
    assert "Wrong answers (1)" in page and "Not judged yet (1)" in page and "Tests and internal (1)" in page
    assert "chat-pulse 11111111:" in page and "Fix in brain" in page
    err = capsys.readouterr().err
    assert "verdict must be one of" in err and "unknown session" in err and "must be one object" in err
    assert "fix must be an object" in err and "unreviewed: 22222222" in err
    (pdir / "verdicts" / "d.json").write_text(json.dumps({S2: {"verdict": "good"}}))
    assert cp.main(["render", "--out", str(tmp_path), "--record"], now=NOW) == 0
    assert json.loads((tmp_path / "ledger.json").read_text())["last_pass_until"] == "2026-12-03T12:00:00+00:00"


def test_show_by_prefix(tmp_path, capsys):
    collected(tmp_path)
    assert cp.main(["show", "22222222", "--out", str(tmp_path)]) == 0
    assert "price?" in capsys.readouterr().out
    assert cp.main(["show", "nope", "--out", str(tmp_path)]) == 1


def test_retry_gets_own_pass_and_old_pass_never_rewinds_ledger(tmp_path):
    collected(tmp_path)
    first = (tmp_path / "latest").read_text()
    collected(tmp_path)
    second = (tmp_path / "latest").read_text()
    assert first != second and not list((tmp_path / "passes" / second / "verdicts").iterdir())
    (tmp_path / "ledger.json").write_text(json.dumps({"last_pass_until": "2027-01-01T00:00:00+00:00"}))
    (tmp_path / "passes" / first / "verdicts" / "v.json").write_text(json.dumps(
        {S1: {"verdict": "good"}, S2: {"verdict": "good"}}))
    assert cp.main(["render", "--out", str(tmp_path), "--pass", first, "--record"], now=NOW) == 0
    assert "2027-01-01" in (tmp_path / "ledger.json").read_text()
