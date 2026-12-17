"""Gmail connector — read-only grounding for a Gmail mailbox.

Force-code triggers:
  (a) Field pre-selection: messages.get returns a deeply-nested MIME payload; only
      subject/from/date/snippet/labelIds/body-excerpt are support-relevant.
  (b) Multi-call join: messages.list returns only {id, threadId}; the script fetches
      messages.get per ID so the agent gets meaningful content in one command.

All reads use ``lib.api`` for auth/retry/rate-limit. The connector never writes to Gmail.

Gmail MCP (host experiment ``labs.gmail_agent_mcp``): when the run carries the ``gmail_mcp`` broker route
(``RC_MCP_BROKERED_KEYS``), the same functions read through Google's Gmail MCP server instead of REST.
Google withholds mail from outside the mailbox's organization until the owner always-allows the read tools
(or the admin allows agent access); the CLI says so instead of returning a silent empty.

Importable functions: ``list_messages``, ``get_message``, ``get_thread``, ``list_labels``.
CLI (``python -m lib.connectors.gmail``): prints concise markdown, see ``--help``.
"""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from lib import api as _api
from lib import mcp as _mcp

MCP_KEY = "gmail_mcp"  # the host's Gmail MCP broker route (gmailagent)
_APPROVAL_NEEDED = -32021  # Google: the call needs a human approval this headless client cannot give

# ---------------------------------------------------------------------------
# Manifest — registered so `python -m lib.api get gmail …` works too
# ---------------------------------------------------------------------------

_MANIFEST = _api.load_manifests().get("gmail")
if _MANIFEST is None:
    # Fallback: build inline (shouldn't happen when the package is installed correctly)
    _MANIFEST = _api.Manifest(
        key="gmail",
        base_url="https://gmail.googleapis.com/gmail/v1",
        auth=_api.Auth(strategy="bearer"),
        pagination=_api.Pagination(
            style="cursor",
            cursor_field="nextPageToken",
            cursor_param="pageToken",
            items_field="messages",
            page_size=100,
        ),
    )
    _api.register(_MANIFEST)


def _client() -> _api.Client:
    return _api.client(_MANIFEST)


# ---------------------------------------------------------------------------
# Support-relevant field extraction
# ---------------------------------------------------------------------------

_HEADER_NAMES = {"subject", "from", "to", "date", "cc"}


def _extract_headers(payload: dict) -> dict[str, str]:
    """Pick the few named headers from a message payload."""
    out: dict[str, str] = {}
    for h in payload.get("headers") or []:
        name = (h.get("name") or "").lower()
        if name in _HEADER_NAMES:
            out[name] = h.get("value") or ""
    return out


