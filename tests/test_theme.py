"""Checks for dark mode. They read the page and style files; no browser and no database are needed."""
import glob
import os
import re
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


def read(rel):
    return (BASE / rel).read_text(encoding="utf-8")


def pages():
    return sorted(p.name for p in BASE.glob("*.html"))


class Wiring(unittest.TestCase):
    def test_every_page_loads_the_theme_except_the_splash_screen(self):
        for page in pages():
            html = read(page)
            if page == "intro.html":                      # the animated splash screen has its own colours
                self.assertNotIn("static/theme.js", html)
                continue
            head = html[:html.index("</head>")]
            self.assertIn('static/theme.js', head, page + ": theme.js must be in <head> so the page never flashes white")
            self.assertIn('static/theme.css', head, page)

    def test_theme_css_comes_after_the_other_stylesheets(self):
        for page in pages():
            html = read(page)
            if page == "intro.html":
                continue
            links = [m.start() for m in re.finditer(r'<link[^>]+href="static/(?!bootstrap)[\w.-]+\.css"', html)]
            self.assertEqual(max(links), html.index('static/theme.css') - len('<link href="'), page + ": theme.css must be the last stylesheet")

    def test_the_saved_choice_survives_auth_js(self):
        js = read("static/theme.js")
        key = re.search(r"var KEY = '([\w-]+)'", js).group(1)
        self.assertFalse(key.startswith("fa_"), "auth.js removes every browser-storage key that starts with fa_")
        self.assertIn("'fa_'", read("static/auth.js"))     # the rule this test protects against is still there

    def test_theme_script_handles_private_mode_and_both_attributes(self):
        js = read("static/theme.js")
        self.assertIn("data-theme", js)
        self.assertIn("data-bs-theme", js)                  # Bootstrap's own dark mode (form fields, tables)
        self.assertGreaterEqual(js.count("try {"), 2)       # localStorage can be blocked: reading and writing are guarded
        self.assertIn("prefers-color-scheme: dark", js)


class Styles(unittest.TestCase):
    def test_dark_colours_exist_only_on_screen_never_in_print(self):
        css = read("static/theme.css")
        first_dark = css.index('html[data-theme="dark"]')
        self.assertGreater(first_dark, css.index("@media screen {"))
        # the @media screen block must close only at the very end of the file (braces balance there)
        block = css[css.index("@media screen {"):]
        depth = 0
        for i, ch in enumerate(block):
            depth += (ch == "{") - (ch == "}")
            if ch == "}" and depth == 0:
                self.assertEqual(block[i + 1:].strip(), "", "something dark was written after the @media screen block closed")
                break
        self.assertIn("@media print { .theme-toggle { display: none !important; } }", css)

    def test_light_colours_are_unchanged(self):
        """The new variables must keep the colours the pages had before dark mode existed."""
        root = read("static/app.css")
        for name, value in {"--surface": "#fff", "--surface-2": "#f7faf8", "--track": "#e3ebe5", "--accent-text": "#0f5a2e",
                            "--strong": "#0b0f0c", "--sage-text": "#17803f"}.items():
            self.assertRegex(root, re.escape(name) + r":\s*" + re.escape(value) + r";", name)
        site = read("static/site.css")
        self.assertIn("--surface:#fff;--accent-text:#0f5a2e", site)

    def test_every_dark_variable_is_defined_for_light_too(self):
        dark = set(re.findall(r"(--[\w-]+)\s*:", read("static/theme.css")[read("static/theme.css").index('html[data-theme="dark"] {'):]))
        light = set(re.findall(r"(--[\w-]+)\s*:", read("static/app.css") + read("static/site.css")))
        extra = {v for v in dark - light if not v.startswith("--bs-")}
        self.assertEqual(extra, set(), "dark-only variables would be undefined in light mode")

    def test_no_page_uses_a_colour_variable_that_its_stylesheets_do_not_define(self):
        for page in pages():
            html = read(page)
            links = [l for l in re.findall(r'href="(static/[\w.-]+\.css)"', html) if "bootstrap" not in l]
            css = "".join(read(l) for l in links) + "".join(re.findall(r"<style[^>]*>(.*?)</style>", html, re.S))
            used = set(re.findall(r"var\((--[\w-]+)\)", css))        # var(--x, fallback) has a comma, so it is not counted
            defined = set(re.findall(r"(--[\w-]+)\s*:", css))
            self.assertEqual(used - defined, set(), page)

    def test_no_plain_white_card_backgrounds_left_in_the_app_styles(self):
        """New white backgrounds would stay white in dark mode. Use var(--surface) instead."""
        for name in ("app", "doctor", "patient", "edit", "finance", "guides", "lab", "pharma", "visitor", "site", "login", "notify"):
            for n, line in enumerate(read("static/%s.css" % name).split("\n"), 1):
                if "skip-link" in line or "--surface" in line:
                    continue
                self.assertIsNone(re.search(r"(?<![-\w])background(-color)?:\s*#fff(?![0-9a-fA-F])", line), "%s.css line %d" % (name, n))


class PharmacistRow(unittest.TestCase):
    def test_prescription_buttons_wrap_instead_of_squeezing_the_patient_details(self):
        css = read("static/doctor.css")
        self.assertIn("#rxList li { flex-wrap: wrap;", css)
        self.assertIn("#rxList .acts { display: flex; flex-wrap: wrap;", css)


if __name__ == "__main__":
    unittest.main()
