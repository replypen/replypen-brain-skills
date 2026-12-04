"""made_by.py: the build check passes on an intact site and fails on each way to drop or restyle the line."""

from __future__ import annotations

import importlib.util
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "made_by.py"
SPEC = importlib.util.spec_from_file_location("made_by", SCRIPT)
assert SPEC and SPEC.loader
mb = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mb)

KA = mb.line_for("kampadmin")
PAGE = f"<html><head>{mb.LINK}</head><body><footer></footer>\n{KA.html}\n</body></html>\n"


def site(root: Path, layout: str) -> Path:
    (root / "_layouts").mkdir()
    (root / "_layouts/default.html").write_text(layout)
    (root / "build.sh").write_text("pnpm exec eleventy\n")
    (root / "AGENTS.md").write_text("# Site\n")
    return root


class MadeByCheckTest(unittest.TestCase):
    def check(self, page=PAGE, css=KA.css, extra_css="", exempt=False, line=KA):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "_site/assets").mkdir(parents=True)
            (root / "_site/index.html").write_text(page)
            (root / "_site/assets/made-by.css").write_text(css)
            (root / "_site/assets/style.css").write_text("body{margin:0}\n" + extra_css)
            if exempt:
                (root / ".made-by-exempt").write_text("test\n")
            (root / "check.sh").write_text("set -euo pipefail\n" + line.check)
            return subprocess.run(["bash", "check.sh"], cwd=root, capture_output=True, text=True)

    def test_intact_site_passes(self):
        r = self.check()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok op 1 pagina's", r.stdout)

    def test_each_way_to_drop_or_restyle_fails(self):
        cases = {
            "removed": PAGE.replace(KA.html, ""),
            "reworded": PAGE.replace("via <a", "met <a"),
            "no stylesheet": PAGE.replace(mb.LINK, ""),
            "inline override": PAGE.replace("</head>", "<style>.made-by{display:none}</style></head>"),
        }
        for name, page in cases.items():
            with self.subTest(name):
                r = self.check(page=page)
                self.assertEqual(r.returncode, 1, name)
                self.assertIn("index.html", r.stderr)
        r = self.check(css=KA.css.replace("#f3f4f6", "#fff"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("assets/made-by.css", r.stderr)
        r = self.check(extra_css=".made-by{display:none}\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("assets/style.css", r.stderr)

    def test_exempt_site_skips_the_check(self):
        self.assertEqual(self.check(page=PAGE.replace(KA.html, ""), exempt=True).returncode, 0)

    def test_dentai_line_per_language_and_its_own_check(self):
        self.assertEqual(mb.line_for("dentai").text, "Gemaakt met ❤ door DentAI")
        self.assertEqual(mb.line_for("dentai", "fr-BE").text, "Réalisé avec ❤ par DentAI")
        self.assertEqual(mb.line_for("dentai", "de").text, "Gemaakt met ❤ door DentAI")  # unknown → default
        self.assertFalse(mb.applies_to("acme"))
        self.assertIn("background:transparent", mb.line_for("dentai").css)  # DentAI's own quiet look
        self.assertIn("#f3f4f6", KA.css)
        for _, variants in mb.OWNERS.values():
            for html in variants.values():
                self.assertNotIn("'", html)  # build.sh single-quotes it
        da = mb.line_for("dentai", "fr")
        page = f"<html><head>{mb.LINK}</head><body>\n{da.html}\n</body></html>\n"
        self.assertEqual(self.check(page=page, css=da.css, line=da).returncode, 0)
        r = self.check(page=page.replace(da.html, mb.line_for("dentai").html), css=da.css, line=da)
        self.assertEqual(r.returncode, 1)
        self.assertIn("DentAI-regel", r.stderr)

    def test_apply_picks_the_layout_language_and_skips_past_an_unless(self):
        with tempfile.TemporaryDirectory() as d:
            root = site(Path(d), '<html lang="fr-BE"><head>\n</head>\n<body>\n'
                                 '  {%- unless bare %}{% include "footer.html" %}{% endunless %}\n</body>\n')
            mb.apply(root, "dentai")
            self.assertIn("Réalisé avec", (root / "_includes/made-by.html").read_text())
            self.assertIn('{% include "footer.html" %}{% endunless %}\n  {% include "made-by.html" %}\n',
                          (root / "_layouts/default.html").read_text())
            self.assertIn("## DentAI-regel", (root / "AGENTS.md").read_text())
            self.assertEqual(mb.apply(root, "dentai"), [])
            self.assertEqual(mb.apply(root, "dentai", "nl"), ["_includes/made-by.html", "build.sh", "AGENTS.md"])

    def test_apply_is_idempotent_and_refreshes_in_place(self):
        with tempfile.TemporaryDirectory() as d:
            root = site(Path(d), "<head>\n</head>\n<body>\n  {% include footer.html %}\n</body>\n")
            self.assertEqual(len(mb.apply(root)), 5)
            self.assertEqual(mb.apply(root), [])
            layout = (root / "_layouts/default.html").read_text()
            self.assertIn("  {% include footer.html %}\n  {% include made-by.html %}\n", layout)

            # A changed source re-applied refreshes the build.sh block and the AGENTS.md section in place,
            # keeping what surrounds them.
            (root / "build.sh").write_text((root / "build.sh").read_text() + "pnpm exec pagefind --site _site\n")
            (root / "AGENTS.md").write_text((root / "AGENTS.md").read_text() + "\n## Later\n\nblijft.\n")
            self.assertEqual(mb.apply(root), [])
            new_css = mb.CSS_RULES.replace("#f3f4f6", "#eeeeee")
            with unittest.mock.patch.object(mb, "CSS_RULES", new_css):
                self.assertEqual(sorted(mb.apply(root)), ["assets/made-by.css", "build.sh"])
                build = (root / "build.sh").read_text()
                self.assertEqual(build.count(KA.marker + " "), 1)
                self.assertIn("#eeeeee", build)
                self.assertTrue(build.startswith("pnpm exec eleventy\n"))
                self.assertTrue(build.endswith("pnpm exec pagefind --site _site\n"))
            agents = (root / "AGENTS.md").read_text()
            self.assertEqual(agents.count(KA.agents_heading), 1)
            self.assertTrue(agents.endswith("\n## Later\n\nblijft.\n"))


if __name__ == "__main__":
    unittest.main()
