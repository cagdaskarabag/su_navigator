import json
import os
import re
import unittest

import helpers
import build_guide as B

STATIC = B.STATIC


class GuideBundleTest(unittest.TestCase):
    """The user guide shown in the app is docs/USER_GUIDE.md. Run tools/build_guide.py when one of these fails."""

    def test_the_text_in_the_app_is_the_current_guide(self):
        with open(B.TEXT_JS, "r", encoding="utf-8") as handle:
            self.assertEqual(handle.read(), B.render_module(B.guide_text()),
                             "guide/text.js is out of date: run python3 tools/build_guide.py")

    def test_every_screenshot_is_packaged_and_current(self):
        wanted = B.referenced_images(B.guide_text())
        self.assertGreater(len(wanted), 50)
        with open(B.MANIFEST, "r", encoding="utf-8") as handle:
            manifest = json.load(handle)
        self.assertEqual(sorted(manifest), sorted(os.path.basename(w) for w in wanted))
        for rel in wanted:
            name = os.path.basename(rel)
            self.assertTrue(os.path.exists(os.path.join(B.GUIDE_DIR, name)), "missing " + name)
            self.assertEqual(manifest[name], B.sha256_file(os.path.join(B.DOCS, rel)),
                             "%s changed in docs/: run python3 tools/build_guide.py" % name)

    def test_nothing_else_is_packaged(self):
        names = set(os.listdir(B.GUIDE_DIR))
        expected = {os.path.basename(w) for w in B.referenced_images(B.guide_text())} | {"manifest.json", "text.js"}
        self.assertEqual(names, expected)

    def test_the_screenshots_stay_small(self):
        total = sum(os.path.getsize(os.path.join(B.GUIDE_DIR, n)) for n in os.listdir(B.GUIDE_DIR))
        self.assertLess(total, 8 * 1024 * 1024, "the guide's screenshots are %.1f MB" % (total / 1048576.0))
        for name in os.listdir(B.GUIDE_DIR):
            if name.endswith(".png"):
                self.assertLess(os.path.getsize(os.path.join(B.GUIDE_DIR, name)), 400 * 1024, name)

    def test_no_line_of_the_generated_module_is_huge(self):
        with open(B.TEXT_JS, "r", encoding="utf-8") as handle:
            self.assertLess(max(len(line) for line in handle), 6000)

    def test_links_to_other_documents_name_files_that_exist(self):
        text = B.guide_text()
        targets = {t.split("#")[0] for t in re.findall(r"(?<!!)\[[^\]]*\]\(([^)\s]+)\)", text)
                   if not t.startswith(("#", "http://", "https://"))}
        missing = [t for t in sorted(targets) if t and not os.path.exists(os.path.join(B.DOCS, t))]
        self.assertEqual(missing, [])

    def test_the_page_is_in_the_menu_and_has_its_script(self):
        root = os.path.join(helpers.ROOT, "sunavigator")
        with open(os.path.join(root, "default", "data", "ui", "nav", "default.xml"), encoding="utf-8") as handle:
            self.assertIn('<view name="ucm_guide" />', handle.read())
        with open(os.path.join(root, "default", "data", "ui", "views", "ucm_guide.xml"), encoding="utf-8") as handle:
            self.assertIn('script="ucm_guide.js"', handle.read())
        self.assertTrue(os.path.exists(os.path.join(STATIC, "ucm_guide.js")))


if __name__ == "__main__":
    unittest.main()
