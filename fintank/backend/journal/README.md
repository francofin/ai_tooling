# Publishing a research post

Articles on `/research-posts` are markdown files in S3 (`thetradingfloor/journal/`).
There is no database. `journal/index.json` lists the cards, and Django renders
`journal/<slug>/article.md`. One command checks an article and publishes it.

## 1. Put the article in place

```
fintank/backend/class_files/journals/<slug>/
  article.md
  images/
    banner.png        wide banner; it carries its own headline and date
    fig1-....png      figures
```

The folder name is the slug and becomes the URL `/research-posts/<slug>`. Use
lowercase letters, digits, `_` or `-` only. `class_files/` is gitignored, so drafts
never reach the public repo.

## 2. Start `article.md` with a header block

```yaml
---
title: "…"
description: "…"            # one sentence for the card
category: "Sector Review"   # free text; shown upper-case on the card
published: 2026-12-07
banner: images/banner.png
image: images/banner.png    # card image; usually the banner
---
```

Then the body, starting at the first section. Don't repeat the title or the
banner: the page draws the banner, and the banner carries the headline. Link
images as `![Figure 1](images/fig1-drawdown.png)`.

## 3. Publish

From `fintank/backend`, logged in with `aws sso login --profile fintank`:

```
../../.venv/bin/python -m journal.publish <slug> --dry-run
../../.venv/bin/python -m journal.publish <slug>
```

The dry run makes every check and lists what would be uploaded, without writing
anything. The real run uploads the images, then `article.md`, then the card list
last. The article shows within 10 minutes, when the site's card list refreshes.

**Errors (nothing is uploaded):** a bad slug; no `article.md`; a missing title,
description or `published` date (it must be YYYY-MM-DD); a linked image or the
banner missing from the folder; an image path outside the article folder (`..`,
a leading `/`, or a `C:\` computer path); a stray `\` or `**` that would show in the text
(write `$`, not `\$`).

**Warnings (still publishes):** an image nothing links to (it is not uploaded); an
image over 2 MB; a body starting with a `# ` title, or showing the banner again.

Windows `:Zone.Identifier` files are never uploaded.

## Edit or take down

- **Edit:** change the files and run the command again. The update shows within 10
  minutes. Images the new version no longer uses stay in the bucket (the site serves
  the old version for up to 10 minutes) and are listed; they are harmless, and
  `--unpublish` removes everything.
- **Take down:** `../../.venv/bin/python -m journal.publish --unpublish <slug>`
  removes the card, then the files, after you confirm (`--yes` skips the prompt).
  S3 keeps old versions for 30 days.

Design: `docs/superpowers/specs/2026-12-07-journal-publish-design.md`.
