"""Publish a reviewed, staged portfolio build to the live area.

    cd fintank/backend
    ../../.venv/bin/python -m portfolios.publish <pid> <build_id> --dry-run
    ../../.venv/bin/python -m portfolios.publish <pid> <build_id>
    ../../.venv/bin/python -m portfolios.publish --unpublish <pid> [--yes]

Only the build's public files are copied, to live_prefix(pid, version); the
live index is written last, so it never points at a missing file. See README.md.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

import botocore.exceptions

from . import contract

# An expired or missing AWS login; main() turns these into one clear hint.
LOGIN_ERRORS = (
    botocore.exceptions.NoCredentialsError,
    botocore.exceptions.TokenRetrievalError,
    botocore.exceptions.SSOTokenLoadError,
    botocore.exceptions.UnauthorizedSSOTokenError,
)
LOGIN_HINT = "Run: aws sso login --profile fintank"


class PublishError(Exception):
    """Something stopped a publish before it could finish safely."""


def _client():
    import boto3

    return boto3.Session(profile_name=os.environ.get("AWS_PROFILE", "fintank")).client("s3")


def _check_pid(pid: str) -> None:
    if not isinstance(pid, str) or not re.fullmatch(contract.PID_RE, pid):
        raise PublishError("portfolio id: lowercase letters, digits and '_' only (max 40)")


def _check_build_id(build_id: str) -> None:
    if not isinstance(build_id, str) or not re.fullmatch(contract.BUILD_ID_RE, build_id):
        raise PublishError("build id must look like 20261212-0930")


def _read_bytes(s3, bucket: str, key: str) -> bytes | None:
    try:
        return s3.get_object(Bucket=bucket, Key=key)["Body"].read()
    except s3.exceptions.NoSuchKey:
        return None


def _read_json(s3, bucket: str, key: str):
    raw = _read_bytes(s3, bucket, key)
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except ValueError as error:
        raise PublishError(f"{key} is not valid JSON: {error}") from error


def _live_index(s3, bucket: str) -> dict:
    index = _read_json(s3, bucket, contract.LIVE_INDEX_KEY)
    if index is None:
        return {"portfolios": []}
    if not isinstance(index, dict) or not isinstance(index.get("portfolios"), list):
        raise PublishError(f"{contract.LIVE_INDEX_KEY} has no 'portfolios' list")
    return index


def _index_body(index: dict) -> bytes:
    return (json.dumps(index, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _put(s3, bucket: str, key: str, body: bytes) -> None:
    s3.put_object(Bucket=bucket, Key=key, Body=body, ContentType="application/json")


def _keys_under(s3, bucket: str, prefix: str) -> list[str]:
    pages = s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix)
    return [obj["Key"] for page in pages for obj in page.get("Contents", [])]


def publish(pid: str, build_id: str, s3, bucket: str = contract.BUCKET,
            dry_run: bool = False) -> list[str]:
    """Copy a staged build's public files live, then update the live index last.

    Returns the keys written (or that would be), the index last."""
    _check_pid(pid)
    _check_build_id(build_id)

    staged = _read_json(s3, bucket, contract.STAGING_INDEX_KEY) or {}
    if not any(b.get("portfolio_id") == pid and b.get("build_id") == build_id
               for b in staged.get("builds", [])):
        raise PublishError(f"build {pid}/{build_id} is not in {contract.STAGING_INDEX_KEY}")

    prefix = contract.staging_prefix(pid, build_id)
    manifest = _read_json(s3, bucket, f"{prefix}/{contract.MANIFEST}")
    if manifest is None:
        raise PublishError(f"{prefix}/{contract.MANIFEST} not found")
    if manifest.get("checks_verdict") not in ("pass", "warn"):
        raise PublishError(f"checks verdict is {manifest.get('checks_verdict')!r}: "
                           "a failed build is never published")
    if (manifest.get("portfolio_id"), manifest.get("build_id")) != (pid, build_id):
        raise PublishError("manifest does not match the portfolio and build id")
    if not isinstance(manifest.get("name"), str) or not manifest["name"].strip():
        raise PublishError("manifest has no portfolio name")

    names = manifest.get("files", {}).get("public", [])
    unknown = [n for n in names if n not in contract.PUBLIC_FILES]
    if unknown:
        raise PublishError(f"manifest lists non-public file(s) as public: {', '.join(unknown)}")
    missing_listed = [n for n in contract.PUBLIC_FILES if n not in names]
    if missing_listed:
        raise PublishError(f"manifest does not list: {', '.join(missing_listed)}")

    files: dict[str, bytes] = {}
    problems: list[str] = []
    for name in names:
        raw = _read_bytes(s3, bucket, f"{prefix}/public/{name}")
        if raw is None:
            problems.append(f"{name}: listed in the manifest but missing from {prefix}/public/")
            continue
        try:
            payload = json.loads(raw)
        except ValueError:
            problems.append(f"{name}: not valid JSON")
            continue
        if not isinstance(payload, dict):
            problems.append(f"{name}: not a JSON object")
            continue
        problems += contract.validate_file(name, payload)
        files[name] = raw
    if problems:
        raise PublishError("; ".join(problems))

    version = contract.public_version(files)
    summary = json.loads(files["summary.json"])
    entry = {
        "portfolio_id": pid, "name": manifest.get("name"), "version": version,
        "build_id": build_id, "as_of": summary["as_of"],
        "inception_date": manifest.get("inception_date"),
    }
    index = _live_index(s3, bucket)
    others = [e for e in index["portfolios"] if e.get("portfolio_id") != pid]
    merged = {**index, "portfolios": others + [entry]}

    live = contract.live_prefix(pid, version)
    plan = [f"{live}/{name}" for name in names] + [contract.LIVE_INDEX_KEY]
    if dry_run:
        return plan
    for name in names:
        _put(s3, bucket, f"{live}/{name}", files[name])
    _put(s3, bucket, contract.LIVE_INDEX_KEY, _index_body(merged))
    return plan


def unpublish(pid: str, s3, bucket: str = contract.BUCKET, dry_run: bool = False,
              yes: bool = False) -> list[str]:
    """Remove the portfolio's live index entry first, then delete its live files.

    Returns the keys deleted (or that would be)."""
    _check_pid(pid)
    index = _live_index(s3, bucket)
    if not any(e.get("portfolio_id") == pid for e in index["portfolios"]):
        raise PublishError(f"no portfolio '{pid}' in {contract.LIVE_INDEX_KEY}")
    keys = _keys_under(s3, bucket, f"{contract.LIVE_PREFIX}/{pid}/")
    if dry_run:
        return keys
    if not yes:
        print(f"Unpublish '{pid}': remove it from the live index, then delete {len(keys)} file(s).")
        print("Type y to go ahead: ", end="", flush=True)
        if input().strip().lower() not in ("y", "yes"):
            raise PublishError("cancelled; nothing changed")
    remaining = [e for e in index["portfolios"] if e.get("portfolio_id") != pid]
    _put(s3, bucket, contract.LIVE_INDEX_KEY, _index_body({**index, "portfolios": remaining}))
    for start in range(0, len(keys), 1000):
        chunk = keys[start:start + 1000]
        response = s3.delete_objects(Bucket=bucket,
                                     Delete={"Objects": [{"Key": k} for k in chunk]})
        errors = response.get("Errors") or []
        if errors:
            failed = ", ".join(f"{e.get('Key')} ({e.get('Code')})" for e in errors[:5])
            raise PublishError(f"{len(errors)} live file(s) could not be deleted: {failed}; "
                               "the index entry is already removed, so nothing links to them; "
                               "delete them by hand")
    return keys


def main(argv: list[str] | None = None, s3=None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m portfolios.publish",
        description="Publish a staged, reviewed portfolio build to the live area.")
    parser.add_argument("pid", nargs="?", help="portfolio id, e.g. small_cap")
    parser.add_argument("build_id", nargs="?", help="the staged build, e.g. 20261212-0930")
    parser.add_argument("--dry-run", action="store_true", help="show what would happen; write nothing")
    parser.add_argument("--unpublish", metavar="PID", help="take a portfolio down: index entry, then files")
    parser.add_argument("--yes", action="store_true", help="with --unpublish: don't ask to confirm")
    try:
        args = parser.parse_args(argv)
        if args.unpublish and (args.pid or args.build_id):
            parser.error("--unpublish takes only a portfolio id")
        if not args.unpublish and not (args.pid and args.build_id):
            parser.error("give <pid> <build_id>, or --unpublish <pid>")
    except SystemExit as stop:
        return int(stop.code or 0)

    try:
        s3 = s3 or _client()
        if args.unpublish:
            keys = unpublish(args.unpublish, s3, dry_run=args.dry_run, yes=args.yes)
            label = "DRY RUN: would delete" if args.dry_run else "Deleted"
            print(f"{label} {len(keys)} file(s) after removing the index entry:")
        else:
            keys = publish(args.pid, args.build_id, s3, dry_run=args.dry_run)
            label = "DRY RUN: would write" if args.dry_run else "Wrote"
            print(f"{label} {len(keys)} file(s), live index last:")
        for key in keys:
            print(f"  {key}")
        if args.dry_run:
            print("DRY RUN: nothing was written.")
        return 0
    except PublishError as error:
        print(f"ERROR    {error}")
        return 1
    except LOGIN_ERRORS:
        print("ERROR    your AWS login has expired or is missing.")
        print(LOGIN_HINT)
        return 1
    except botocore.exceptions.ClientError as error:
        print(f"ERROR    S3 request failed: {error.response.get('Error', {}).get('Code', '?')}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
