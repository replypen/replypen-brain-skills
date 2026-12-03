#!/usr/bin/env python3
"""Chat pulse: every in-app chat conversation of a window, ranked by risk, judged by an agent, one HTML.

  chat_pulse.py collect [--days N | --since D] [--internal-domain D] [--internal-email E] [--internal-user ID]...
                        [--out DIR]                  # rp → sessions.json + a lean digest on stdout
  chat_pulse.py show <session id | 8-char prefix> [--pass ID]   # one conversation as Markdown
  chat_pulse.py render [--pass ID] [--record]       # verdicts/*.json → report.html of that pass

Each collect is a pass: <out>/passes/<id>/{sessions.json, verdicts/, report.html}; show/render default
to the latest. `render --record` refuses while a customer conversation lacks a verdict or transcript.

Read-only on production: `rp fleet runs`, `rp run feedback list`, `rp run thread`, `rp run trace --brief`.
Default window = since the last recorded pass (`render --record`), else 7 days; capped at 31 days.
Output (default <brain>/.replypen/chat-pulse/) holds customer conversations: it writes its own
`.gitignore` and never leaves the machine. E-mail addresses and `?t=` tokens are redacted on the way in.
Exit: 0 ok · 1 rp/lookup error · 2 not logged in / wrong checkout.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

RUN_BASE = "https://app.replypen.com/runs/"
DEFAULT_DAYS, MAX_DAYS = 7, 31
PAGE_LIMIT, MAX_PAGES, WORKERS = 100, 30, 4
TEXT_CAP = 2500
VERDICTS = ("wrong", "weak", "good", "test")
FIX_PLACES = ("brain", "kb", "product", "platform", "none")

TOKEN_RE = re.compile(r"([?&])t=[A-Za-z0-9_\-]+")
SHARE_RE = re.compile(r"(/s/)(?!\[token\])[A-Za-z0-9_\-]{6,}")  # a ReplyPen share link is a capability
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
SESSION_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)
# The answer declines or gives up: worth a look even when nobody rated it.
REFUSAL_RE = re.compile(r"\b(I can(?:no|'|’)t|I(?:'|’)m (?:not able|unable)|I am unable|unable to|I don(?:'|’)t have access|"
                        r"kan ik niet|ik kan (?:dat|dit|je|u) niet|je ne peux pas)\b", re.IGNORECASE)


class RcError(Exception):
    pass


Rc = Callable[[list[str]], dict]


def make_rc(cwd: Path) -> Rc:
    def run(args: list[str]) -> dict:
        try:
            p = subprocess.run(["rp", *args, "--raw-output", "-o", "json"], cwd=cwd, capture_output=True,
                               text=True, timeout=180)
        except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
            raise RcError(f"rp {' '.join(args)}: {exc}") from exc
        if p.returncode != 0:
            raise RcError(f"rp {' '.join(args)}: exit {p.returncode}: {(p.stderr or p.stdout).strip()[:300]}")
        return json.loads(p.stdout)
    return run


def redact(text: str | None) -> str:
    text = SHARE_RE.sub(r"\1[token]", TOKEN_RE.sub(r"\1t=[token]", text or ""))
    return EMAIL_RE.sub("[e-mail]", text)


def clip(text: str | None, cap: int = TEXT_CAP) -> str:
    text = redact(text)
    return text if len(text) <= cap else text[:cap].rstrip() + f" … (+{len(text) - cap} chars, `show` for all)"


def parse_ts(value: str) -> datetime:
    ts = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return ts if ts.tzinfo else ts.replace(tzinfo=UTC)


# ---------- collect ----------

def window_start(out: Path, now: datetime, days: int | None, since: str | None) -> datetime:
    if since:
        start = parse_ts(since)
    elif days:
        start = now - timedelta(days=days)
    else:
        ledger = out / "ledger.json"
        last = json.loads(ledger.read_text()).get("last_pass_until") if ledger.exists() else None
        start = parse_ts(last) if last else now - timedelta(days=DEFAULT_DAYS)
    return max(start, now - timedelta(days=MAX_DAYS))


def feedback_by_run(rc: Rc, since: datetime, until: datetime) -> dict[str, dict]:
    rows, before = [], None
    for _ in range(MAX_PAGES):
        page = rc(["run", "feedback", "list", "--kind", "chat", "--score", "any", "--limit", str(PAGE_LIMIT),
                   "--since", since.isoformat(timespec="seconds"), "--until", until.isoformat(timespec="seconds")]
                  + (["--before", before] if before else []))
        rows += page.get("feedback") or []
        before = page.get("next_before")
        if not before:
            break
    return {f["run_id"]: f for f in rows if f.get("run_id")}


def audience(who: tuple[str, str, str], internal: set[str]) -> str:
    """internal (team, test accounts) | customer | unknown; the address itself is never stored.
    `internal` holds lowercased e-mails, bare domains and principal user ids. A ReplyPen dashboard
    member chatting from the dashboard is always the project's own team."""
    email, user, kind = who
    if kind == "dashboard_member" or (user and user in internal):
        return "internal"
    if not email:
        return "unknown"
    return "internal" if email in internal or email.rsplit("@", 1)[-1] in internal else "customer"


