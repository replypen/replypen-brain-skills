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
