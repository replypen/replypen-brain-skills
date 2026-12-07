"""Capture a tenant's current public website: the input for a recognisable "2026 refresh" preview.

Why: the preview must keep the tenant's own words, photos, logo, colours and fonts so they recognise it at
a glance. This dumps all of that deterministically, so the build agent works from files instead of guessing.

    uv run python <kit>/skills/website-kickstart/scripts/capture_site.py https://www.example.be \
        --out /tmp/site-capture/<slug> [--max-pages 12] [--no-screenshots]

Writes into --out:
  pages/<slug>.html + pages/<slug>.md   raw HTML and readable text per same-origin page (nav depth 1)
  img/<name>                            every <img>/CSS background image on those pages (same site CDN or origin)
  style.json                            colour + font-family frequencies from the linked stylesheets, nav labels
  shots/<slug>-1280.png, -390.png       headless Chrome full-height screenshots (skipped with --no-screenshots)
  capture.json                          index: page url -> files, image url -> file
GET only, no forms, no cookies. Public content; still keep it out of published material without the tenant's OK.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import html
import json
import re
import shutil
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Safari/605.1.15"  # an outdated Chrome string is dropped by SiteGround-style bot filters
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
SKIP_EXT = re.compile(r"\.(pdf|zip|docx?|xlsx?|mp4|mp3)(\?|$)", re.I)
IMG_EXT = re.compile(r"\.(jpe?g|png|svg|webp|gif|avif)(\?|$)", re.I)


def fetch(url: str, attempts: int = 3) -> bytes:
    for attempt in range(attempts):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read()
        except Exception:  # noqa: BLE001 - CDNs drop the odd request; the last failure propagates
            if attempt == attempts - 1:
                raise
            time.sleep(1 + attempt)
    raise AssertionError("unreachable")


def slug_for(url: str) -> str:
    path = urllib.parse.urlparse(url).path.strip("/")
    return re.sub(r"[^a-z0-9]+", "-", path.lower()).strip("-") or "home"


def page_text(raw: str) -> str:
    body = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", "", raw, flags=re.S | re.I)
    body = re.sub(r"<(h[1-4])[^>]*>", lambda m: "\n\n" + "#" * int(m.group(1)[1]) + " ", body, flags=re.I)
    body = re.sub(r"<(br|/p|/li|/div|/h[1-6]|/tr)[^>]*>", "\n", body, flags=re.I)
    body = re.sub(r"<li[^>]*>", "\n- ", body, flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", " ", body))
    lines = [re.sub(r"[ \t\xa0]+", " ", ln).strip() for ln in text.splitlines()]
    out, blank = [], False
    for ln in lines:
        if ln:
            out.append(ln)
            blank = False
        elif not blank:
            out.append("")
            blank = True
    return "\n".join(out).strip() + "\n"


def same_site_links(raw: str, base: str) -> list[str]:
    host = urllib.parse.urlparse(base).netloc
    seen = []
    for href in re.findall(r"""href=["']([^"'#]+)["']""", raw):
        url = urllib.parse.urljoin(base, html.unescape(href))
        parsed = urllib.parse.urlparse(url)
        if parsed.netloc != host or SKIP_EXT.search(parsed.path) or "." in parsed.path.rsplit("/", 1)[-1]:
            continue
        clean = parsed._replace(query="", fragment="").geturl().rstrip("/") or url
        if clean not in seen:
            seen.append(clean)
    return seen


def image_urls(raw: str, base: str) -> list[str]:
    found = re.findall(r"""(?:src|data-src|href)=["']([^"']+)["']""", raw) + re.findall(r"url\(['\"]?([^'\")]+)", raw)
    found += [u.split()[0] for s in re.findall(r"""srcset=["']([^"']+)["']""", raw) for u in s.split(",") if u.strip()]
    urls = []
    for u in found:
        full = urllib.parse.urljoin(base, html.unescape(u.strip()))
        if IMG_EXT.search(full) and "favicon" not in full and "safari-pinned" not in full and full not in urls:
            urls.append(full)
    return urls


def style_summary(pages_raw: list[str], base: str) -> dict:
    colours, fonts = collections.Counter(), collections.Counter()
    css_urls = []
    for raw in pages_raw:
        for href in re.findall(r"""<link[^>]+href=["']([^"']+\.css[^"']*)["']""", raw):
            full = urllib.parse.urljoin(base, html.unescape(href))
            if full not in css_urls:
                css_urls.append(full)
    for url in css_urls:
        try:
            css = fetch(url).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001 - one broken stylesheet must not stop the capture
            continue
        colours.update(c.lower() for c in re.findall(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b", css))
        fonts.update(f.strip().strip("'\"") for f in re.findall(r"font-family:\s*([^;}]+)", css))
    return {
        "stylesheets": css_urls,
        "colours": colours.most_common(16),
        "fonts": fonts.most_common(8),
        "google_fonts": sorted({m for raw in pages_raw for m in re.findall(r"fonts\.googleapis\.com/css2?\?family=([^\"&]+)", raw)}),
    }


def screenshot(url: str, out: Path, width: int) -> None:
    if not Path(CHROME).exists():
        return
    profile = tempfile.mkdtemp(prefix="capture-chrome-")
    try:
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={profile}",
                        f"--window-size={width},2600", f"--screenshot={out}", url],
                       check=False, timeout=90, capture_output=True)
    finally:
        shutil.rmtree(profile, ignore_errors=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--max-pages", type=int, default=12)
    ap.add_argument("--no-screenshots", action="store_true")
    a = ap.parse_args()

    out: Path = a.out
    for sub in ("pages", "img", "shots"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    start = a.url.rstrip("/")
    home = fetch(start).decode("utf-8", "replace")
    queue = [start] + [u for u in same_site_links(home, start) if u != start]
    index: dict = {"start": start, "pages": {}, "images": {}}
    raws = []
    for url in queue[: a.max_pages]:
        try:
            raw = home if url == start else fetch(url).decode("utf-8", "replace")
        except Exception as err:  # noqa: BLE001
            index["pages"][url] = {"error": str(err)}
            continue
        slug = slug_for(url)
        raws.append(raw)
        (out / "pages" / f"{slug}.html").write_text(raw)
        title = re.search(r"<title>(.*?)</title>", raw, re.S | re.I)
        (out / "pages" / f"{slug}.md").write_text(f"<!-- {url} -->\n" + page_text(raw))
        index["pages"][url] = {"slug": slug, "title": html.unescape(title.group(1).strip()) if title else ""}
        for img in image_urls(raw, url):
            if img in index["images"]:
                continue
            name = Path(urllib.parse.urlparse(img).path).name
            name = re.sub(r"[^A-Za-z0-9._-]+", "-", urllib.parse.unquote(name)).lower()
            if (out / "img" / name).exists():
                name = hashlib.sha1(img.encode()).hexdigest()[:6] + "-" + name
            try:
                (out / "img" / name).write_bytes(fetch(img))
                index["images"][img] = name
            except Exception:  # noqa: BLE001
                index["images"][img] = None
        if not a.no_screenshots:
            for width in (1280, 390):
                screenshot(url, out / "shots" / f"{slug}-{width}.png", width)
    nav = re.findall(r"""<a[^>]+href=["']([^"']+)["'][^>]*>\s*([^<]{2,40}?)\s*</a>""", home)
    style = style_summary(raws, start) | {"nav": list(dict.fromkeys((t.strip(), h) for h, t in nav))[:20]}
    (out / "style.json").write_text(json.dumps(style, indent=2, ensure_ascii=False))
    (out / "capture.json").write_text(json.dumps(index, indent=2, ensure_ascii=False))
    ok = sum(1 for p in index["pages"].values() if "slug" in p)
    imgs = sum(1 for v in index["images"].values() if v)
    print(f"captured {ok} pages, {imgs} images, colours {[c for c, _ in style['colours'][:6]]}, "
          f"fonts {[f for f, _ in style['fonts'][:3]]} → {out}")


if __name__ == "__main__":
    main()
