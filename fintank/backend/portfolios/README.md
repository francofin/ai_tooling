# Portfolios: weekly routine and publishing

Model portfolios are built offline, staged to S3, reviewed by staff on a private
page, and then published. The website and Django only read files; nothing is
calculated on the server.

The results shown for any portfolio are research and commentary, not investment
advice.

**The public portfolio page does not exist yet.** Do not run publish until it does.
Publishing only copies the public files and updates the live index; it is safe to
dry-run at any time.

All commands run from `fintank/backend`. The owner runs every command that writes
to S3.

## Weekly routine

1. The Saturday data pipeline run is published (owner approves, as usual).
   The weekly build runs after Monday's close (Monday evening or Tuesday), so
   the decision taken on Friday's close is booked at Monday's close in the
   same build.
2. Log in to AWS:

   ```bash
   aws sso login --profile fintank
   ```

3. Build. Run a dry run first if wanted; it builds and checks but uploads nothing:

   ```bash
   FINTANK_BACKEND=$PWD ../../.venv/bin/python class_files/model_portfolios/build.py small_cap --dry-run
   FINTANK_BACKEND=$PWD ../../.venv/bin/python class_files/model_portfolios/build.py small_cap
   ```

   `FINTANK_BACKEND` is only needed until branch `feat/portfolios` is merged. The
   command prints a build id such as `20261212-0930` and uploads the build to the
   staging area.
4. Review: an owner or teammate who is signed in as staff opens
   `/portfolios/review` on the site and checks the new build.
5. Once the public page exists, publish the reviewed build. Dry run first:

   ```bash
   ../../.venv/bin/python -m portfolios.publish small_cap 20261212-0930 --dry-run
   ../../.venv/bin/python -m portfolios.publish small_cap 20261212-0930
   ```

   It refuses a build whose checks failed, a build that is not in the staging
   index, and any file that fails validation. The live index is written last.
   On an expired login it prints `Run: aws sso login --profile fintank`.

## Discarding a staged build

A staged build that should not be reviewed or published can be removed. Dry run
first:

```bash
FINTANK_BACKEND=$PWD ../../.venv/bin/python class_files/model_portfolios/stage.py --discard small_cap 20261212-0930 --dry-run
FINTANK_BACKEND=$PWD ../../.venv/bin/python class_files/model_portfolios/stage.py --discard small_cap 20261212-0930
```

It asks for confirmation (`--yes` skips the question), removes the build from the
staging index first, then deletes its staged files. It refuses the build that is
currently published. The next build continues from the latest build still staged.

## Taking a portfolio down

```bash
../../.venv/bin/python -m portfolios.publish --unpublish small_cap
```

It asks for confirmation (`--yes` skips the question), removes the portfolio from
the live index first, then deletes its live files. `--dry-run` lists what would
be deleted.
