import contextlib
import io
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import boto3
from django.test import TestCase
from moto import mock_aws

from .publish import (
    PublishError,
    card_entry,
    load_article,
    main,
    merge_index,
    publish,
    stale_keys,
    unpublish,
)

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

    def test_paths_outside_the_folder_are_errors(self):
        shared = self.root / "shared"
        shared.mkdir()
        (shared / "b.png").write_bytes(b"secret")
        make(self.root, "post", HEADER.replace("banner: images/banner.png", "banner: ../shared/b.png") + BODY)
        self.assertError("post", "../shared/b.png")
        make(self.root, "post2", HEADER + BODY + "\n![x](images/../../shared/b.png)\n")
        self.assertError("post2", "images/../../shared/b.png")

    def test_root_relative_and_windows_paths_are_errors(self):
        make(self.root, "post", HEADER.replace("image: images/banner.png", "image: /images/banner.png") + BODY)
        self.assertError("post", "/images/banner.png")
        make(self.root, "post2", HEADER + BODY + "\n![x](C:\\pics\\y.png)\n")
        self.assertError("post2", "C:")

    def test_every_image_the_site_renders_is_uploaded(self):
        body = ("![Exhibit [1]](images/nested.png)\n\n"
                "![r][ref]\n\n[ref]: images/ref.png\n")
        make(self.root, "post", HEADER + body,
             images={"banner.png": b"b", "nested.png": b"n", "ref.png": b"r"})
        article, report = load_article("post", root=self.root)
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(article.files, ["images/banner.png", "images/nested.png", "images/ref.png"])
        self.assertEqual(report.warnings, [])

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


OTHERS = {
    "articles": [
        {"slug": "older", "title": "Older", "published": "2026-08-29",
         "banner": "images/banner.png", "image": "images/banner.png"},
        {"slug": "oldest", "title": "Oldest", "published": "2026-08-22"},
    ]
}
BUCKET = "thetradingfloor"
INDEX = "journal/index.json"
FAKE_AWS = {"AWS_ACCESS_KEY_ID": "testing", "AWS_SECRET_ACCESS_KEY": "testing",
            "AWS_SESSION_TOKEN": "testing", "AWS_DEFAULT_REGION": "us-east-1"}


class MergeIndexTests(TestCase):
    def test_merge_keeps_other_entries(self):
        live = json.loads(json.dumps(OTHERS))
        merged = merge_index(live, {"slug": "new", "title": "New", "version": "a"})
        self.assertEqual(merged["articles"][0]["slug"], "new")
        self.assertEqual(merged["articles"][1:], OTHERS["articles"])
        self.assertEqual(live, OTHERS)  # not mutated
        again = merge_index(merged, {"slug": "new", "title": "New v2", "version": "b"})
        self.assertEqual(len(again["articles"]), 3)
        self.assertEqual(again["articles"][0]["title"], "New v2")
        self.assertEqual(again["articles"][1:], OTHERS["articles"])

    def test_republish_of_an_older_article_keeps_its_place(self):
        merged = merge_index(OTHERS, {"slug": "oldest", "title": "Oldest v2"})
        self.assertEqual([a["slug"] for a in merged["articles"]], ["older", "oldest"])
        self.assertEqual(merged["articles"][1], {"slug": "oldest", "title": "Oldest v2"})


class Recorder:
    """Wraps a boto3 client and records every write, in order."""

    def __init__(self, client):
        self._client = client
        self.calls = []

    def put_object(self, **kwargs):
        self.calls.append(("put", kwargs["Key"]))
        return self._client.put_object(**kwargs)

    def delete_objects(self, **kwargs):
        for obj in kwargs["Delete"]["Objects"]:
            self.calls.append(("delete", obj["Key"]))
        return self._client.delete_objects(**kwargs)

    def __getattr__(self, name):
        return getattr(self._client, name)


