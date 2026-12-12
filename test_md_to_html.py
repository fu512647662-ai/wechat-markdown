from pathlib import Path
import unittest

from md_to_html import render


class PreviewTests(unittest.TestCase):
    def test_example(self):
        page = render(Path(__file__).with_name("example.md").read_text(encoding="utf-8"))
        for marker in ("核心看点", "<strong ", "<table ", "<ol ", "<blockquote ", "<code "):
            self.assertIn(marker, page)
        self.assertEqual(page.count("<td "), 8)
        self.assertIn("text-align:right;", page)
        self.assertIn("text-align:center;", page)

    def test_escape_input(self):
        page = render("# <script>\n<img src=x>\n<section>\n[测试](javascript:abc)")
        self.assertIn("&lt;script&gt;", page)
        self.assertIn("&lt;img src=x&gt;", page)
        self.assertIn("&lt;section&gt;", page)
        self.assertNotIn("<a ", page)

    def test_code_is_literal(self):
        page = render("```\n**示例**\n<em>\n```\n`*原样*`")
        self.assertIn("**示例**\n&lt;em&gt;", page)
        self.assertIn("*原样*", page)

    def test_web_links(self):
        page = render("[链接](https://example.org/a*b*c?d=1&f=2) <http://example.org>")
        self.assertIn('href="https://example.org/a*b*c?d=1&amp;f=2"', page)
        self.assertIn('href="http://example.org"', page)
        self.assertNotIn("<em>", page)

    def test_image_caption(self):
        page = render('![边角 "<"](https://example.org/plant.png)\n*一周 & 两周*')
        self.assertIn('alt="边角 &quot;&lt;&quot;"', page)
        self.assertIn("一周 &amp; 两周", page)
        self.assertNotIn("*一周", page)

    def test_invalid_images(self):
        for url in ("file:///image", "http://example.org/a", "data:text/html,1",
                    "../image.png", "https://", "https://user@example.org/image.png"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                render(f"![图]({url})")

    def test_invalid_article(self):
        for text in ("   ", "::摘要\n- 项目", "|标题|\n|---|\n|A|B|"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                render(text)

    def test_lists(self):
        page = render("- 先准备\n- 再检查\n1. 种下\n2. 浇水")
        self.assertIn("</ul><ol ", page)
        self.assertEqual(page.count("<li "), 4)


if __name__ == "__main__":
    unittest.main()
