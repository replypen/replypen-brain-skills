#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10"]
# ///
"""Publish an old-vs-new report (ui-compare output) on an unlisted, noindex web address for a non-technical reader.

    uv run $KIT/scripts/publish_report.py <report dir> --org dentai-org --slug iserna   # prints the URL
    … --dry-run      # only build <report dir>/web/ (look at it locally)
    … --teardown     # delete the Worker; the address stops working
    uv run $KIT/scripts/publish_report.py <page.html> --org dentai-org --slug iserna-vindbaarheid   # one self-contained page

One Cloudflare Worker per report on the company's sites account (hosting.json, same deploy token as the sites):
`report-<slug>-<random>.<SUB>.workers.dev`. The random part is the only secret: nothing links to it, workers.dev
has a wildcard certificate (no name in certificate logs), and every page says noindex. A republish reuses the name
in `<report dir>/published.json`, so a link already sent keeps working. Images are separate WebP files, lazy-loaded:
a phone shows the first rows at once instead of downloading one 5 MB page.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import secrets
import shutil
import string
import subprocess
import sys
from pathlib import Path

HOSTING = Path(__file__).resolve().parents[1] / "hosting.json"
WIDTH = 1600  # wide enough to read when zoomed
QUALITY = 80
NOINDEX = '<meta name="robots" content="noindex, nofollow">'
HEADERS = "/*\n  X-Robots-Tag: noindex, nofollow\n  Referrer-Policy: no-referrer\n  Cache-Control: no-cache\n"


def webp(src: Path, dst: Path) -> None:
    from PIL import Image
    with Image.open(src) as im:
        im = im.convert("RGB")
        if im.width > WIDTH:
            im = im.resize((WIDTH, round(im.height * WIDTH / im.width)), Image.LANCZOS)
        im.save(dst, "WEBP", quality=QUALITY, method=6)


def build(report: Path, web: Path, page_file: Path | None = None) -> int:
    """<report>/index.html (relative image links) → web/index.html + web/img/*.webp; returns the image count.
    page_file: one self-contained page (a findability report) instead of a ui-compare folder."""
    page = (page_file or report / "index.html").read_text()
    shutil.rmtree(web, ignore_errors=True)
    (web / "img").mkdir(parents=True)
    done: dict[str, str] = {}

    def swap(m: re.Match) -> str:
        attr, rel = m.group(1), html.unescape(m.group(2))
        if rel.startswith(("data:", "http:", "https:", "/", "#")):
            return m.group(0)
        if rel not in done:
            src = report / rel
            if not src.is_file():
                sys.exit(f"missing image {src}")
            name = re.sub(r"[^a-z0-9-]+", "-", Path(rel).with_suffix("").as_posix().lower()).strip("-") + ".webp"
            webp(src, web / "img" / name)
            done[rel] = f"img/{name}"
        return f'{attr}="{done[rel]}"'

    # image sources, and links to a full image (the report's zoom links, its no-JavaScript fallback)
    page = re.sub(r'\b(src|href)="([^"]+?\.(?:png|jpe?g|webp|gif))"', swap, page, flags=re.I)
    page = page.replace('<meta charset="utf-8">', '<meta charset="utf-8">' + NOINDEX, 1)
    (web / "index.html").write_text(page)
    (web / "_headers").write_text(HEADERS)
    (web / "robots.txt").write_text("User-agent: *\n")  # no Disallow: a blocked crawler never sees the noindex
    return len(done)


def token_from_file(path: str, name: str) -> str:
    p = Path(path).expanduser() if path else None
    if not p or not p.is_file():
        return ""
    for line in p.read_text().splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and key.removeprefix("export ").strip() == name:
            return value.strip().strip('"').strip("'")
    return ""


def worker_name(report: Path, slug: str) -> str:
    rec = report / "published.json"
    if rec.is_file():
        return json.loads(rec.read_text())["worker"]
    clean = re.sub(r"[^a-z0-9-]+", "-", slug.lower()).strip("-")[:30]
    alphabet = string.ascii_lowercase + string.digits
    return f"report-{clean}-{''.join(secrets.choice(alphabet) for _ in range(12))}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("report", type=Path, help="ui-compare --out directory (holds index.html), or one self-contained .html page")
    ap.add_argument("--org", required=True, help="hosting.json key, e.g. dentai-org or kampadmin")
    ap.add_argument("--slug", required=True, help="tenant slug, part of the address")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--teardown", action="store_true")
    args = ap.parse_args()

    org = json.loads(HOSTING.read_text())[args.org]
    report = args.report.resolve()
    page_file = report if report.is_file() else None
    if page_file:  # state and the built folder sit next to the page, named after it
        report = report.parent / f"{report.stem}.published"
        report.mkdir(exist_ok=True)
    name = worker_name(report, args.slug)
    url = f"https://{name}.{org['workers_subdomain']}.workers.dev/"
    env_name = org["deploy_token_env"]
    token = os.environ.get(env_name) or token_from_file(org.get("deploy_token_file", ""), env_name)
    env = {**os.environ, "CLOUDFLARE_API_TOKEN": token, "CLOUDFLARE_ACCOUNT_ID": org["account_id"]}
    wrangler = ["pnpm", "dlx", "wrangler@4"]

    if args.teardown:
        if not token:
            sys.exit(f"{env_name} is not set on this machine")
        subprocess.run([*wrangler, "delete", "--name", name, "--force"], env=env, check=True)
        (report / "published.json").unlink(missing_ok=True)
        print(f"deleted {url}")
        return 0

    web = report / "web"
    count = build(report, web, page_file)
    print(f"built {web} ({count} images)")
    if args.dry_run:
        return 0
    if not token:
        sys.exit(f"{env_name} is not set on this machine")
    subprocess.run([*wrangler, "deploy", "--name", name, "--assets", str(web), "--compatibility-date", "2026-11-01"],
                   env=env, check=True)
    (report / "published.json").write_text(json.dumps({"worker": name, "url": url, "org": args.org}, indent=1) + "\n")
    print(url)
    return 0


if __name__ == "__main__":
    sys.exit(main())
