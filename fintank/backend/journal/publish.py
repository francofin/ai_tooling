"""Publish a research post to /research-posts with one command.

    cd fintank/backend
    ../../.venv/bin/python -m journal.publish <slug> --dry-run
    ../../.venv/bin/python -m journal.publish <slug>
    ../../.venv/bin/python -m journal.publish --unpublish <slug>

An article is a folder `class_files/journals/<slug>/` holding `article.md` (a
YAML header block, then the body) and `images/`. The command checks it, uploads
the files it links to, and updates `journal/index.json` last, so the card never
points at a missing article. See journal/README.md and
docs/superpowers/specs/2026-12-07-journal-publish-design.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path, PurePosixPath

import botocore.exceptions

if __name__ == "__main__":
    # Run as `python -m journal.publish`: article_store reads Django settings at
    # import time, so configure Django before importing it.
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "fintank_backend.settings")
    import django

    django.setup()

from . import article_store  # noqa: E402

JOURNALS_DIR = Path(__file__).resolve().parents[1] / "class_files" / "journals"

ARTICLE = "article.md"
IMAGES = "images"
SLUG = re.compile(r"^[a-z0-9_-]+$")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
REQUIRED = ("title", "description", "published")
BIG_IMAGE = 2 * 1024 * 1024
# Windows copies carry `<name>:Zone.Identifier` alternate-stream files.
ZONE = ":Zone.Identifier"

# Links that point off-site and are neither checked nor uploaded.
EXTERNAL = re.compile(r"^(?:https?:)?//|^data:", re.IGNORECASE)
WINDOWS_PATH = re.compile(r"^[A-Za-z]:[\\/]")
HTML_IMAGE = re.compile(r'<img[^>]+src=["\'](?P<path>[^"\']+)["\']')
TAG = re.compile(r"<[^>]+>")


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


@dataclass
class Article:
    slug: str
    folder: Path
    meta: dict
    body: str
    files: list[str]  # relative POSIX paths to upload, article.md excluded, sorted
    version: str


def _classify(path: str) -> tuple[str | None, str | None]:
    """(folder-relative path, None), (None, None) for an off-site link, or
    (None, error) for a path the site could not serve from this article."""
    path = (path or "").strip()
    if not path or EXTERNAL.match(path):
        return None, None
    if WINDOWS_PATH.match(path) or "\\" in path:
        return None, f"'{path}' is a computer path; use images/<file> inside the article folder"
    if path.startswith("/"):
        return None, f"'{path}' starts with '/'; use images/<file> inside the article folder"
    if article_store.ABSOLUTE_URL.match(path):  # mailto:, #anchor and the like
        return None, None
    rel = path[2:] if path.startswith("./") else path
    if ".." in PurePosixPath(rel).parts:
        return None, f"'{path}' points outside the article folder"
    return rel, None


def linked_paths(body: str) -> list[str]:
    """Every image src the site will render, in order, without repeats.

    Read from the rendered HTML, so every markdown form counts (reference
    links, brackets in alt text, raw <img> tags) exactly as the page shows it.
    """
    html = article_store.render_markdown(body)
    return list(dict.fromkeys(m.group("path") for m in HTML_IMAGE.finditer(html)))


def _published(value) -> str | None:
    """The header's date as YYYY-MM-DD, or None when it is not one."""
    if isinstance(value, datetime):
        return None
    if isinstance(value, date):
        return value.isoformat()
    text = str(value or "").strip()
    if not ISO_DATE.match(text):
        return None
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        return None


def _version(folder: Path, files: list[str]) -> str:
    digest = hashlib.sha256((folder / ARTICLE).read_bytes())
    for rel in sorted(files):
        digest.update(rel.encode("utf-8"))
        digest.update((folder / rel).read_bytes())
    return digest.hexdigest()[:12]