def principal(rc: Rc, run_id: str) -> dict:
    """Who chatted, as the host verified it for this run; {} when unreadable. The e-mail is used only
    for the audience check and never stored."""
    try:
        run = rc(["run", "trace", run_id, "--brief"]).get("run") or {}
    except RcError:
        return {}
    scope = (run.get("guards") or {}).get("principal_scope") or {}
    claims = scope.get("claims") or {}
    scoped = [k for k, v in claims.items() if k.endswith("_ids") and isinstance(v, list)]
    return {"email": (claims.get("email") or "").lower(),
            "user_id": str(claims.get("user_id") or scope.get("external_id") or "").lower(),
            "kind": scope.get("kind") or "",
            "scope": ", ".join(f"{len(claims[k])} {k[:-4]}" for k in scoped)}  # e.g. "5 backup"


def signals(runs: list[dict], turns: list[dict], fb: dict[str, dict]) -> tuple[list[str], int]:
    """Why a reviewer should look first, and a rank (higher = sooner)."""
    flags, score = [], 0
    rated = [fb[r["run_id"]] for r in runs if r["run_id"] in fb]
    if any((f.get("score") or 5) <= 2 for f in rated):
        flags.append("👎"); score += 6
    if any((f.get("comment") or "").strip() for f in rated):
        flags.append("comment"); score += 3
    if any((f.get("score") or 0) >= 4 for f in rated):
        flags.append("👍")
    health = [r.get("health") or {} for r in runs]
    if any(r.get("status") not in (None, "done") or r.get("outcome") not in (None, "answered", "replied")
           for r in runs):
        flags.append("failed"); score += 4
    if any(h.get("is_fallback") for h in health):
        flags.append("fallback model"); score += 2
    if sum(h.get("bash_err_real_count") or 0 for h in health):
        flags.append("script errors"); score += 2
    if any(h.get("blocked_egress") for h in health):
        flags.append("blocked egress"); score += 1
    if any(REFUSAL_RE.search(t.get("answer") or "") for t in turns):
        flags.append("declined"); score += 2
    if len(turns) >= 4:
        flags.append(f"{len(turns)} turns"); score += 1
    if any((r.get("duration_ms") or 0) > 90_000 for r in runs):
        flags.append("slow"); score += 1
    return flags, score


