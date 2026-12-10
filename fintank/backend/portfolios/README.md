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

1. The weekly build runs on **Sunday**, after the Saturday data pipeline run is
   published (owner approves, as usual). Prices are written once a week by that
   run, so they end on Friday. A decision counts only once its trade day (the
   next close, a Monday) is in the data, so each build's last decision is the
   Friday a week earlier, booked at that Monday's close: the live record runs
   about one week behind. The progress line "Market data loaded ... prices to"
   should show the Friday just past; an earlier date means the refresh has not
   landed yet.
2. Log in to AWS:

   ```bash
   aws sso login --profile fintank
   ```

3. Build. Run a dry run first if wanted; it builds and checks but uploads nothing:

   ```bash
   FINTANK_BACKEND=$PWD ../../.venv/bin/python class_files/model_portfolios/build.py small_cap --dry-run
   FINTANK_BACKEND=$PWD ../../.venv/bin/python class_files/model_portfolios/build.py small_cap
   ```

   `FINTANK_BACKEND=$PWD` is optional now that `feat/portfolios` is merged (the
   package finds this folder itself). The command prints a progress line per
   stage (time, peak memory, S3 and FMP requests), then a build id such as
   `20261212-0930`, and uploads the build to the staging area.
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

## Local mode (DEBUG only)

With `DEBUG=True` the staff review API also reads dry runs and diagnostics runs
from a local folder, so they can be reviewed before anything is staged. Point
it at the private package's output folder in `backend/.env`:

```
PORTFOLIOS_LOCAL_DIR=/path/to/class_files/model_portfolios/out
```

If unset, `class_files/model_portfolios/out` is used when it exists. Layout:
`<dir>/<pid>/<build_id>/manifest.json` (written last; a build without it is
invisible) and `<dir>/diagnostics/<run_id>/view.json`. Local builds are listed
with `"source": "local"` and win over a staged build with the same ids; staged
ones carry `"source": "staging"`. If S3 is unreachable in local mode the list
still returns the local builds. Local reads are never cached. With `DEBUG=False`
the folder is ignored entirely. Diagnostics routes: `GET /api/portfolios/review/diagnostics/`
and `GET /api/portfolios/review/diagnostics/<run_id>/`.
