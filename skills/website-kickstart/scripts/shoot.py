"""Screenshot site pages at phone and desktop width; flag non-200, horizontal overflow and console/CSP errors.

Why: a refreshed tenant site is judged by eye (tenant, owner, a UI council, the Loom) and must hold at 390 px.
Headless Chrome's --window-size cannot go below ~500 px, so this uses Playwright with real mobile emulation.

    uv run --with playwright python <kit>/skills/website-kickstart/scripts/shoot.py \
        http://localhost:8787 / /contact /locaties --out /tmp/site-shots [--map /locaties] [--gallery] \
        [--hook <company skill>/scripts/<embed>_check.py] [--widths 390,1280]

Per page and width: <out>/<slug>-<width>.png (full page). --map PATH scrolls that page (clicking a "kaart"/"map"
button if any) and requires a MapLibre/Mapbox canvas; --gallery opens the first `.gallery-item` lightbox
(<slug>-<width>-lightbox.png). --hook FILE (repeatable) is the company's embed check (booking widget, agenda): a
Python file defining `check(page, path, width, shot) -> list[str]`, called after the full-page screenshot;
`shot` is the screenshot path prefix (`<out>/<slug>-<width>`), the return value is a list of problems.
Exit 1 when any page is not 200, overflows horizontally, logs a console error / CSP violation, or a check fails.
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from pathlib import Path


def slug(path: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", path.lower()).strip("-") or "home"


def load_hook(file: Path):
    spec = importlib.util.spec_from_file_location(f"shoot_hook_{file.stem}", file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not callable(getattr(mod, "check", None)):
        raise SystemExit(f"--hook {file}: defines no check(page, path, width, shot)")
    return mod.check


def check_map(page, path: str, width: int, shot: Path) -> list[str]:
    for _ in range(0, page.evaluate("document.body.scrollHeight"), 600):  # lazy maps load near the viewport
        page.mouse.wheel(0, 600)
        page.wait_for_timeout(100)
    button = page.get_by_role("button", name=re.compile("kaart|map", re.I))  # click-to-load maps
    if button.count() and button.first.is_visible():
        button.first.click()
    try:
        canvas = page.locator("canvas.maplibregl-canvas, canvas.mapboxgl-canvas").first
        canvas.wait_for(timeout=8000)
        canvas.scroll_into_view_if_needed()
        page.wait_for_timeout(1500)  # tiles
        page.screenshot(path=f"{shot}-map.png")
    except Exception:
        return [f"{path} @{width}: no map canvas (token URL restriction? CSP? consent?)"]
    return []


def check_gallery(page, path: str, width: int, shot: Path) -> list[str]:
    if not page.locator(".gallery-item").count():
        return []
    page.locator(".gallery-item").first.click()
    page.wait_for_timeout(400)
    problems = [] if page.evaluate("!!document.querySelector('dialog.lightbox[open]')") else [
        f"{path} @{width}: gallery click did not open the lightbox"]
    page.screenshot(path=f"{shot}-lightbox.png")
    page.keyboard.press("Escape")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base")
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--widths", default="390,1280")
    ap.add_argument("--map", metavar="PATH", help="the page that must show a map canvas, e.g. /locaties")
    ap.add_argument("--gallery", action="store_true", help="open the first .gallery-item lightbox and screenshot it")
    ap.add_argument("--hook", type=Path, action="append", default=[], help="company embed check file (repeatable)")
    a = ap.parse_args()
    hooks = [load_hook(f) for f in a.hook]
    from playwright.sync_api import sync_playwright

    a.out.mkdir(parents=True, exist_ok=True)
    problems: list[str] = []
    origin = a.base.rstrip("/")
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for width in (int(w) for w in a.widths.split(",")):
            mobile = width < 700
            ctx = browser.new_context(viewport={"width": width, "height": 844 if mobile else 900},
                                      device_scale_factor=2 if mobile else 1, is_mobile=mobile, has_touch=mobile)
            for path in a.paths:
                page = ctx.new_page()
                errors: list[str] = []
                # Only our own page's errors: Turnstile's iframe logs CSP noise from its own origin.
                page.on("console", lambda m, e=errors: e.append(m.text)
                        if m.type == "error" and (m.location or {}).get("url", "").startswith(origin) else None)
                resp = page.goto(origin + path, wait_until="load")
                page.wait_for_timeout(800)  # fonts + widget; networkidle never settles with Turnstile
                shot = a.out / f"{slug(path)}-{width}"
                if not resp or resp.status != 200:
                    problems.append(f"{path} @{width}: HTTP {resp.status if resp else 'none'}")
                over = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                if over > 1:
                    wide = page.evaluate("""() => [...document.querySelectorAll('body *')]
                        .filter(e => e.getBoundingClientRect().right > window.innerWidth + 1)
                        .slice(0, 5).map(e => e.tagName.toLowerCase() + '.' + [...e.classList].join('.'))""")
                    problems.append(f"{path} @{width}: {over}px horizontal overflow, e.g. {wide}")
                problems += [f"{path} @{width}: console error: {e}" for e in errors]
                page.screenshot(path=f"{shot}.png", full_page=True)
                for check in hooks:
                    problems += check(page, path, width, shot)
                if a.map == path:
                    problems += check_map(page, path, width, shot)
                if a.gallery:
                    problems += check_gallery(page, path, width, shot)
                page.close()
            ctx.close()
        browser.close()
    print("\n".join(problems) if problems else f"ok: {len(a.paths)} pages × {a.widths} → {a.out}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