def collect(rc: Rc, start: datetime, now: datetime, internal: set[str]) -> dict:
    now = now.replace(microsecond=0)  # one exclusive cutoff for runs, ratings and transcript turns
    runs = [r for r in rc(["fleet", "runs", "--kind", "chat", "--since", start.isoformat(timespec="seconds"),
                           "--until", now.isoformat(timespec="seconds")]).get("runs") or []
            if not r.get("simulation") and (r.get("session_id") or r.get("thread_id"))]
    fb = feedback_by_run(rc, start, now)
    by_session: dict[str, list[dict]] = {}
    for r in runs:
        by_session.setdefault(r.get("session_id") or r["thread_id"], []).append(r)
    seen = {r["run_id"] for r in runs}
    for f in fb.values():  # rated in this window, chatted before it: still this pass's work
        if f.get("session_id") and f["run_id"] not in seen and not f.get("simulation"):
            by_session.setdefault(f["session_id"], []).append(
                {"run_id": f["run_id"], "created_at": f.get("run_created_at") or f.get("feedback_at") or ""})

    def one(sid: str) -> dict:
        srun = sorted(by_session[sid], key=lambda r: r["created_at"])
        who = principal(rc, srun[0]["run_id"])
        try:
            raw = rc(["run", "thread", sid, "--transcript"]).get("turns") or []
            error = ""
        except RcError as exc:
            raw, error = [], redact(str(exc))[:200]
        in_window = {r["run_id"] for r in srun}
        got = {t.get("run_id") for t in raw if not t.get("unavailable")}
        if not error and (lost := in_window - got):
            error = f"transcript incomplete: {len(lost)} of {len(in_window)} turns missing or unavailable"
        turns = [{"n": i + 1, "run_id": t.get("run_id"), "at": t.get("created_at"),
                  "in_window": t.get("run_id") in in_window, "question": clip(t.get("question")),
                  "answer": clip(t.get("answer")), "form_answer": bool(t.get("is_form_answer")),
                  "feedback": ({"score": fb[t["run_id"]].get("score"), "comment": redact(fb[t["run_id"]].get("comment"))}
                               if t.get("run_id") in fb else None)}
                 for i, t in enumerate(raw) if not t.get("created_at") or parse_ts(t["created_at"]) < now]
        flags, rank = signals(srun, [t for t in turns if t["in_window"]], fb)
        return {"session_id": sid, "first_at": srun[0]["created_at"], "last_at": srun[-1]["created_at"],
                "audience": audience((who.get("email", ""), who.get("user_id", ""), who.get("kind", "")), internal),
                "principal": {k: who[k] for k in ("user_id", "kind", "scope") if who.get(k)},
                "runs": [r["run_id"] for r in srun], "turns": turns, "flags": flags, "rank": rank,
                "transcript_error": error}

    with ThreadPoolExecutor(WORKERS) as pool:
        sessions = list(pool.map(one, sorted(by_session)))
    sessions.sort(key=lambda s: (s["audience"] == "internal", -s["rank"], s["last_at"]))
    return {"collected_at": now.isoformat(timespec="seconds"), "since": start.isoformat(timespec="seconds"),
            "until": now.isoformat(timespec="seconds"), "run_count": len(runs), "sessions": sessions}


def digest(data: dict) -> str:
    ss = data["sessions"]
    real = [s for s in ss if s["audience"] != "internal"]
    out = [f"{len(ss)} conversations ({len(real)} customer/unknown, {len(ss) - len(real)} internal) · "
           f"{data['run_count']} turns · {data['since'][:16]} → {data['until'][:16]} UTC", ""]
    for s in ss:
        first = next((t["question"] for t in s["turns"] if t["in_window"]), "") or "(transcript missing)"
        out.append(f"- `{s['session_id'][:8]}` {s['audience']} · {len(s['turns'])} turns · "
                   f"{', '.join(s['flags']) or '-'} · {' '.join(first.split())[:110]}")
    return "\n".join(out)


# ---------- show ----------

def find_session(data: dict, ref: str) -> dict:
    ref = ref.strip().lower()
    m = SESSION_RE.search(ref)
    hits = [s for s in data["sessions"] if (s["session_id"] == m.group(0) if m else s["session_id"].startswith(ref))]
    if len(hits) != 1:
        raise RcError(f"{ref!r} matches {len(hits)} conversations in sessions.json")
    return hits[0]


def show(s: dict) -> str:
    lines = [f"# Conversation {s['session_id']}", "",
             f"- audience: {s['audience']} · flags: {', '.join(s['flags']) or '-'}",
             f"- principal: {' · '.join(s.get('principal', {}).values()) or 'unknown'}",
             f"- runs in window: {', '.join(RUN_BASE + r for r in s['runs'])}", ""]
    for t in s["turns"]:
        fb = t["feedback"]
        lines += [f"## Turn {t['n']}{'' if t['in_window'] else ' (before window)'} · {t['run_id']}", "",
                  f"**User**: {t['question']}", "", f"**Assistant**: {t['answer']}", ""]
        if fb:
            lines += [f"**Rating**: {fb['score']} · {fb['comment'] or '(no comment)'}", ""]
    return "\n".join(lines)


