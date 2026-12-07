# One-Command Research Post Publishing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `python -m journal.publish <slug>` checks an article folder and publishes it to `/research-posts`, so edits show within 10 minutes and `--unpublish` takes an article down.

**Architecture:** A new module `backend/journal/publish.py`: pure check and index-merge functions, S3 upload and delete through an injected boto3 client, and a `main(argv)` CLI. It reuses `journal/article_store.py` for frontmatter parsing and rendering. One site change in `article_store.py` keys the article-body cache on a `version` the command writes into `index.json`.

**Tech Stack:** Python 3.12, Django test runner, boto3, moto 5.2.4 (`mock_aws`), PyYAML and python-markdown (already used by `article_store`).

**Spec:** `fintank/docs/superpowers/specs/2026-12-07-journal-publish-design.md`

## Global Constraints

- Bucket `thetradingfloor`, prefix `journal/`; manifest key `journal/index.json`; article key `journal/<slug>/article.md`; images under `journal/<slug>/images/`.
- Slug regex: `^[a-z0-9_-]+$`.
- Required header fields: `title`, `description`, `published` (YYYY-MM-DD). Optional: `category`, `banner`, `image`.
- Upload order: images, then `article.md`, then `index.json` last. Never upload `*:Zone.Identifier` or files the article doesn't link to.
- Other articles' entries in `index.json` keep their values; only this slug's entry is added or replaced. A new entry goes first in the list.
- `version` = the first 12 hex characters of sha256 over `article.md` bytes plus each uploaded file's relative path and bytes, in sorted path order.
- Article cache key: `journal:article:<slug>:<version>` when the entry has a version, else `journal:article:<slug>:v1` (unchanged for the four August articles).
- Image-size warning above 2 MB (2 * 1024 * 1024 bytes).
- AWS profile from `AWS_PROFILE`, default `fintank`. Claude sessions run `--dry-run` only; the owner runs real publishes.
- Content types: `.png` image/png, `.jpg`/`.jpeg` image/jpeg, `.gif` image/gif, `.webp` image/webp, `.svg` image/svg+xml, `.md` `text/markdown; charset=utf-8`, `index.json` application/json.
- Never `git commit -a`; stage exact paths and check `git diff --cached --stat`.

## Review Focus

1. `published: 2026-12-07` parses in YAML as a `datetime.date`, not a string. The card must still say `"2026-12-07"`, and `json.dumps` must not crash (Task 2 test `test_published_date_object_becomes_iso_string`).
2. Windows-authored files: CRLF line endings and a BOM in `article.md` must parse like LF (Task 2 test `test_crlf_and_bom_header_parses`).
3. Link spellings: `./images/x.png`, `images/x.png "Title"` and raw `<img src="images/x.png">` all mean `images/x.png`. Full URLs are not checked or uploaded (Task 2 test `test_link_spellings_resolve_to_the_same_file`).
4. Republishing after renaming or removing an image: the old object must be deleted after the new index is written, not before, and nothing outside `journal/<slug>/` may be touched (Task 3 test `test_republish_deletes_stale_files_after_index`).
5. A first-ever publish with no `journal/index.json` starts from `{"articles": []}`; any other read error stops before uploading anything (Task 3 tests `test_missing_manifest_starts_empty`, `test_unreadable_manifest_uploads_nothing`).

---

## Setup (before Task 1)

The worktree is `../ai_tooling-worktrees/journal-publish` on branch `feat/journal-publish` (design commit `a44194f`). Django settings need the backend env file:

```bash
ln -s /home/franc/projects/ai_agents/ai_tooling/fintank/backend/.env /home/franc/projects/ai_agents/ai_tooling-worktrees/journal-publish/fintank/backend/.env
```

Test command used throughout, run from the worktree's `fintank/backend`:

```bash
/home/franc/projects/ai_agents/ai_tooling/.venv/bin/python manage.py test journal -v 2
```

Expected now: all existing journal tests pass. The tests use an in-memory cache (`isolated_cache` in `journal/tests.py`); new test classes must use it too, so they never touch the real Redis.

---

### Task 1: Version-keyed article cache (site change)

**Files:**
- Modify: `backend/journal/article_store.py` (`_card_fields`, `get_article`)
- Test: `backend/journal/tests.py` (new class `VersionCacheTests`, decorated `@isolated_cache`)