def _extract_body(payload: dict, *, max_chars: int = 500) -> str:
    """Walk the MIME tree and return the first readable text part (plain > html), truncated.

    Gmail nests multipart bodies arbitrarily deep; we walk breadth-first to find text/plain
    first, then text/html as a fallback. Returns "" when no text part is found.
    """
    queue: list[dict] = [payload]
    plain: str = ""
    html: str = ""
    while queue and not plain:
        node = queue.pop(0)
        mime = (node.get("mimeType") or "").lower()
        data = (node.get("body") or {}).get("data") or ""
        if data:
            try:
                text = base64.urlsafe_b64decode(data + "==").decode("utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                text = ""
            if mime == "text/plain":
                plain = text
                break
            if mime == "text/html" and not html:
                html = text
        queue.extend(node.get("parts") or [])
    body = plain or html
    if not body:
        return ""
    body = body.strip()
    if len(body) > max_chars:
        body = body[:max_chars] + "…"
    return body


def _shape_message(raw: dict) -> dict:
    """Reduce a raw messages.get response to support-relevant fields."""
    payload = raw.get("payload") or {}
    headers = _extract_headers(payload)
    body_excerpt = _extract_body(payload)
    return {
        "id": raw.get("id", ""),
        "threadId": raw.get("threadId", ""),
        "labelIds": raw.get("labelIds") or [],
        "snippet": raw.get("snippet", ""),
        "subject": headers.get("subject", ""),
        "from": headers.get("from", ""),
        "to": headers.get("to", ""),
        "date": headers.get("date", ""),
        "body_excerpt": body_excerpt,
    }


# ---------------------------------------------------------------------------
# Gmail MCP path
# ---------------------------------------------------------------------------


class WithheldError(RuntimeError):
    """Google withheld this mail from the agent (outside-organization data without approval)."""


def _use_mcp() -> bool:
    return _mcp.is_brokered(MCP_KEY)


def _mcp_tool(tool: str, arguments: dict) -> dict:
    try:
        result = _mcp.call_tool(MCP_KEY, tool, arguments)
    except _mcp.McpError as e:
        if e.code == _APPROVAL_NEEDED:
            raise WithheldError("Google withholds this message from the assistant: it comes from outside the "
                                "mailbox's organization and its owner or admin has not allowed agent access.") from e
        raise
    if not isinstance(result, dict):
        return {}
    if result.get("isError"):
        text = " ".join(b.get("text", "") for b in result.get("content") or [] if isinstance(b, dict))
        if "requires user confirmation" in text:  # the same wall as -32021 (gmailagent.NeedsApproval)
            raise WithheldError("Google withholds this message from the assistant: it comes from outside the "
                                "mailbox's organization and its owner or admin has not allowed agent access.")
        raise _mcp.McpError(f"Gmail MCP {tool} failed: {text[:300]}")
    return result.get("structuredContent") or {}


def _shape_mcp_message(m: dict) -> dict:
    to = m.get("toRecipients") or []
    body = (m.get("plaintextBody") or "").strip()
    if len(body) > 500:
        body = body[:500] + "…"
    return {
        "id": m.get("id", ""),
        "threadId": m.get("threadId", ""),
        "labelIds": m.get("labelIds") or [],
        "snippet": m.get("snippet", ""),
        "subject": m.get("subject", ""),
        "from": m.get("sender", ""),
        "to": ", ".join(to) if isinstance(to, list) else str(to),
        "date": m.get("date", ""),
        "body_excerpt": body,
    }


# Counts of threads Google left out of the last MCP search, by reason (printed by the CLI).
last_withheld: dict[str, int] = {}


def _label_terms(label_ids: list[str] | None) -> list[str]:
    """Gmail search matches labels by display name, not id (``Label_123`` matches nothing)."""
    if not label_ids:
        return []
    names = {lb["id"]: lb["name"] for lb in list_labels()}
    return ['label:"%s"' % names.get(lab, lab).replace('"', "") for lab in label_ids]


_WITHHELD = object()


def _mcp_thread_hit(thread_id: str) -> Any:
    """The newest message of one search hit; _WITHHELD when Google gates it; None when it is gone."""
    try:
        sc = _mcp_tool("get_thread", {"threadId": thread_id, "messageFormat": "MINIMAL"})
    except WithheldError:
        return _WITHHELD
    except _mcp.McpError as e:
        if e.status is not None or e.broker_code or e.unavailable:
            raise  # transport, broker or quota trouble is the whole search's, not this hit's
        return None  # this one thread (deleted since the search, …)
    msgs = sc.get("messages") or []
    if not msgs:
        return None
    shaped = _shape_mcp_message(msgs[-1])
    shaped["threadId"] = shaped["threadId"] or thread_id
    return shaped


def _mcp_list_messages(q: str, limit: int, label_ids: list[str] | None) -> list[dict]:
    # Ids-only search, then get_thread per hit: an owner's "Always allow" reaches get_thread for an unattended
    # run, but a search's own view keeps withholding outside threads unless the client declares elicitation.
    query = " ".join([q] + _label_terms(label_ids)).strip()
    last_withheld.clear()
    out: list[dict] = []
    seen: set[str] = set()
    withheld = 0
    token = ""
    pending: list[str] = []
    pages = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        while len(out) < limit:
            if not pending:  # page on while withheld or gone hits leave the result short
                if pages == 5 or (pages and not token):
                    break
                args: dict[str, Any] = {"pageSize": min(max(limit, 1), 50), "view": "THREAD_VIEW_IDS_ONLY"}
                if query:
                    args["query"] = query
                if token:
                    args["pageToken"] = token
                sc = _mcp_tool("search_threads", args)
                pages += 1
                token = sc.get("nextPageToken") or ""
                pending = [t["id"] for t in sc.get("threads") or [] if t.get("id") and t["id"] not in seen]
                seen.update(pending)
                continue
            batch, pending = pending[: limit - len(out)], pending[limit - len(out):]
            for hit in pool.map(_mcp_thread_hit, batch):
                if hit is _WITHHELD:
                    withheld += 1
                elif hit:
                    out.append(hit)
    if withheld:
        last_withheld["DATA_PROTECTION_POLICY"] = withheld
    return out[:limit]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def list_messages(
    *,
    q: str = "",
    limit: int = 20,
    label_ids: list[str] | None = None,
    user_id: str = "me",
) -> list[dict]:
    """List + hydrate messages: calls messages.list then messages.get for each result.

    Returns a list of shaped message dicts (subject, from, date, snippet, body_excerpt, …).
    ``limit`` caps the total number of hydrated messages (not just the first page). Over Gmail MCP each
    hit is the newest message of a matching thread.
    """
    if _use_mcp():
        return _mcp_list_messages(q, limit, label_ids)
    c = _client()
    query: dict[str, Any] = {"maxResults": min(limit, 500)}
    if q:
        query["q"] = q
    if label_ids:
        query["labelIds"] = label_ids

    result = c.collect(
        f"users/{user_id}/messages",
        query=query,
        max_items=limit,
    )
    ids = [m["id"] for m in result["items"] if "id" in m]
    messages = [get_message(mid, user_id=user_id) for mid in ids]
    return messages


def get_message(message_id: str, *, user_id: str = "me") -> dict:
    """Fetch and shape one message by ID (full payload, support-relevant fields only)."""
    if _use_mcp():
        return _shape_mcp_message(_mcp_tool("get_message", {"messageId": message_id}))
    c = _client()
    raw = c.get(f"users/{user_id}/messages/{message_id}", query={"format": "full"})
    return _shape_message(raw)


def get_thread(thread_id: str, *, user_id: str = "me") -> dict:
    """Fetch a thread and shape each of its messages.

    Returns ``{"id": …, "messages": [shaped_message, …]}``.
    """
    if _use_mcp():
        sc = _mcp_tool("get_thread", {"threadId": thread_id})
        msgs = [_shape_mcp_message(m) for m in sc.get("messages") or []]
        for m in msgs:
            m["threadId"] = m["threadId"] or thread_id
        return {"id": thread_id, "messages": msgs}
    c = _client()
    raw = c.get(f"users/{user_id}/threads/{thread_id}")
    shaped = [_shape_message(m) for m in (raw.get("messages") or [])]
    return {"id": thread_id, "messages": shaped}


def list_labels(*, user_id: str = "me") -> list[dict]:
    """List all labels in the mailbox. Returns id, name, type for each."""
    if _use_mcp():
        labels = _mcp_tool("list_labels", {}).get("labels") or []
        return [{"id": lb.get("labelId", ""), "name": lb.get("name", ""), "type": lb.get("labelType", "")} for lb in labels]
    c = _client()
    raw = c.get(f"users/{user_id}/labels")
    labels = raw.get("labels") or []
    return [{"id": lb.get("id", ""), "name": lb.get("name", ""), "type": lb.get("type", "")} for lb in labels]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _render_message(m: dict) -> str:
    lines = [
        f"**{m['subject'] or '(no subject)'}**",
        f"From: {m['from']}  |  Date: {m['date']}",
        f"To: {m['to']}",
        f"Labels: {', '.join(m['labelIds']) or '—'}",
        f"Snippet: {m['snippet']}",
    ]
    if m["body_excerpt"]:
        lines.append(f"\n```\n{m['body_excerpt']}\n```")
    lines.append(f"ID: `{m['id']}` · Thread: `{m['threadId']}`")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    import argparse

    p = argparse.ArgumentParser(prog="python -m lib.connectors.gmail", description="Gmail read-only grounding connector")
    sub = p.add_subparsers(dest="cmd", required=True)

    pm = sub.add_parser("messages", help="List + hydrate recent messages")
    pm.add_argument("--query", default="", help="Gmail search query (e.g. 'is:unread')")
    pm.add_argument("--limit", type=int, default=20, help="Max messages to fetch (default 20)")
    pm.add_argument("--label", action="append", dest="labels", default=[], metavar="LABEL_ID")
    pm.add_argument("--user", default="me", help="Mailbox user ID (default: me)")
    pm.add_argument("--json", action="store_true", dest="as_json")

    pg = sub.add_parser("message", help="Get one message by ID")
    pg.add_argument("id", help="Message ID")
    pg.add_argument("--user", default="me")
    pg.add_argument("--json", action="store_true", dest="as_json")

    pt = sub.add_parser("thread", help="Get all messages in a thread")
    pt.add_argument("id", help="Thread ID")
    pt.add_argument("--user", default="me")
    pt.add_argument("--json", action="store_true", dest="as_json")

    pl = sub.add_parser("labels", help="List all mailbox labels")
    pl.add_argument("--user", default="me")

    args = p.parse_args(argv)
    try:
        return _run_cli(args)
    except WithheldError as e:
        print(f"> {e}")
        return 1


def _withheld_note() -> str:
    if not last_withheld:
        return ""
    parts = ", ".join(f"{n} {reason.lower().replace('_', ' ')}" for reason, n in sorted(last_withheld.items()))
    return (f"> Google withheld matching threads from the assistant ({parts}). Mail from outside the mailbox's "
            "organization stays hidden until the mailbox owner allows outside mail in ReplyPen or the admin allows "
            "agent access.")


def _run_cli(args) -> int:
    import json
    import sys

    if args.cmd == "messages":
        msgs = list_messages(q=args.query, limit=args.limit, label_ids=args.labels or None, user_id=args.user)
        if args.as_json:
            print(json.dumps(msgs, indent=2, default=str))
            if note := _withheld_note():
                print(note, file=sys.stderr)  # stdout stays parseable JSON
        else:
            print(f"# Gmail messages ({len(msgs)})\n")
            if note := _withheld_note():
                print(note + "\n")
            for m in msgs:
                print(_render_message(m))
                print()

    elif args.cmd == "message":
        m = get_message(args.id, user_id=args.user)
        if args.as_json:
            print(json.dumps(m, indent=2, default=str))
        else:
            print(_render_message(m))

    elif args.cmd == "thread":
        t = get_thread(args.id, user_id=args.user)
        if args.as_json:
            print(json.dumps(t, indent=2, default=str))
        else:
            print(f"# Thread `{t['id']}` — {len(t['messages'])} message(s)\n")
            for m in t["messages"]:
                print(_render_message(m))
                print("---")

    elif args.cmd == "labels":
        labels = list_labels(user_id=args.user)
        print("# Gmail labels\n")
        for lb in labels:
            print(f"- `{lb['id']}` **{lb['name']}** ({lb['type']})")

    return 0