@mock_aws
class PublishTests(TestCase):
    def setUp(self):
        self._env = patch.dict(os.environ, FAKE_AWS)
        self._env.start()
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.s3 = boto3.client("s3", region_name="us-east-1")
        self.s3.create_bucket(Bucket=BUCKET)
        self.s3.put_object(Bucket=BUCKET, Key=INDEX, Body=json.dumps(OTHERS))
        self.s3.put_object(Bucket=BUCKET, Key="journal/older/article.md", Body=b"older")
        self.s3.put_object(Bucket=BUCKET, Key="journal/older/images/banner.png", Body=b"b")

    def tearDown(self):
        self._tmp.cleanup()
        self._env.stop()

    def keys(self):
        pages = self.s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET)
        return sorted(o["Key"] for page in pages for o in page.get("Contents", []))

    def index(self):
        return json.loads(self.s3.get_object(Bucket=BUCKET, Key=INDEX)["Body"].read())

    def article(self, md=HEADER + BODY, images=None):
        make(self.root, "post", md, images=images)
        article, report = load_article("post", root=self.root)
        self.assertTrue(report.ok, report.errors)
        return article

    def test_publish_uploads_in_order(self):
        article = self.article()
        written = publish(article, self.s3)
        self.assertEqual(written, [
            "journal/post/images/banner.png",
            "journal/post/images/fig1.png",
            "journal/post/article.md",
            INDEX,
        ])
        types = {k: self.s3.head_object(Bucket=BUCKET, Key=k)["ContentType"] for k in written}
        self.assertEqual(types["journal/post/images/fig1.png"], "image/png")
        self.assertEqual(types["journal/post/article.md"], "text/markdown; charset=utf-8")
        self.assertEqual(types[INDEX], "application/json")
        self.assertEqual(self.index()["articles"][0], card_entry(article))
        self.assertEqual(self.index()["articles"][1:], OTHERS["articles"])

    def test_dry_run_writes_nothing(self):
        before_keys = self.keys()
        before_index = self.s3.get_object(Bucket=BUCKET, Key=INDEX)["Body"].read()
        written = publish(self.article(), self.s3, dry_run=True)
        self.assertIn(INDEX, written)
        self.assertEqual(self.keys(), before_keys)
        self.assertEqual(self.s3.get_object(Bucket=BUCKET, Key=INDEX)["Body"].read(), before_index)

    def test_republish_keeps_stale_files_and_lists_them(self):
        # Deleting them at once would break the live page for up to 10 minutes,
        # while the site still serves the cached old version that links them.
        md = HEADER + BODY + "\n![Old](images/old.png)\n"
        publish(self.article(md, images={"banner.png": b"b", "fig1.png": b"f", "old.png": b"o"}), self.s3)
        (self.root / "post" / "images" / "old.png").unlink()
        article = self.article()
        recorder = Recorder(self.s3)
        publish(article, recorder)
        self.assertIn("journal/post/images/old.png", self.keys())
        self.assertFalse([c for c in recorder.calls if c[0] == "delete"])
        self.assertEqual(stale_keys(article, self.s3), ["journal/post/images/old.png"])

    def test_missing_manifest_starts_empty(self):
        self.s3.delete_object(Bucket=BUCKET, Key=INDEX)
        publish(self.article(), self.s3)
        self.assertEqual([a["slug"] for a in self.index()["articles"]], ["post"])

    def test_unreadable_manifest_uploads_nothing(self):
        self.s3.put_object(Bucket=BUCKET, Key=INDEX, Body=b"not json")
        with self.assertRaises(PublishError):
            publish(self.article(), self.s3)
        self.assertFalse([k for k in self.keys() if k.startswith("journal/post/")])

    def test_unpublish_removes_card_then_files(self):
        publish(self.article(), self.s3)
        recorder = Recorder(self.s3)
        deleted = unpublish("post", recorder)
        self.assertEqual(sorted(deleted), [
            "journal/post/article.md",
            "journal/post/images/banner.png",
            "journal/post/images/fig1.png",
        ])
        self.assertEqual(recorder.calls[0], ("put", INDEX))
        self.assertEqual(self.index(), OTHERS)
        self.assertFalse([k for k in self.keys() if k.startswith("journal/post/")])
        self.assertIn("journal/older/article.md", self.keys())

    def test_unpublish_unknown_slug_raises(self):
        before = self.keys()
        with self.assertRaisesRegex(PublishError, "nope"):
            unpublish("nope", self.s3)
        self.assertEqual(self.keys(), before)
        self.assertEqual(self.index(), OTHERS)


