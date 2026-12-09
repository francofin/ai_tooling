"""Reads dry runs and diagnostics runs from a local folder (DEBUG only).

Layout: <dir>/<pid>/<build_id>/{manifest.json, public/*.json, review/*.json}
and <dir>/diagnostics/<run_id>/view.json. A build is visible only once its
manifest exists (the build writes it last). Nothing here is cached.
"""
import json
import logging
import re
from pathlib import Path

from django.conf import settings

from . import contract
from .store import BuildNotFound

logger = logging.getLogger(__name__)

DIAGNOSTICS = "diagnostics"
VIEW = "view.json"
INDEX_KEYS = (
    "portfolio_id", "build_id", "name", "rules_version", "created_at",
    "inception_date", "checks_verdict", "version",
)


def local_dir():
    """The local folder, or None unless DEBUG is on and the folder exists."""
    if not settings.DEBUG:
        return None
    configured = getattr(settings, "PORTFOLIOS_LOCAL_DIR", "")
    path = Path(configured) if configured else Path(settings.BASE_DIR) / "class_files/model_portfolios/out"
    return path if path.is_dir() else None


def _valid_pid(value):
    return isinstance(value, str) and re.fullmatch(contract.PID_RE, value) is not None


def _valid_build_id(value):
    return isinstance(value, str) and re.fullmatch(contract.BUILD_ID_RE, value) is not None


def _read_json(path):
    with open(path, "rb") as handle:
        return json.loads(handle.read().decode("utf-8"))


def _inside(root, path):
    try:
        return path.resolve().is_relative_to(root.resolve())
    except OSError:
        return False


def _safe_dirs(parent, pattern):
    """Child directories of `parent` whose names match the pattern and stay inside it."""
    if not parent.is_dir():
        return []
    return [
        child for child in parent.iterdir()
        if child.is_dir() and re.fullmatch(pattern, child.name) and _inside(parent, child)
    ]


def local_index():
    root = local_dir()
    if root is None:
        return []
    entries = []
    for pid_dir in _safe_dirs(root, contract.PID_RE):
        if pid_dir.name == DIAGNOSTICS:
            continue
        for build_dir in _safe_dirs(pid_dir, contract.BUILD_ID_RE):
            manifest_path = build_dir / contract.MANIFEST
            if not manifest_path.is_file():
                continue
            try:
                manifest = _read_json(manifest_path)
            except (OSError, ValueError):
                logger.warning("portfolios: unreadable local manifest %s", manifest_path)
                continue
            if not isinstance(manifest, dict) or not isinstance(manifest.get("files", {}), dict):
                logger.warning("portfolios: malformed local manifest %s", manifest_path)
                continue
            entry = {key: manifest[key] for key in INDEX_KEYS if key in manifest}
            entry["portfolio_id"] = pid_dir.name
            entry["build_id"] = build_dir.name
            entry["source"] = "local"
            entries.append(entry)
    entries.sort(key=lambda e: (e["build_id"], e["portfolio_id"]), reverse=True)
    return entries


def local_build(pid, build_id):
    root = local_dir()
    if root is None or not _valid_pid(pid) or pid == DIAGNOSTICS or not _valid_build_id(build_id):
        raise BuildNotFound(f"{pid}/{build_id}")
    base = root / pid / build_id
    manifest_path = base / contract.MANIFEST
    if not _inside(root, base) or not manifest_path.is_file():
        raise BuildNotFound(f"{pid}/{build_id}")
    try:
        manifest = _read_json(manifest_path)
    except (OSError, ValueError) as error:
        raise BuildNotFound(f"{pid}/{build_id}") from error
    if not isinstance(manifest, dict) or not isinstance(manifest.get("files", {}), dict):
        raise BuildNotFound(f"{pid}/{build_id}")
    listed = manifest["files"] if "files" in manifest else {}
    result = {"manifest": manifest, "public": {}, "review": {}}
    for folder, allowed in (("public", contract.PUBLIC_FILES), ("review", contract.REVIEW_FILES)):
        for name in listed.get(folder, []):
            if name not in allowed:
                continue
            path = base / folder / name
            if not path.is_file() or not _inside(root, path):
                continue
            try:
                result[folder][name] = _read_json(path)
            except (OSError, ValueError):
                continue
    return result


def diagnostics_index():
    root = local_dir()
    if root is None:
        return []
    runs = []
    for run_dir in _safe_dirs(root / DIAGNOSTICS, contract.BUILD_ID_RE):
        view_path = run_dir / VIEW
        if not view_path.is_file():
            continue
        try:
            view = _read_json(view_path)
        except (OSError, ValueError):
            continue
        if not isinstance(view, dict):
            continue
        runs.append({
            "run_id": run_dir.name,
            "title": view.get("title"),
            "kind": view.get("kind"),
            "created_at": view.get("created_at"),
        })
    runs.sort(key=lambda r: r["run_id"], reverse=True)
    return runs


def diagnostics_view(run_id):
    root = local_dir()
    if root is None or not _valid_build_id(run_id):
        raise BuildNotFound(str(run_id))
    path = root / DIAGNOSTICS / run_id / VIEW
    if not _inside(root, path) or not path.is_file():
        raise BuildNotFound(run_id)
    try:
        return _read_json(path)
    except (OSError, ValueError) as error:
        raise BuildNotFound(run_id) from error