**Interfaces:**
- Produces: card dicts from `_card_fields` now carry `"version": str` (`""` when absent). `get_article(slug)` uses the version cache key from Global Constraints.

- [ ] **Step 1: Write the failing tests** (reuse `GetArticleTests._with_s3`'s fake-read pattern):
  - `test_card_carries_version`: a manifest entry with `"version": "abc123def456"` gives `get_article_index()[0]["version"] == "abc123def456"`; an entry without one gives `""`.
  - `test_new_version_is_served_after_index_refresh`: publish v1 (manifest version `"aaa"`, body "First"), call `get_article`; change the fake files to version `"bbb"` and body "Second", run `cache.delete("journal:index:v1")` (the 10-minute expiry), call again → the html contains "Second".
  - `test_unversioned_entry_keeps_v1_key`: after `get_article("private-credit")` with the existing `MANIFEST`, `cache.get("journal:article:private-credit:v1")` is not None.
- [ ] **Step 2: Run** the test command. Expected: the 3 new tests FAIL (no `version` key; the stale body is served).
- [ ] **Step 3: Implement.** `_card_fields` adds `"version": _as_text(entry.get("version")).strip()`. `get_article` resolves the index entry first (`get_article_index()`, already cached) and builds the cache key from its version; the rest of the function is unchanged.
- [ ] **Step 4: Run** the test command. Expected: all journal tests PASS.
- [ ] **Step 5: Commit**
```bash
git add fintank/backend/journal/article_store.py fintank/backend/journal/tests.py
git commit -m "feat(journal): key the article cache on the manifest version"
```

---

### Task 2: Article checks (`load_article`)

**Files:**
- Create: `backend/journal/publish.py`
- Test: `backend/journal/test_publish.py` (Django `TestCase` classes, files written to `tempfile.TemporaryDirectory`)

**Interfaces:**
- Consumes: `article_store.split_frontmatter`, `article_store.render_markdown`.
- Produces:
  - `JOURNALS_DIR: Path` = `Path(__file__).resolve().parents[1] / "class_files" / "journals"`
  - `@dataclass Article: slug: str; folder: Path; meta: dict; body: str; files: list[str]` (relative POSIX paths to upload, `article.md` excluded, sorted); `version: str`
  - `@dataclass Report: errors: list[str]; warnings: list[str]` (with property `ok -> bool`)
  - `load_article(slug: str, root: Path = JOURNALS_DIR) -> tuple[Article | None, Report]`. It returns `None` when there are errors.
  - `card_entry(article: Article) -> dict` with keys in this order: `slug, title, description, category, published, banner, image, version`. `published` is an ISO string; empty optional fields are omitted.

- [ ] **Step 1: Write the failing tests.** Use a helper `make(root, slug, md, images={"banner.png": b"x"})` that writes `<root>/<slug>/article.md` and `images/*`. Each error test asserts that `article is None` and that the expected substring is in `" ".join(report.errors)`:
  - `test_valid_article_loads`: a header with all fields, linking `images/fig1.png` and `banner: images/banner.png` → `report.ok`, `article.files == ["images/banner.png", "images/fig1.png"]`, and `len(article.version) == 12`.
  - `test_bad_slug` (`"Bad Slug"` → "slug"), `test_missing_folder_or_article_md` ("article.md").
  - `test_missing_required_fields` (no description → "description"), `test_bad_published_date` (`published: 7 Dec 2026` → "published").
  - `test_missing_linked_image` (`![x](images/nope.png)` → "images/nope.png"), `test_missing_banner_file` ("banner").
  - `test_link_spellings_resolve_to_the_same_file`: `![a](./images/x.png)`, `![b](images/x.png "T")` and `<img src="images/x.png">` → ok, `files` contains `"images/x.png"` once; `![c](https://example.com/y.png)` is not in `files`.
  - `test_stray_backslash_fails`: the body contains `\$5` → an error mentioning "backslash".
  - `test_warnings_do_not_block`: an unlinked `images/spare.png`, an image of 2 MB + 1 byte, a body starting `# Title` and a body linking the banner image each give one warning, `report.ok` stays True, and `spare.png` is not in `files`.
  - `test_zone_identifier_files_never_listed`: a file `images/fig1.png:Zone.Identifier` is not in `files` and gives no warning.
  - `test_published_date_object_becomes_iso_string`: `card_entry(article)["published"] == "2026-12-07"`, and `json.dumps(card_entry(article))` succeeds.
  - `test_crlf_and_bom_header_parses`: the same valid article written with `\r\n` and a leading `﻿` → ok, with the same title.
  - `test_version_changes_when_an_image_changes`: rewriting `images/fig1.png` with other bytes changes `version`.
- [ ] **Step 2: Run** the test command. Expected: FAIL (ImportError: `journal.publish`).
- [ ] **Step 3: Implement `load_article` and `card_entry`.** Find links with the two regexes in `class_files/journals/prepare_upload.py` (`MD_IMAGE`, `HTML_IMAGE`; copy them, since that file is gitignored). Normalise a path by stripping a leading `./`; skip anything matching `article_store.ABSOLUTE_URL`. The stray-text check works on the rendered HTML with tags stripped: any `\` or `**` is an error. Read files as bytes; decode `article.md` as UTF-8.
- [ ] **Step 4: Run** the test command. Expected: PASS.
- [ ] **Step 5: Commit**
```bash
git add fintank/backend/journal/publish.py fintank/backend/journal/test_publish.py
git commit -m "feat(journal): article checks for one-command publishing"
```

---

### Task 3: Index merge, publish and unpublish against S3

**Files:**
- Modify: `backend/journal/publish.py`
- Test: `backend/journal/test_publish.py` (new classes under `@mock_aws`. Each `setUp` sets fake `AWS_*` env vars, creates bucket `thetradingfloor` in `us-east-1` and seeds `journal/index.json` with two other articles)

**Interfaces:**
- Consumes: `Article`, `card_entry` (Task 2).
- Produces:
  - `merge_index(live: dict, entry: dict) -> dict`: replaces the entry with the same slug in place, else inserts at index 0; does not mutate `live`.
  - `remove_from_index(live: dict, slug: str) -> dict`
  - `read_index(s3, bucket: str = BUCKET) -> dict`: `{"articles": []}` on NoSuchKey; raises `PublishError` on any other error.
  - `publish(article: Article, s3, bucket: str = BUCKET, dry_run: bool = False) -> list[str]`: returns the keys written, in order (with `dry_run`, the keys it would write, and it writes nothing).
  - `unpublish(slug: str, s3, bucket: str = BUCKET, dry_run: bool = False) -> list[str]`: returns the keys deleted.
  - `class PublishError(Exception)`

- [ ] **Step 1: Write the failing tests:**
  - `test_merge_keeps_other_entries`: the two seeded entries are equal (`==`) before and after; the new one is at position 0; republishing the same slug replaces it in place (the list length is unchanged).
  - `test_publish_uploads_in_order`: the returned keys are the images (sorted), then `journal/<slug>/article.md`, then `journal/index.json` last; each object's `ContentType` matches Global Constraints; the index entry equals `card_entry(article)`.
  - `test_dry_run_writes_nothing`: the bucket's object list and `index.json` bytes are unchanged.
  - `test_republish_deletes_stale_files_after_index`: publish with `images/old.png`, then republish without it → `old.png` is gone, the other article's objects are untouched, and in the returned sequence `journal/index.json` comes before the stale delete (record it with a `("delete", key)` tuple, or check the order with a client wrapper that logs calls).
  - `test_missing_manifest_starts_empty`: delete the seeded index first → after publishing, the index has exactly one article.
  - `test_unreadable_manifest_uploads_nothing`: the seeded `index.json` content is `"not json"` → raises `PublishError`, and no `journal/<slug>/` object exists.
  - `test_unpublish_removes_card_then_files`: the card is gone from the index, every key under `journal/<slug>/` is deleted, and the other articles are untouched.
  - `test_unpublish_unknown_slug_raises`: a `PublishError` mentioning the slug; nothing is changed.
- [ ] **Step 2: Run** the test command. Expected: the new tests FAIL (names undefined).
- [ ] **Step 3: Implement.** `publish`: read the index (abort on error) → `put_object` each file with its content type → `article.md` → write the merged index as `json.dumps(..., indent=2, ensure_ascii=False) + "\n"` → list `journal/<slug>/` and delete keys not in this upload. `unpublish`: write the index without the card first, then delete every key under the prefix (paginate `list_objects_v2`).
- [ ] **Step 4: Run** the test command. Expected: PASS.
- [ ] **Step 5: Commit**
```bash
git add fintank/backend/journal/publish.py fintank/backend/journal/test_publish.py
git commit -m "feat(journal): publish and unpublish research posts to S3"
```

---

### Task 4: Command line and how-to

**Files:**
- Modify: `backend/journal/publish.py` (`main`, `if __name__ == "__main__"`)
- Create: `backend/journal/README.md`
- Test: `backend/journal/test_publish.py` (class `CliTests`, under `@mock_aws`)

**Interfaces:**
- Consumes: everything above.
- Produces: `main(argv: list[str] | None = None, s3=None, root: Path = JOURNALS_DIR, stdin=sys.stdin) -> int` with exit codes 0 (published, dry run or unpublished), 1 (check errors or `PublishError`), 2 (usage). Usage: `<slug> [--dry-run]` | `--unpublish <slug> [--yes] [--dry-run]`.

- [ ] **Step 1: Write the failing tests** (capture stdout with `contextlib.redirect_stdout`):
  - `test_dry_run_prints_plan_and_card_returns_0`: the output contains "DRY RUN", each key it would write, and the card title; the bucket is unchanged.
  - `test_errors_print_and_return_1`: an article with a missing image → exit 1, the output lists the error, and nothing is written.
  - `test_warnings_printed_but_publishes`: exit 0, the output contains "WARNING", and the object exists.
  - `test_unpublish_asks_for_confirmation`: stdin `"n\n"` → exit 1 and nothing deleted; stdin `"y\n"` → deleted; `--yes` skips the prompt.
  - `test_published_output_says_when_it_shows`: the output contains `https://www.thefintank.com/research-posts/<slug>` and "within 10 minutes".
- [ ] **Step 2: Run** the test command. Expected: FAIL.
- [ ] **Step 3: Implement `main`** with argparse. When `s3` is None, build `boto3.Session(profile_name=os.environ.get("AWS_PROFILE", "fintank")).client("s3")`. Under `__main__`, run `os.environ.setdefault("DJANGO_SETTINGS_MODULE", "fintank_backend.settings")` and `django.setup()` before calling `sys.exit(main())`; this runs from `fintank/backend`, where `backend/.env` is read. On an expired SSO token (botocore `TokenRetrievalError` / `SSOTokenLoadError`), print `Run: aws sso login --profile fintank` and return 1.
- [ ] **Step 4: Write `backend/journal/README.md`**, "Publishing a research post": the folder layout, the header block (copied from the spec), the three commands from the spec run from `fintank/backend` with `../../.venv/bin/python -m journal.publish`, what each check means, the 10-minute delay, and that the files stay in gitignored `class_files/journals/`.
- [ ] **Step 5: Run** the test command. Expected: PASS. Then run a dry run against the real article, read-only: `/home/franc/projects/ai_agents/ai_tooling/.venv/bin/python -m journal.publish ai_buildout_repricing --dry-run --root /home/franc/projects/ai_agents/ai_tooling/fintank/backend/class_files/journals`. Expected: no errors, and 8 image keys, `article.md` and `index.json` listed. (`--root` is the one extra option this needs, because the worktree has no `class_files/`. Add it to argparse, defaulting to `JOURNALS_DIR`.)
- [ ] **Step 6: Commit**
```bash
git add fintank/backend/journal/publish.py fintank/backend/journal/test_publish.py fintank/backend/journal/README.md
git commit -m "feat(journal): publish command line and how-to"
```

---

## After the tasks

- Full backend suite: `/home/franc/projects/ai_agents/ai_tooling/.venv/bin/python manage.py test`. Expect only the known local failure `test_allauth_uses_the_last_proxy_hop`.
- Hand over the branch with a PR title and description. After merge (it deploys api and web, since the change touches `fintank/`), the owner republishes `ai_buildout_repricing` once with the command, to write its `version`, and checks the article still loads.
- Private docs: add the command to the operations section of `project_overview.md` and to RECENT_CHANGES, then run `build_overview.py`.
- Cleanup: remove the `backend/.env` symlink, then `git worktree remove ../ai_tooling-worktrees/journal-publish`, and delete the branch.
