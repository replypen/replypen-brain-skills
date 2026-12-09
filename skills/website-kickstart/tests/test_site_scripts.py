import importlib.util
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_capture_text_links_and_images():
    cap = _load("capture_site")
    raw = """<html><head><title>T</title><style>.x{}</style></head><body>
      <h1>Over ons</h1><p>Eerste&nbsp;zin.</p><ul><li>Een</li></ul>
      <a href='/team'>Team</a> <a href="https://other.be/x">x</a> <a href="/doc.pdf">pdf</a>
      <img src='https://cdn.example/logo.svg?v=1'><div style='background-image: url("https://cdn.example/a.jpg?q")'></div>
    </body></html>"""
    text = cap.page_text(raw)
    assert "# Over ons" in text and "Eerste zin." in text and "- Een" in text
    assert cap.same_site_links(raw, "https://www.example.be") == ["https://www.example.be/team"]
    assert cap.image_urls(raw, "https://www.example.be") == ["https://cdn.example/logo.svg?v=1", "https://cdn.example/a.jpg?q"]
    assert cap.slug_for("https://www.example.be/") == "home"


def test_shoot_hook_contract(tmp_path):
    shoot = _load("shoot")
    assert shoot.slug("/kampen/zomer 2027/") == "kampen-zomer-2027" and shoot.slug("/") == "home"
    good = tmp_path / "good.py"
    good.write_text("def check(page, path, width, shot):\n    return [f'{path} @{width}: seen']\n")
    assert shoot.load_hook(good)(None, "/", 390, tmp_path / "home-390") == ["/ @390: seen"]
    bad = tmp_path / "bad.py"
    bad.write_text("x = 1\n")
    with pytest.raises(SystemExit, match="defines no check"):
        shoot.load_hook(bad)


def test_publish_report_builds_a_noindex_page_with_webp_images(tmp_path):
    pytest.importorskip("PIL")
    from PIL import Image
    pub = _load("publish_report")
    report = tmp_path / "r"
    (report / "before").mkdir(parents=True)
    Image.new("RGB", (2000, 100), "red").save(report / "before" / "1-hero.png")
    (report / "index.html").write_text('<!doctype html><meta charset="utf-8"><img src="before/1-hero.png">'
                                       '<a class="zoom" href="before/1-hero.png"><img src="before/1-hero.png"></a>'
                                       '<img src="data:image/png;base64,x"><a href="#r2">2</a>')
    assert pub.build(report, report / "web") == 1  # the same image three times: converted once
    page = (report / "web" / "index.html").read_text()
    assert 'name="robots" content="noindex, nofollow"' in page and page.count('src="img/before-1-hero.webp"') == 2
    assert 'href="img/before-1-hero.webp"' in page and 'href="#r2"' in page  # zoom links work without JavaScript
    with Image.open(report / "web" / "img" / "before-1-hero.webp") as im:
        assert im.width == 1600
    assert "X-Robots-Tag: noindex" in (report / "web" / "_headers").read_text()
    assert "Disallow" not in (report / "web" / "robots.txt").read_text()
    assert pub.worker_name(report, "De Kies!").startswith("report-de-kies-")
    single = tmp_path / "score.html"
    single.write_text('<!doctype html><meta charset="utf-8"><p>81 → 99</p>')
    assert pub.build(tmp_path, tmp_path / "web2", single) == 0
    assert "noindex" in (tmp_path / "web2" / "index.html").read_text()


def test_proposal_page_puts_before_after_up_front_and_zooms_computer_and_phone(tmp_path):
    pytest.importorskip("PIL")
    import json
    from PIL import Image
    page = _load("proposal_page")
    for name, size in (("a-d.jpg", (1280, 800)), ("a-p.jpg", (780, 1688)), ("a-full.jpg", (2560, 6000)),
                       ("a-pfull.jpg", (780, 9000)), ("b-d.jpg", (1280, 800)), ("b-p.jpg", (780, 1688)),
                       ("b-full.jpg", (2560, 5000)), ("old.png", (1280, 800)), ("new.png", (1280, 800))):
        Image.new("RGB", size, "white").save(tmp_path / name)
    (tmp_path / "scores.json").write_text(json.dumps([
        {"totals": {"google": 60, "ai": 50}, "speed": {"source": "lh", "score": .8, "lcp_s": 2.8, "mb": 1.1}},
        {"totals": {"google": 90, "ai": 95}, "speed": {"source": "lh", "score": .99, "lcp_s": 2.1, "mb": .2}}]))
    direction = lambda L, n, **kw: {"letter": L, "name": n, "url": f"https://{L.lower()}.example/", "pitch": "p",
                                    "desktop": f"{L.lower()}-d.jpg", "phone": f"{L.lower()}-p.jpg",
                                    "full": f"{L.lower()}-full.jpg", **kw}
    spec = {"tenant": "Praktijk Test", "by": "Acme", "lang": "nl", "layout": "primary", "brand": "#00505b",
            "directions": [direction("A", "Vertrouwd", phone_full="a-pfull.jpg"), direction("B", "Gezichten")],
            "before_after": {"url": "https://report.example/", "before_desktop": "old.png", "after_desktop": "new.png",
                             "changes": [{"title": "Menu", "note": "n", "row": 2}]},
            "findability": {"scores": "scores.json", "url": "https://fx.example/"},
            "credit": {"html": "{%- comment -%} Acme-regel: niet wijzigen. {%- endcomment -%}\n<div class=\"made-by\">x</div>"}}
    (tmp_path / "proposal.json").write_text(json.dumps(spec))
    html = page.build(tmp_path / "proposal.json", tmp_path / "out", "").read_text()
    # the before/after report is a second call to action beside the site itself, and a button below its changes
    assert '<a class="btn-alt big" href="https://report.example/"' in html and '<a class="btn" href="https://report.example/"' in html
    assert html.index('id="fx-t"') < html.index('id="ba-t"')  # the measured gain right under the proposal
    # zoom: computer and phone panes when a phone page exists; the phone mockup opens the phone pane
    assert 'data-view="phone" aria-label="Vergroot de gsm-versie: Ons voorstel: Vertrouwd"' in html
    assert html.count('data-pane="phone"') == 1 and html.count('data-pane="desktop"') == 2  # B has no phone page
    assert 'class="m-btn" data-full="full-b" data-view="desktop"' in html  # its phone thumbnail still zooms
    with Image.open(tmp_path / "out" / "img" / "a-full.webp") as im:
        assert im.width == 2560  # sharp on a 2x screen
    assert 'width="1280" height="3000"' in html  # laid out at its CSS size
    assert "comment" not in html and '<div class="made-by">x</div>' in html  # the credit, without template syntax
    assert "Vindbaar in AI‑assistenten" in html  # never breaks at its hyphen