def load_article(slug: str, root: Path = JOURNALS_DIR) -> tuple[Article | None, Report]:
    """Check one article folder. Returns (None, report) when anything blocks it."""
    report = Report()
    if not SLUG.match(slug or ""):
        report.errors.append(
            f"slug '{slug}': use lowercase letters, digits, '_' or '-' only"
        )
        return None, report

    folder = Path(root) / slug
    if not (folder / ARTICLE).is_file():
        report.errors.append(f"{folder / ARTICLE} not found")
        return None, report

    raw = (folder / ARTICLE).read_bytes().decode("utf-8")
    try:
        meta, body = article_store.split_frontmatter(raw)
    except ValueError as error:
        report.errors.append(f"header block: {error}")
        return None, report
    if not meta:
        report.errors.append("no header block (--- title/description/published ---) at the top")
        return None, report

    for name in REQUIRED:
        if not str(meta.get(name) or "").strip():
            report.errors.append(f"header: '{name}' is missing")
    if meta.get("published") and _published(meta["published"]) is None:
        report.errors.append(f"header: published '{meta['published']}' is not YYYY-MM-DD")

    files: list[str] = []
    for name in ("banner", "image"):
        rel, error = _classify(str(meta.get(name) or ""))
        if error:
            report.errors.append(f"header: {name} {error}")
        elif rel is None:
            continue
        elif (folder / rel).is_file():
            files.append(rel)
        else:
            report.errors.append(f"header: {name} '{rel}' not found in the folder")

    links = []
    for path in linked_paths(body):
        rel, error = _classify(path)
        if error:
            report.errors.append(f"linked image {error}")
        elif rel is None:
            continue
        elif (folder / rel).is_file():
            files.append(rel)
            links.append(rel)
        else:
            report.errors.append(f"linked file '{rel}' not found in the folder")

    text = TAG.sub("", article_store.render_markdown(body))
    if "\\" in text:
        report.errors.append("a stray backslash shows in the rendered text (e.g. write $ not \\$)")
    if "**" in text:
        report.errors.append("leftover '**' shows in the rendered text (unclosed bold?)")

    files = sorted(set(files))

    # Warnings: worth a look, never block.
    image_dir = folder / IMAGES
    if image_dir.is_dir():
        for path in sorted(image_dir.iterdir()):
            rel = f"{IMAGES}/{path.name}"
            if path.is_file() and ZONE not in path.name and rel not in files:
                report.warnings.append(f"{rel} is not linked from the article; it will not be uploaded")
    for rel in files:
        if (folder / rel).stat().st_size > BIG_IMAGE:
            report.warnings.append(f"{rel} is over 2 MB; pages load slower")
    first = next((line for line in body.splitlines() if line.strip()), "")
    if first.startswith("# "):
        report.warnings.append("the body starts with a '# ' title; the banner already carries the headline")
    banner, _ = _classify(str(meta.get("banner") or ""))
    if banner and banner in links:
        report.warnings.append(f"the body shows the banner ({banner}); the page already draws it at the top")

    if report.errors:
        return None, report
    return Article(slug, folder, meta, body, files, _version(folder, files)), report


def card_entry(article: Article) -> dict:
    """This article's entry for journal/index.json."""
    meta = article.meta
    entry = {
        "slug": article.slug,
        "title": str(meta["title"]).strip(),
        "description": str(meta["description"]).strip(),
        "category": str(meta.get("category") or "").strip(),
        "published": _published(meta["published"]),
        "banner": _classify(str(meta.get("banner") or ""))[0] or "",
        "image": _classify(str(meta.get("image") or ""))[0] or "",
        "version": article.version,
    }
    return {key: value for key, value in entry.items() if value}


# ------------------------------------------------------------------ S3 side

BUCKET = article_store.BUCKET
PREFIX = "journal"
INDEX_KEY = f"{PREFIX}/index.json"
CONTENT_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".md": "text/markdown; charset=utf-8",
    ".json": "application/json",
}


# An expired or missing AWS login; main() turns these into one clear hint.
LOGIN_ERRORS = (
    botocore.exceptions.NoCredentialsError,
    botocore.exceptions.TokenRetrievalError,
    botocore.exceptions.SSOTokenLoadError,
    botocore.exceptions.UnauthorizedSSOTokenError,
)


