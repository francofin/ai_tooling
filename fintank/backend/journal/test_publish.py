import json
import tempfile
from pathlib import Path

from django.test import TestCase

from .publish import card_entry, load_article

HEADER = """---
title: "The AI Buildout Gets Repriced"
description: "One sentence for the card."
category: "Sector Review"
published: 2026-12-07
banner: images/banner.png
image: images/banner.png
---

"""

BODY = """## The Story

Some **bold** text.

![Figure 1](images/fig1.png)
"""


def make(root: Path, slug: str, md: str, images=None, raw: bytes | None = None) -> Path:
    """Write `<root>/<slug>/article.md` and its images; return the folder."""
    folder = root / slug
    (folder / "images").mkdir(parents=True, exist_ok=True)
    if raw is not None:
        (folder / "article.md").write_bytes(raw)
    else:
        (folder / "article.md").write_text(md, encoding="utf-8")
    images = {"banner.png": b"banner", "fig1.png": b"fig1"} if images is None else images
    for name, data in images.items():
        (folder / "images" / name).write_bytes(data)
    return folder


class LoadArticleTests(TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def assertError(self, slug, needle):
        article, report = load_article(slug, root=self.root)
        self.assertIsNone(article)
        self.assertIn(needle, " ".join(report.errors))

    def test_valid_article_loads(self):
        make(self.root, "post", HEADER + BODY)
        article, report = load_article("post", root=self.root)
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(article.files, ["images/banner.png", "images/fig1.png"])
        self.assertEqual(len(article.version), 12)
        self.assertEqual(article.meta["title"], "The AI Buildout Gets Repriced")

    def test_bad_slug(self):
        self.assertError("Bad Slug", "slug")

    def test_missing_folder_or_article_md(self):
        self.assertError("nothing-here", "article.md")

    def test_missing_required_fields(self):
        make(self.root, "post", HEADER.replace('description: "One sentence for the card."\n', "") + BODY)
        self.assertError("post", "description")

    def test_bad_published_date(self):
        make(self.root, "post", HEADER.replace("published: 2026-12-07", "published: 7 Dec 2026") + BODY)
        self.assertError("post", "published")

    def test_missing_linked_image(self):
        make(self.root, "post", HEADER + BODY + "\n![x](images/nope.png)\n")
        self.assertError("post", "images/nope.png")

    def test_missing_banner_file(self):
        make(self.root, "post", HEADER + BODY, images={"fig1.png": b"fig1"})
        self.assertError("post", "banner")

    def test_link_spellings_resolve_to_the_same_file(self):
        body = (
            "![a](./images/x.png)\n\n"
            '![b](images/x.png "Title")\n\n'
            '<img src="images/x.png">\n\n'
            "![c](https://example.com/y.png)\n"
        )
        make(self.root, "post", HEADER + body,
             images={"banner.png": b"b", "x.png": b"x"})
        article, report = load_article("post", root=self.root)
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(article.files.count("images/x.png"), 1)
        self.assertNotIn("https://example.com/y.png", article.files)
        self.assertEqual(article.files, ["images/banner.png", "images/x.png"])

    def test_stray_backslash_fails(self):
        make(self.root, "post", HEADER + BODY + "\nIt cost \\$5.\n")
        self.assertError("post", "backslash")

    def test_warnings_do_not_block(self):
        big = b"x" * (2 * 1024 * 1024 + 1)
        body = "# Title\n\n![Banner](images/banner.png)\n\n" + BODY + "\n![Big](images/big.png)\n"
        make(self.root, "post", HEADER + body,
             images={"banner.png": b"b", "fig1.png": b"f", "big.png": big, "spare.png": b"s"})
        article, report = load_article("post", root=self.root)
        self.assertTrue(report.ok, report.errors)
        warnings = " ".join(report.warnings)
        self.assertIn("spare.png", warnings)
        self.assertIn("big.png", warnings)
        self.assertIn("title", warnings.lower())
        self.assertIn("banner", warnings.lower())
        self.assertEqual(len(report.warnings), 4)
        self.assertNotIn("images/spare.png", article.files)

    def test_zone_identifier_files_never_listed(self):
        make(self.root, "post", HEADER + BODY,
             images={"banner.png": b"b", "fig1.png": b"f", "fig1.png:Zone.Identifier": b"z"})
        article, report = load_article("post", root=self.root)
        self.assertTrue(report.ok, report.errors)
        self.assertNotIn("images/fig1.png:Zone.Identifier", article.files)
        self.assertEqual(report.warnings, [])

    def test_published_date_object_becomes_iso_string(self):
        make(self.root, "post", HEADER + BODY)
        article, _ = load_article("post", root=self.root)
        card = card_entry(article)
        self.assertEqual(card["published"], "2026-12-07")
        json.dumps(card)
        self.assertEqual(
            list(card),
            ["slug", "title", "description", "category", "published", "banner", "image", "version"],
        )

    def test_crlf_and_bom_header_parses(self):
        text = (HEADER + BODY).replace("\n", "\r\n")
        make(self.root, "post", "", raw=("\ufeff" + text).encode("utf-8"))
        article, report = load_article("post", root=self.root)
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(article.meta["title"], "The AI Buildout Gets Repriced")

    def test_version_changes_when_an_image_changes(self):
        folder = make(self.root, "post", HEADER + BODY)
        first, _ = load_article("post", root=self.root)
        (folder / "images" / "fig1.png").write_bytes(b"different")
        second, _ = load_article("post", root=self.root)
        self.assertNotEqual(first.version, second.version)
