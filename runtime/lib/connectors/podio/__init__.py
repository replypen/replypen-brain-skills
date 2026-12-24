"""Podio connector: read ONE app (fields, filtered items, text search) through the host broker.

The host holds the credential and binds every path to the connected app, so there is no token here and
no way to reach another app. The app id is not a secret: it arrives in the connection's help line, and
callers pass it (or set ``PODIO_APP_ID``).

CLI:
    python -m lib.connectors.podio --app-id 300 fields
    python -m lib.connectors.podio --app-id 300 items --filter '{"start-date":{"from":"2027-05-01"}}' [--limit 50]
    python -m lib.connectors.podio --app-id 300 search "Jane Doe"
"""

from __future__ import annotations

import argparse
import json
from typing import Any

from lib import api

PAGE = 100


def _client() -> api.Client:
    client = api.client(api.load_manifests()["podio"])
    if not client.manifest.brokered:
        raise RuntimeError("Podio is not connected in this run")
    return client


def fields(app_id: int | str, *, client: api.Client | None = None) -> list[dict]:
    """Active fields: external_id, label, type and (category fields) options."""
    app = (client or _client()).get(f"/app/{int(app_id)}")
    out = []
    for f in app.get("fields") or []:
        if f.get("status") != "active":
            continue
        config = f.get("config") or {}
        options = (config.get("settings") or {}).get("options") or [] if f["type"] == "category" else []
        out.append({
            "external_id": f["external_id"], "label": config.get("label") or "", "type": f["type"],
            "options": [o["text"] for o in options if o.get("status", "active") == "active"],
        })
    return out


def items(app_id: int | str, filters: dict | None = None, *, limit: int = 500, page_size: int = PAGE,
          client: api.Client | None = None) -> dict[str, Any]:
    """Matching items, oldest first: ``{"items", "total", "incomplete"}``. ``incomplete`` is True when
    Podio counted more matches than were returned; a caller must not read that as "nothing else".
    ``page_size`` up to 500 spends fewer of the 250 item calls an hour; keep a page under the broker's 20 MB."""
    client = client or _client()
    seen: dict[int, dict] = {}
    total, offset = 0, 0
    while True:
        size = min(page_size, limit - offset)
        page = client.post(f"/item/app/{int(app_id)}/filter/", json={
            "filters": filters or {}, "sort_by": "created_on", "sort_desc": False,
            "limit": size, "offset": offset, "remember": False,
        })
        total = int(page["filtered"])
        for item in page["items"]:
            seen[item["item_id"]] = item
        offset += size
        if offset >= min(total, limit) or not page["items"]:
            break
    return {"items": list(seen.values()), "total": total, "incomplete": len(seen) < total}


def search(app_id: int | str, text: str, *, limit: int = 20, client: api.Client | None = None) -> list[int]:
    """Ids of items whose title, fields or linked titles mention ``text``, best match first."""
    body = (client or _client()).get(f"/search/app/{int(app_id)}/v2", query={"query": text, "limit": limit})
    ids: list[int] = []
    for hit in body.get("results") or []:
        # A comment or file hit names the item it hangs on; an item hit is the item itself.
        ref = hit.get("id") if hit.get("type") == "item" else (hit.get("item") or {}).get("item_id")
        if ref and ref not in ids:
            ids.append(ref)
    return ids


def value(field: dict) -> Any:
    """A field as plain data: scalar, list when multiple; a date is ``{"start", "end"}`` (ISO days)."""
    out: list[Any] = []
    for v in field.get("values") or []:
        raw = v.get("value")
        if field.get("type") == "date" or (raw is None and "start" in v):
            start = (v.get("start") or "")[:10]
            out.append({"start": start, "end": (v.get("end") or v.get("start") or "")[:10]})
        elif isinstance(raw, dict):
            out.append(raw.get("text") or raw.get("title") or raw.get("name") or raw.get("item_id"))
        else:
            out.append(raw)
    return out[0] if len(out) == 1 else out or None


def main(argv: list[str] | None = None) -> int:
    import os

    parser = argparse.ArgumentParser(prog="python -m lib.connectors.podio", description="Read one Podio app.")
    parser.add_argument("--app-id", default=os.environ.get("PODIO_APP_ID"), help="the connected app id")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("fields", help="field ids, types and category options")
    ip = sub.add_parser("items", help="items matching a Podio filter")
    ip.add_argument("--filter", default="{}", help="Podio filter JSON, keyed by field external_id")
    ip.add_argument("--limit", type=int, default=30)
    sp = sub.add_parser("search", help="items mentioning a text")
    sp.add_argument("text")
    args = parser.parse_args(argv)
    if not args.app_id:
        parser.error("--app-id is required (the connection's help line shows it)")

    client = _client()
    if args.cmd == "fields":
        for f in fields(args.app_id, client=client):
            options = f" ({', '.join(f['options'])})" if f["options"] else ""
            print(f"- `{f['external_id']}` {f['type']}: {f['label']}{options}")
        return 0
    if args.cmd == "search":
        ids = search(args.app_id, args.text, client=client)
        try:
            found = items(args.app_id, {"item_id": ids}, client=client) if ids else {"items": [], "incomplete": False, "total": 0}
        except api.ApiError as e:
            if e.status != 403:
                raise
            print("Matching items (a linked app: search only, items cannot be opened): " + ", ".join(map(str, ids)))
            return 0
    else:
        found = items(args.app_id, json.loads(args.filter), limit=args.limit, client=client)
    for item in found["items"]:
        cells = {f["external_id"]: value(f) for f in item.get("fields") or []}
        print(f"- `{item['item_id']}` {item.get('title') or '?'}: {json.dumps(cells, ensure_ascii=False)}")
    if not found["items"]:
        print("(no items)")
    if found["incomplete"]:
        print(f"\n_(partial: {len(found['items'])} of {found['total']} shown)_")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