@mock_aws
class CliTests(TestCase):
    def setUp(self):
        self._env = patch.dict(os.environ, FAKE_AWS)
        self._env.start()
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.s3 = boto3.client("s3", region_name="us-east-1")
        self.s3.create_bucket(Bucket=BUCKET)
        self.s3.put_object(Bucket=BUCKET, Key=INDEX, Body=json.dumps(OTHERS))

    def tearDown(self):
        self._tmp.cleanup()
        self._env.stop()

    def run_cli(self, argv, stdin=""):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(argv, s3=self.s3, root=self.root, stdin=io.StringIO(stdin))
        return code, out.getvalue()

    def exists(self, key):
        return "Contents" in self.s3.list_objects_v2(Bucket=BUCKET, Prefix=key)

    def test_dry_run_prints_plan_and_card_returns_0(self):
        make(self.root, "post", HEADER + BODY)
        code, out = self.run_cli(["post", "--dry-run"])
        self.assertEqual(code, 0)
        self.assertIn("DRY RUN", out)
        for key in ("journal/post/images/fig1.png", "journal/post/article.md", INDEX):
            self.assertIn(key, out)
        self.assertIn("The AI Buildout Gets Repriced", out)
        self.assertFalse(self.exists("journal/post/"))

    def test_errors_print_and_return_1(self):
        make(self.root, "post", HEADER + BODY + "\n![x](images/nope.png)\n")
        code, out = self.run_cli(["post"])
        self.assertEqual(code, 1)
        self.assertIn("images/nope.png", out)
        self.assertFalse(self.exists("journal/post/"))

    def test_warnings_printed_but_publishes(self):
        make(self.root, "post", HEADER + BODY,
             images={"banner.png": b"b", "fig1.png": b"f", "spare.png": b"s"})
        code, out = self.run_cli(["post"])
        self.assertEqual(code, 0)
        self.assertIn("WARNING", out)
        self.assertTrue(self.exists("journal/post/article.md"))

    def test_unpublish_asks_for_confirmation(self):
        make(self.root, "post", HEADER + BODY)
        self.run_cli(["post"])
        code, _ = self.run_cli(["--unpublish", "post"], stdin="n\n")
        self.assertEqual(code, 1)
        self.assertTrue(self.exists("journal/post/article.md"))
        code, _ = self.run_cli(["--unpublish", "post"], stdin="y\n")
        self.assertEqual(code, 0)
        self.assertFalse(self.exists("journal/post/"))
        self.run_cli(["post"])
        code, _ = self.run_cli(["--unpublish", "post", "--yes"])
        self.assertEqual(code, 0)
        self.assertFalse(self.exists("journal/post/"))

    def test_published_output_says_when_it_shows(self):
        make(self.root, "post", HEADER + BODY)
        code, out = self.run_cli(["post"])
        self.assertEqual(code, 0)
        self.assertIn("https://www.thefintank.com/research-posts/post", out)
        self.assertIn("within 10 minutes", out)

    def test_publish_lists_files_no_longer_used(self):
        make(self.root, "post", HEADER + BODY + "\n![Old](images/old.png)\n",
             images={"banner.png": b"b", "fig1.png": b"f", "old.png": b"o"})
        self.run_cli(["post"])
        (self.root / "post" / "images" / "old.png").unlink()
        (self.root / "post" / "article.md").write_text(HEADER + BODY, encoding="utf-8")
        code, out = self.run_cli(["post"])
        self.assertEqual(code, 0)
        self.assertIn("journal/post/images/old.png", out)
        self.assertTrue(self.exists("journal/post/images/old.png"))

    def test_usage_error_returns_2(self):
        code, _ = self.run_cli([])
        self.assertEqual(code, 2)


class EntryPointTests(TestCase):
    def test_runs_as_a_module(self):
        """`python -m journal.publish` must configure Django before importing
        article_store, which reads settings at import time."""
        import subprocess
        import sys

        backend = Path(__file__).resolve().parents[1]
        env = {k: v for k, v in os.environ.items() if k != "DJANGO_SETTINGS_MODULE"}
        done = subprocess.run(
            [sys.executable, "-m", "journal.publish", "--help"],
            cwd=backend, env=env, capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(done.returncode, 0, done.stderr[-800:])
        self.assertIn("--unpublish", done.stdout)
