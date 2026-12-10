#!/usr/bin/env python3
"""Scan Git-tracked and staged files for local paths and credential-like strings.

Never prints secret values. Binary screenshots are listed for human review.
Tracked files under data/ are included and never skipped.
"""

from __future__ import annotations

import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".bmp", ".tif", ".tiff"}
SKIP_UNTRACKED_DIRS = {".git", "node_modules", "dist", "__pycache__", ".venv"}
TEXTISH_SUFFIXES = {
    ".py", ".ps1", ".sh", ".bat", ".cmd", ".md", ".txt", ".toml", ".ini", ".cfg",
    ".yml", ".yaml", ".json", ".html", ".htm", ".svg", ".css", ".js", ".jsx",
    ".ts", ".tsx", ".xml", ".csv", ".env", ".example", ".lock", ".sql",
}

DRIVE_RE = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z]:[\\/](?!\\S)")
DRIVE_PATH_RE = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z]:(?:\\|/)+[^\s\"'`]+")
UNC_RE = re.compile(r"(?:^|[\s\"'`=(,])\\\\[A-Za-z0-9._$-]+\\[^\s\"'`]+")
UNIX_HOME_RE = re.compile(r"(?:^|[\s\"'`=(])/(?:home|Users)/[A-Za-z0-9._-]+(?:/|$)")
KEY_RE = re.compile(
    r"(?i)(sk-(?:proj-|live-|svcacct-|ant-)[A-Za-z0-9_\-]{8,}|sk-[A-Za-z0-9]{20,}|"
    r"ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
    r"AKIA[0-9A-Z]{16}|-----BEGIN (?:RSA |OPENSSH )?PRIVATE KEY-----|"
    r"postgresql(?:\+psycopg)?://[^/\s:]+:(?!PASSWORD|SET_THE|pytest-only|secret@|x@)[^@\s]{12,}@)"
)
ALLOWED_SK = {"sk-test-fixture-not-a-live-key"}


def fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", errors="ignore")).hexdigest()[:12]


def _git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout


def collect_paths() -> tuple[list[Path], list[Path]]:
    tracked = [Path(line) for line in _git("ls-files").splitlines() if line.strip()]
    staged_names = [
        line
        for line in _git("diff", "--cached", "--name-only", "--diff-filter=ACMR").splitlines()
        if line.strip()
    ]
    staged: list[Path] = []
    for name in staged_names:
        path = Path(name)
        if path not in tracked:
            staged.append(path)
        elif path not in tracked:
            pass
    # Include every staged path even if also tracked (scan working index copy via file).
    extra_staged = [Path(name) for name in staged_names]
    return tracked, extra_staged


def should_scan_text(path: Path) -> bool:
    if path.suffix.lower() in IMAGE_SUFFIXES:
        return False
    if path.suffix.lower() in TEXTISH_SUFFIXES:
        return True
    if path.name.startswith(".env"):
        return True
    return path.suffix.lower() in {".mdc", ".svg", ""} or True


def scan_text(rel: Path, text: str, secrets: list[str], paths: list[str]) -> None:
    for i, line in enumerate(text.splitlines(), 1):
        if DRIVE_PATH_RE.search(line) or UNC_RE.search(line) or UNIX_HOME_RE.search(line):
            paths.append(f"{rel.as_posix()}:{i}")
        for match in KEY_RE.finditer(line):
            raw = match.group(0)
            if raw in ALLOWED_SK or raw.startswith("sk-test-fixture"):
                continue
            if "PASSWORD@" in raw.upper() and "SET_THE" in line:
                continue
            if "POSTGRES_PASSWORD" in line and "${" in line:
                continue
            kind = raw.split(":", 1)[0][:24]
            secrets.append(f"{rel.as_posix()}:{i} type={kind} fp={fingerprint(raw)}")


def main() -> int:
    tracked, staged = collect_paths()
    seen: set[str] = set()
    secrets: list[str] = []
    abs_paths: list[str] = []
    user_data: list[str] = []
    images: list[str] = []
    scanned = 0

    for rel in [*tracked, *staged]:
        key = rel.as_posix()
        if key in seen:
            continue
        seen.add(key)
        if any(part in SKIP_UNTRACKED_DIRS for part in rel.parts):
            # Still scan if Git tracks it (for example data/).
            if key not in {p.as_posix() for p in tracked}:
                continue
        if rel.parts and rel.parts[0] == "data":
            user_data.append(key)
        path = ROOT / rel
        if not path.is_file():
            continue
        if path.suffix.lower() in IMAGE_SUFFIXES:
            images.append(key)
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        scanned += 1
        scan_text(rel, text, secrets, abs_paths)

    print(f"scanned_text_files={scanned} tracked={len(tracked)} staged_extra={len(staged)}")
    print("== secrets ==")
    if secrets:
        print(f"FAIL count={len(secrets)}")
        for item in secrets:
            print(item)
    else:
        print("PASS (no live-looking secrets; values not printed)")

    print("== absolute_paths ==")
    if abs_paths:
        print(f"FAIL count={len(abs_paths)}")
        for item in abs_paths:
            print(item)
    else:
        print("PASS (no Windows drive, UNC, or /home|/Users paths)")

    print("== user_data ==")
    if user_data:
        print(f"FAIL tracked_data_files={len(user_data)}")
        for item in user_data:
            print(item)
    else:
        print("PASS (no Git-tracked files under data/)")

    print("== tracked_images_manual_review ==")
    print(f"NEED_HUMAN_REVIEW count={len(images)}")
    for item in images:
        print(f"IMAGE {item}")

    failed = bool(secrets or abs_paths or user_data)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
