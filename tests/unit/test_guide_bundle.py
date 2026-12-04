import os
import re
import unittest

import helpers
import build_guide as B


class GuideBundleTest(unittest.TestCase):
    """The user guide shown in the app is docs/USER_GUIDE.md without its screenshots. Run tools/build_guide.py when one of these fails."""

    def test_the_text_in_the_app_is_the_current_guide(self):
        with open(B.TEXT_JS, "r", encoding="utf-8") as handle:
            self.assertEqual(handle.read(), B.render_module(B.bundled_text(B.guide_text())),
                             "guide/text.js is out of date: run python3 tools/build_guide.py")

    def test_no_pictures_are_packaged(self):
        self.assertEqual(os.listdir(B.GUIDE_DIR), ["text.js"])
        self.assertNotIn("![", B.bundled_text(B.guide_text()))
        for root, _dirs, names in os.walk(os.path.join(helpers.ROOT, "sunavigator", "appserver")):
            self.assertEqual([n for n in names if n.lower().endswith((".png", ".jpg", ".gif"))], [], root)

    def test_only_screenshot_lines_are_removed(self):
        source = B.guide_text()
        bundled = B.bundled_text(source)
        removed = [line for line in source.split("\n") if B.IMAGE_LINE.match(line)]
        self.assertGreater(len(removed), 50)
        self.assertTrue(all("images/" in line for line in removed), "a removed line is not a screenshot")
        kept = [line for line in source.split("\n") if not B.IMAGE_LINE.match(line) and line.strip()]
        self.assertEqual([line for line in bundled.split("\n") if line.strip()], kept)

    def test_the_module_stays_small(self):
        self.assertLess(os.path.getsize(B.TEXT_JS), 300 * 1024)
        with open(B.TEXT_JS, "r", encoding="utf-8") as handle:
            self.assertLess(max(len(line) for line in handle), 6000)

    def test_links_to_other_documents_name_files_that_exist(self):
        text = B.bundled_text(B.guide_text())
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
        self.assertTrue(os.path.exists(os.path.join(B.STATIC, "ucm_guide.js")))


if __name__ == "__main__":
    unittest.main()