# ---------- render ----------

def load_verdicts(out: Path, known: set[str]) -> tuple[dict, list[str]]:
    merged, warnings = {}, []
    for path in sorted((out / "verdicts").glob("*.json")):
        try:
            data = json.loads(path.read_text())
        except ValueError as exc:
            warnings.append(f"{path.name}: not JSON ({exc}); skipped")
            continue
        if not isinstance(data, dict):
            warnings.append(f"{path.name}: must be one object keyed by session id; skipped")
            continue
        for sid, v in data.items():
            sid = sid.lower()
            fix = v.get("fix") if isinstance(v, dict) else None
            if sid not in known:
                warnings.append(f"{path.name}: unknown session {sid}")
            elif not isinstance(v, dict) or v.get("verdict") not in VERDICTS:
                warnings.append(f"{path.name}: {sid[:8]} verdict must be one of {VERDICTS}")
            elif fix is not None and not (isinstance(fix, dict) and fix.get("place", "none") in FIX_PLACES):
                warnings.append(f"{path.name}: {sid[:8]} fix must be an object, fix.place one of {FIX_PLACES}")
            elif not all(isinstance(v.get(k, ""), str) for k in ("headline", "problem", "reply")) \
                    or not all(isinstance(fix.get(k, ""), str) for k in ("target", "change") if fix) \
                    or not (isinstance(v.get("evidence", []), list) and all(isinstance(x, str) for x in v.get("evidence", []))):
                warnings.append(f"{path.name}: {sid[:8]} headline/problem/reply/fix fields must be text, evidence a list of text")
            else:
                merged.setdefault(sid, {}).update(v)
    return merged, warnings


E = html.escape
CSS = """
:root{--bg:#fff;--fg:#1d1d1f;--mute:#6e6e73;--line:#e5e5ea;--card:#fafafa;--bad:#c62828;--warn:#b26a00;--ok:#2e7d32}
body{background:var(--bg);color:var(--fg);font:15px/1.5 -apple-system,system-ui,sans-serif;margin:0 auto;max-width:880px;padding:16px}
h1{font-size:22px;margin:8px 0}h2{font-size:17px;margin:28px 0 8px;border-bottom:1px solid var(--line);padding-bottom:4px}
.meta{color:var(--mute);font-size:13px}.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin:10px 0}
.v{font-weight:600;font-size:12px;text-transform:uppercase;padding:2px 8px;border-radius:99px;border:1px solid}
.wrong{color:var(--bad)}.weak{color:var(--warn)}.good{color:var(--ok)}.test,.unjudged{color:var(--mute)}
.flag{font-size:12px;color:var(--mute);margin-left:6px}.turn{border-left:3px solid var(--line);padding:2px 10px;margin:8px 0}
.turn.out{opacity:.6}.q{font-weight:600}.a{white-space:pre-wrap}.fix{background:#fff;border:1px dashed var(--line);border-radius:8px;padding:8px 10px;margin:8px 0}
code,pre{font:12px ui-monospace,monospace}pre{background:#fff;border:1px solid var(--line);border-radius:6px;padding:8px;white-space:pre-wrap}
details>summary{cursor:pointer;color:var(--mute);font-size:13px}a{color:#0a58ca}
"""
SECTIONS = [("wrong", "Wrong answers"), ("weak", "Weak answers"), ("unjudged", "Not judged yet"),
            ("good", "Fine"), ("test", "Tests and internal")]


