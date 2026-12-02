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
