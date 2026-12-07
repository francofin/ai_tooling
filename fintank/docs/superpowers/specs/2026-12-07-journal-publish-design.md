# One-command publishing for research posts (`/research-posts`)

Date: 2026-12-07. Size: small change. Status: design for owner approval.

## Why

The owner writes research articles as finished markdown with images and wants them on
`/research-posts` by running one command. Today that takes a review file (`prep.json`), a
prepare script built to clean up generated articles (`class_files/journals/prepare_upload.py`)
and `aws s3` commands typed by hand. The first owner-written article
(`ai_buildout_repricing`, 2026-12-07) was published by hand. This design turns those steps
into one command.

## Goals

- One command publishes a new article or republishes an edited one.
- Nothing reaches the bucket unless the article passes the same checks we ran by hand.
- An edit shows on the site within 10 minutes (today an article body is cached for 24 h).
- A way to take an article down.

## Non-goals

- No upload page on the site, and no publishing from git or CI (approaches B and C, below).
- No clean-up of generated articles: the owner provides final markdown. `prepare_upload.py`
  stays where it is, unused; the four August articles are already live.
- No change to how articles look on the page or the card.

## Anti-goals

- Drafts or images appearing in the public `ai_tooling` repo. Articles stay in
  `backend/class_files/journals/`, which `fintank/.gitignore` already ignores.
- A half-published article, such as a card pointing at a missing body or broken images.
- Dropping or changing other articles' cards as a side effect.

## Approaches (owner picked A on 2026-12-07)

- **A. Local command (picked).** A Python command run on the owner's machine with their
  `fintank` AWS login. It checks, uploads and updates `index.json`. It needs the least code,
  repeats exactly what worked by hand, and keeps drafts off GitHub.
- **B. Publish on git push.** Rejected: the repo is public, so drafts and images would be
  visible before publishing; every article would add ~1.5 MB to the repo; CI would need
  write access to the bucket.
- **C. Upload page on the site.** Rejected for now: the most work to build (login, file
  handling), and uploads would pass through the 4 GB server.

## Author's layout (agreed)

```
backend/class_files/journals/<slug>/
  article.md          header block, then the body
  images/             banner.png plus figures, linked as images/<file>
```

The header block (YAML frontmatter, already read by `journal/article_store.py`):

```yaml
---
title: "…"
description: "…"            # one sentence for the card
category: "Sector Review"   # free text; shown upper-case on the card
published: 2026-12-07
banner: images/banner.png   # wide banner, carries its own headline
image: images/banner.png    # card image; the owner uses the banner
---
```

The body starts at the first section: no repeated title, subtitle or banner, because the
page draws the banner, and the banner art carries the headline.

## The command

Run from `fintank/backend`:

```
../../.venv/bin/python -m journal.publish <slug> --dry-run
../../.venv/bin/python -m journal.publish <slug>
../../.venv/bin/python -m journal.publish --unpublish <slug>
```

**Checks (all must pass before any upload):**
- The slug is lowercase letters, digits, `_` or `-`, and the folder has `article.md`.
- The header parses and has a title, description and `published` date (YYYY-MM-DD);
  `banner`/`image`, if given, point at files that exist.
- Every image the body links to (markdown or `<img>`) exists in the folder. Links to full
  URLs are allowed.
- The body renders through `article_store.render_markdown` with no stray `\` or leftover `**`.
- Warnings that don't block: images nothing links to (not uploaded); an image over 2 MB; a body
  starting with an `# ` title or the banner image (the duplicates we removed by hand).

**Upload order:**
1. Read the live `journal/index.json`.
2. Upload the linked images and the banner/card image, then `article.md`. Never upload
   `*:Zone.Identifier` or unlinked files.
3. Write `index.json` last: the other articles' entries are kept byte-for-byte; this
   article's entry is added or replaced from its header, plus a `version` (a short hash of
   `article.md` and its images).

`--dry-run` runs every check and prints what would be uploaded and the new card, without
writing anything.

**Unpublish:** removes the card from `index.json` and deletes the article's files under
`journal/<slug>/`. The bucket keeps old versions for 30 days, so it can be undone. It asks
for confirmation unless `--yes` is passed.

## Site change (for edits)

`get_article` caches the body under `journal:article:<slug>:v1` for 24 h. It will key the
cache on the card's `version` instead (`journal:article:<slug>:<version>`). The card list
refreshes every 10 minutes, so a republished article shows within 10 minutes, with no
server step. Entries without a `version` (the four August articles) keep the current key.
`_card_fields` passes `version` through.

## Credentials and access

The command uses boto3 with the `fintank` profile (`AWS_PROFILE`, default `fintank`).
The owner's SSO role can write to `thetradingfloor/journal/*` (proven 2026-12-07). Claude
sessions stay read-only: they may run `--dry-run`, but the owner runs the real publish.

## Left to the builder

- Module layout inside `backend/journal/` (`publish.py`, runnable with `-m`), how Django
  settings are stubbed for the render check, and output wording.
- Tests in `journal/tests.py` style: checks, index merge (other entries untouched), upload
  order, Zone/unlinked exclusion, the version cache key; S3 mocked (moto is already used by
  the pipeline tests).
- Content types on upload (`image/png`, `image/jpeg`, `text/markdown; charset=utf-8`).
- A short "Publishing a research post" section in the journal app, linked from the private
  docs' operations section after merge.