def card(s: dict, v: dict) -> str:
    kind = v.get("verdict", "unjudged")
    head = (f"<span class='v {kind}'>{E(kind)}</span> <b>{E(v.get('headline') or (s['turns'][0]['question'][:90] if s['turns'] else ''))}</b>"
            f"<span class='flag'>{E(s['session_id'][:8])} · {E(s['audience'])} · {len(s['turns'])} turns"
            f"{' · ' + E(', '.join(s['flags'])) if s['flags'] else ''}</span>")
    body = []
    if v.get("problem"):
        body.append(f"<p>{E(v['problem'])}</p>")
    fix = v.get("fix") or {}
    if fix.get("place") and fix["place"] != "none":
        body.append(f"<div class='fix'><b>Fix in {E(fix['place'])}</b>{': ' + E(fix['target']) if fix.get('target') else ''}"
                    f"<br>{E(fix.get('change') or '')}</div>")
    if v.get("evidence"):
        body.append("<details><summary>Evidence</summary><ul>" + "".join(f"<li>{E(x)}</li>" for x in v["evidence"]) + "</ul></details>")
    if kind in ("wrong", "weak"):
        prompt = f"chat-pulse {s['session_id'][:8]}: {v.get('reply') or 'agree, fix it as proposed and replay.'}"
        body.append(f"<details><summary>Reply for the thread</summary><pre>{E(prompt)}</pre></details>")
    turns = []
    for t in s["turns"]:
        fb = t["feedback"]
        rating = f"<div class='meta'>rated {E(str(fb['score']))}: {E(fb['comment'] or '(no comment)')}</div>" if fb else ""
        turns.append(f"<div class='turn{'' if t['in_window'] else ' out'}'><div class='meta'>turn {t['n']} · "
                     f"<a href='{RUN_BASE}{E(t['run_id'] or '')}'>run</a></div><div class='q'>{E(t['question'])}</div>"
                     f"<div class='a'>{E(t['answer'])}</div>{rating}</div>")
    open_attr = " open" if kind in ("wrong", "weak") and len(s["turns"]) <= 3 else ""
    body.append(f"<details{open_attr}><summary>Conversation</summary>{''.join(turns) or '<i>transcript missing</i>'}</details>")
    return f"<div class='card'>{head}{''.join(body)}</div>"


def render(data: dict, verdicts: dict, title: str) -> str:
    groups: dict[str, list[str]] = {k: [] for k, _ in SECTIONS}
    for s in data["sessions"]:
        v = verdicts.get(s["session_id"], {})
        kind = v.get("verdict") or ("test" if s["audience"] == "internal" else "unjudged")
        groups[kind].append(card(s, v))
    counts = " · ".join(f"{len(groups[k])} {label.lower()}" for k, label in SECTIONS if groups[k])
    parts = [f"<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
             f"<title>{E(title)}</title><style>{CSS}</style></head><body><h1>{E(title)}</h1>",
             f"<p class='meta'>{E(data['since'][:16])} → {E(data['until'][:16])} UTC · {len(data['sessions'])} conversations · "
             f"{data['run_count']} turns<br>{E(counts)}</p>"]
    for key, label in SECTIONS:
        if not groups[key]:
            continue
        folded = key in ("good", "test")
        inner = "".join(groups[key])
        parts.append(f"<details><summary><h2 style='display:inline'>{E(label)} ({len(groups[key])})</h2></summary>{inner}</details>"
                     if folded else f"<h2>{E(label)} ({len(groups[key])})</h2>{inner}")
    return "".join(parts) + "</body></html>"


# ---------- cli ----------

def find_brain() -> Path:
    for d in [Path.cwd(), *Path.cwd().parents]:
        if (d / ".replypen.toml").is_file():
            return d
    return Path.cwd()


def prepare_out(value: str | None) -> Path:
    out = Path(value).expanduser() if value else find_brain() / ".replypen" / "chat-pulse"
    out.mkdir(parents=True, exist_ok=True)
    out.chmod(0o700)
    (out / ".gitignore").write_text("*\n")
    return out


def pass_dir(out: Path, pass_id: str | None) -> Path:
    """One folder per pass (sessions.json, verdicts/, report.html): an older thread keeps its own report."""
    pass_id = pass_id or ((out / "latest").read_text().strip() if (out / "latest").exists() else "")
    if not pass_id:
        raise FileNotFoundError(f"no pass in {out}")
    return out / "passes" / pass_id