class PublishError(Exception):
    """Something stopped a publish before it could finish safely."""


def _content_type(key: str) -> str:
    return CONTENT_TYPES.get(Path(key).suffix.lower(), "application/octet-stream")


def merge_index(live: dict, entry: dict) -> dict:
    """The manifest with `entry` replacing its slug in place, or first if new."""
    articles = [dict(a) for a in live.get("articles", [])]
    for position, existing in enumerate(articles):
        if existing.get("slug") == entry["slug"]:
            articles[position] = dict(entry)
            break
    else:
        articles.insert(0, dict(entry))
    return {**live, "articles": articles}


def remove_from_index(live: dict, slug: str) -> dict:
    articles = [dict(a) for a in live.get("articles", []) if a.get("slug") != slug]
    return {**live, "articles": articles}


def read_index(s3, bucket: str = BUCKET) -> dict:
    """The live manifest; empty when there is none yet."""
    try:
        raw = s3.get_object(Bucket=bucket, Key=INDEX_KEY)["Body"].read()
    except s3.exceptions.NoSuchKey:
        return {"articles": []}
    except LOGIN_ERRORS:
        raise
    except Exception as error:
        raise PublishError(f"could not read {INDEX_KEY}: {error}") from error
    try:
        manifest = json.loads(raw)
    except ValueError as error:
        raise PublishError(f"{INDEX_KEY} is not valid JSON: {error}") from error
    if not isinstance(manifest, dict) or not isinstance(manifest.get("articles"), list):
        raise PublishError(f"{INDEX_KEY} has no 'articles' list")
    return manifest


def _keys_under(s3, bucket: str, prefix: str) -> list[str]:
    pages = s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix)
    return [obj["Key"] for page in pages for obj in page.get("Contents", [])]


def _delete(s3, bucket: str, keys: list[str]) -> None:
    for start in range(0, len(keys), 1000):
        chunk = keys[start:start + 1000]
        s3.delete_objects(Bucket=bucket, Delete={"Objects": [{"Key": k} for k in chunk]})


def _put(s3, bucket: str, key: str, body: bytes) -> None:
    s3.put_object(Bucket=bucket, Key=key, Body=body, ContentType=_content_type(key))


