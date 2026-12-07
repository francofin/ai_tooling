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

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from . import article_store

JOURNALS_DIR = Path(__file__).resolve().parents[1] / "class_files" / "journals"

ARTICLE = "article.md"
IMAGES = "images"
SLUG = re.compile(r"^[a-z0-9_-]+$")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
REQUIRED = ("title", "description", "published")
BIG_IMAGE = 2 * 1024 * 1024
# Windows copies carry `<name>:Zone.Identifier` alternate-stream files.
ZONE = ":Zone.Identifier"

MD_IMAGE = re.compile(r"!\[(?P<alt>[^\]]*)\]\((?P<path>[^)\s]+)(?P<title>\s+[^)]*)?\)")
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


def _local(path: str) -> str | None:
    """An article-relative path as a folder path, or None for a full URL."""
    path = (path or "").strip()
    if not path or article_store.ABSOLUTE_URL.match(path):
        return None
    return path[2:] if path.startswith("./") else path


def linked_paths(body: str) -> list[str]:
    """Every local file the body links to, in order, without repeats."""
    found = [m.group("path") for m in MD_IMAGE.finditer(body)]
    found += [m.group("path") for m in HTML_IMAGE.finditer(body)]
    return list(dict.fromkeys(p for p in map(_local, found) if p))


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
        rel = _local(str(meta.get(name) or ""))
        if rel is None:
            continue
        if (folder / rel).is_file():
            files.append(rel)
        else:
            report.errors.append(f"header: {name} '{rel}' not found in the folder")

    links = linked_paths(body)
    for rel in links:
        if (folder / rel).is_file():
            files.append(rel)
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
    banner = _local(str(meta.get("banner") or ""))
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
        "banner": _local(str(meta.get("banner") or "")) or "",
        "image": _local(str(meta.get("image") or "")) or "",
        "version": article.version,
    }
    return {key: value for key, value in entry.items() if value}