def unreviewed(data: dict, verdicts: dict) -> list[str]:
    """Customer conversations a recorded window would silently drop: unread transcript or no verdict."""
    return [s["session_id"][:8] for s in data["sessions"] if s["audience"] != "internal"
            and (s.get("transcript_error") or s["session_id"] not in verdicts)]


def main(argv: list[str] | None = None, rc: Rc | None = None, now: datetime | None = None) -> int:
    p = argparse.ArgumentParser(prog="chat_pulse.py", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    win = c.add_mutually_exclusive_group()
    win.add_argument("--days", type=int)
    win.add_argument("--since", help="YYYY-MM-DD or RFC3339 (UTC)")
    c.add_argument("--internal-domain", action="append", default=[], help="team/test e-mail domain (repeat)")
    c.add_argument("--internal-email", action="append", default=[], help="team/test address (repeat)")
    c.add_argument("--internal-user", action="append", default=[],
                   help="team/test principal user id (repeat; keeps personal addresses out of committed wrappers)")
    s = sub.add_parser("show")
    s.add_argument("session")
    r = sub.add_parser("render")
    r.add_argument("--title", default="Chat pulse")
    r.add_argument("--record", action="store_true", help="mark this window as reviewed: the next collect starts here")
    for sp in (c, s, r):
        sp.add_argument("--out")
    for sp in (s, r):
        sp.add_argument("--pass", dest="pass_id", help="pass id (folder under passes/); default the latest")
    args = p.parse_args(argv)
    now = now or datetime.now(UTC)
    os.umask(0o077)  # transcripts are customer data: owner-only files
    out = prepare_out(args.out)
    try:
        if args.cmd == "collect":
            rc = rc or make_rc(find_brain())
            if not rc(["auth", "status"]).get("logged_in"):
                print("error: rp is not logged in; run `rp auth login` in the brain checkout", file=sys.stderr)
                return 2
            internal = ({d.lower().lstrip("@") for d in args.internal_domain}
                        | {x.lower() for x in args.internal_email + args.internal_user})
            data = collect(rc, window_start(out, now, args.days, args.since), now, internal)
            (out / "passes").mkdir(exist_ok=True)
            base, n = now.strftime("%Y-%m-%dT%H%M%S"), 1
            while True:  # a fresh folder per collect: a retry never inherits another pass's verdicts
                pid = base if n == 1 else f"{base}-{n}"
                try:
                    (out / "passes" / pid).mkdir()  # atomic claim, also against a parallel collect
                    break
                except FileExistsError:
                    n += 1
            (out / "passes" / pid / "verdicts").mkdir()
            (out / "passes" / pid / "sessions.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))
            (out / "latest").write_text(pid)
            print(digest(data) + f"\n\npass {pid}: {out / 'passes' / pid}")
            return 0
        pdir = pass_dir(out, args.pass_id)
        data = json.loads((pdir / "sessions.json").read_text())
        if args.cmd == "show":
            print(show(find_session(data, args.session)))
            return 0
        verdicts, warnings = load_verdicts(pdir, {x["session_id"] for x in data["sessions"]})
        for w in warnings:
            print(f"warning: {w}", file=sys.stderr)
        (pdir / "report.html").write_text(render(data, verdicts, args.title))
        if args.record:
            if missing := unreviewed(data, verdicts):
                print(f"{pdir / 'report.html'}\nerror: not recorded, customer conversations unreviewed: "
                      f"{', '.join(missing)} (judge them, or re-run collect for a failed transcript)", file=sys.stderr)
                return 1
            ledger = out / "ledger.json"
            last = json.loads(ledger.read_text()).get("last_pass_until") if ledger.exists() else None
            if not last or parse_ts(data["until"]) > parse_ts(last):  # an older pass never re-opens a window
                ledger.write_text(json.dumps({"last_pass_until": data["until"]}))
        judged = sum(1 for x in data["sessions"] if x["session_id"] in verdicts)
        print(f"{pdir / 'report.html'}\n{judged}/{len(data['sessions'])} judged"
              + (" · window recorded" if args.record else ""))
        return 0
    except FileNotFoundError as exc:
        print(f"error: {exc}; run `collect` first", file=sys.stderr)
        return 1
    except RcError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