def _index_body(manifest: dict) -> bytes:
    return (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def stale_keys(article: Article, s3, bucket: str = BUCKET) -> list[str]:
    """Objects under this article's prefix that this publish no longer ships."""
    prefix = f"{PREFIX}/{article.slug}/"
    keep = {f"{prefix}{rel}" for rel in article.files} | {f"{prefix}{ARTICLE}"}
    return [key for key in _keys_under(s3, bucket, prefix) if key not in keep]


def publish(article: Article, s3, bucket: str = BUCKET, dry_run: bool = False) -> list[str]:
    """Upload images, then article.md, then the manifest, last.

    Files the new version no longer uses are left in place (see stale_keys):
    for up to 10 minutes the site still serves the cached old version, which
    links them. Unpublish removes everything.

    Returns the keys written (or that would be), in order.
    """
    manifest = merge_index(read_index(s3, bucket), card_entry(article))
    prefix = f"{PREFIX}/{article.slug}/"
    plan = [(f"{prefix}{rel}", article.folder / rel) for rel in article.files]
    plan.append((f"{prefix}{ARTICLE}", article.folder / ARTICLE))
    written = [key for key, _ in plan] + [INDEX_KEY]
    if dry_run:
        return written

    for key, path in plan:
        _put(s3, bucket, key, path.read_bytes())
    _put(s3, bucket, INDEX_KEY, _index_body(manifest))
    return written


def unpublish(slug: str, s3, bucket: str = BUCKET, dry_run: bool = False) -> list[str]:
    """Take the card down first, then delete the article's files.

    Returns the keys deleted (or that would be).
    """
    live = read_index(s3, bucket)
    if not any(a.get("slug") == slug for a in live["articles"]):
        raise PublishError(f"no article '{slug}' in {INDEX_KEY}")
    keys = _keys_under(s3, bucket, f"{PREFIX}/{slug}/")
    if dry_run:
        return keys
    _put(s3, bucket, INDEX_KEY, _index_body(remove_from_index(live, slug)))
    _delete(s3, bucket, keys)
    return keys


# ------------------------------------------------------------------ command line

SITE = "https://www.thefintank.com/research-posts"


def _client():
    import boto3

    return boto3.Session(profile_name=os.environ.get("AWS_PROFILE", "fintank")).client("s3")


def _print_report(report: Report) -> None:
    for error in report.errors:
        print(f"ERROR    {error}")
    for warning in report.warnings:
        print(f"WARNING  {warning}")


def _publish(args, s3, root: Path) -> int:
    article, report = load_article(args.slug, root=root)
    _print_report(report)
    if article is None:
        print("\nNothing uploaded. Fix the errors above and run it again.")
        return 1

    card = card_entry(article)
    print("\nCard:")
    for key, value in card.items():
        print(f"  {key:<12} {value}")
    written = publish(article, s3, dry_run=args.dry_run)
    stale = stale_keys(article, s3)
    label = "DRY RUN: would upload" if args.dry_run else "Uploaded"
    print(f"\n{label} {len(written)} file(s), card list last:")
    for key in written:
        print(f"  {key}")
    if stale:
        print("Left in place, no longer used by this version (harmless; "
              "--unpublish removes everything):")
        for key in stale:
            print(f"  {key}")
    if args.dry_run:
        print("\nDRY RUN: nothing was written.")
    else:
        print(f"\nLive at {SITE}/{article.slug} within 10 minutes (the card list refreshes every 10).")
    return 0


def _unpublish(args, s3, stdin) -> int:
    slug = args.unpublish
    keys = unpublish(slug, s3, dry_run=True)
    print(f"Unpublish '{slug}': remove its card, then delete {len(keys)} file(s):")
    for key in keys:
        print(f"  {key}")
    if args.dry_run:
        print("\nDRY RUN: nothing was changed.")
        return 0
    if not args.yes:
        print("Type y to go ahead: ", end="", flush=True)
        if stdin.readline().strip().lower() not in ("y", "yes"):
            print("Cancelled; nothing changed.")
            return 1
    unpublish(slug, s3)
    print(f"Done. The card disappears from {SITE} within 10 minutes; "
          "S3 keeps the old versions for 30 days.")
    return 0


def main(argv: list[str] | None = None, s3=None, root: Path = JOURNALS_DIR, stdin=sys.stdin) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m journal.publish",
        description="Publish a research post from class_files/journals/<slug>/ to /research-posts.",
    )
    parser.add_argument("slug", nargs="?", help="the article folder name")
    parser.add_argument("--dry-run", action="store_true", help="check and show what would happen; write nothing")
    parser.add_argument("--unpublish", metavar="SLUG", help="take an article down: its card, then its files")
    parser.add_argument("--yes", action="store_true", help="with --unpublish: don't ask to confirm")
    parser.add_argument("--root", type=Path, default=None, help=f"articles folder (default {JOURNALS_DIR})")
    try:
        args = parser.parse_args(argv)
        if bool(args.slug) == bool(args.unpublish):
            parser.error("give an article slug, or --unpublish <slug>")
    except SystemExit as stop:
        return int(stop.code or 0)

    root = args.root or root
    try:
        s3 = s3 or _client()
        if args.unpublish:
            return _unpublish(args, s3, stdin)
        return _publish(args, s3, root)
    except PublishError as error:
        print(f"ERROR    {error}")
        return 1
    except LOGIN_ERRORS:
        print("ERROR    your AWS login has expired or is missing.")
        print("Run: aws sso login --profile fintank")
        return 1


if __name__ == "__main__":
    sys.exit(main())
