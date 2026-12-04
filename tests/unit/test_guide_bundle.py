import os
import re
import unittest

import helpers
import build_guide as B

VIEWER = os.path.join(B.STATIC, "ucm_guide.js")


class GuideBundleTest(unittest.TestCase):
    """The documents shown in the app are the current documents without their screenshots. Run tools/build_guide.py when one of these fails."""

    def test_each_text_in_the_app_is_the_current_document(self):
        for doc_id, source in B.DOCUMENTS:
            with open(B.module_path(doc_id), "r", encoding="utf-8") as handle:
                self.assertEqual(handle.read(), B.expected_module(doc_id, source),
                                 "guide/%s.js is out of date: run python3 tools/build_guide.py" % doc_id)

    def test_only_those_modules_are_packaged_and_no_pictures(self):
        self.assertEqual(sorted(os.listdir(B.GUIDE_DIR)), sorted(doc_id + ".js" for doc_id, _ in B.DOCUMENTS))
        for doc_id, source in B.DOCUMENTS:
            self.assertNotIn("![", B.bundled_text(B.source_text(source)), doc_id)
        for root, _dirs, names in os.walk(os.path.join(helpers.ROOT, "sunavigator", "appserver")):
            self.assertEqual([n for n in names if n.lower().endswith((".png", ".jpg", ".gif"))], [], root)

    def test_only_screenshot_lines_are_removed(self):
        removed_total = 0
        for doc_id, source in B.DOCUMENTS:
            text = B.source_text(source)
            removed = [line for line in text.split("\n") if B.IMAGE_LINE.match(line)]
            removed_total += len(removed)
            self.assertTrue(all(re.search(r"\.(png|jpe?g|gif|svg)\)", line) for line in removed), (doc_id, "a removed line is not a picture"))
            kept = [line for line in text.split("\n") if not B.IMAGE_LINE.match(line) and line.strip()]
            self.assertEqual([line for line in B.bundled_text(text).split("\n") if line.strip()], kept, doc_id)
        self.assertGreater(removed_total, 50)

    def test_the_modules_stay_small(self):
        total = 0
        for doc_id, _ in B.DOCUMENTS:
            total += os.path.getsize(B.module_path(doc_id))
            with open(B.module_path(doc_id), "r", encoding="utf-8") as handle:
                self.assertLess(max(len(line) for line in handle), 12000, doc_id)
        self.assertLess(total, 800 * 1024, "the documents are %.0f kB" % (total / 1024.0))

    def test_links_to_other_files_name_files_that_exist(self):
        for doc_id, source in B.DOCUMENTS:
            base = os.path.dirname(os.path.join(helpers.ROOT, source))
            text = B.bundled_text(B.source_text(source))
            text = re.sub(r"`[^`\n]*`", "", text)
            targets = {t.split("#")[0] for t in re.findall(r"(?<!!)\[[^\]]*\]\(([^)\s]+)\)", text)
                       if not t.startswith(("#", "http://", "https://", "mailto:"))}
            missing = [t for t in sorted(targets) if t and not os.path.exists(os.path.join(base, t))]
            self.assertEqual(missing, [], doc_id)

    def test_the_viewer_lists_the_same_documents(self):
        with open(VIEWER, "r", encoding="utf-8") as handle:
            source = handle.read()
        block = source[source.index("var DOCS = ["):source.index("];", source.index("var DOCS = ["))]
        listed = re.findall(r'id: "([a-z\-]+)", title: "[^"]+", file: "([A-Za-z_]+\.md)"', block)
        self.assertEqual(listed, [(doc_id, os.path.basename(path)) for doc_id, path in B.DOCUMENTS])

    def test_the_page_is_in_the_menu_and_has_its_script(self):
        root = os.path.join(helpers.ROOT, "sunavigator")
        with open(os.path.join(root, "default", "data", "ui", "nav", "default.xml"), encoding="utf-8") as handle:
            self.assertIn('<view name="ucm_guide" />', handle.read())
        with open(os.path.join(root, "default", "data", "ui", "views", "ucm_guide.xml"), encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn('script="ucm_guide.js"', text)
        self.assertIn("<label>Documentation</label>", text)
        self.assertTrue(os.path.exists(VIEWER))


if __name__ == "__main__":
    unittest.main()
