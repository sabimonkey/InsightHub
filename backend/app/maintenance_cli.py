import argparse
import os
import platform
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import text

from app.core.config import PROJECT_ROOT, get_settings
from app.db.session import get_sessionmaker
from app.services.maintenance.audit import audit_data, audit_storage
from app.services.maintenance.backup import BackupError, create_backup, restore_backup
from app.services.maintenance.portable import export_library
from app.version import APP_VERSION


def _session():
    return get_sessionmaker()()


def _backup(args: argparse.Namespace) -> int:
    destination = Path(args.dest) if args.dest else PROJECT_ROOT / "data" / "backup" / datetime.now(timezone.utc).strftime("backup_%Y%m%dT%H%M%SZ")
    session = _session()
    try:
        path = create_backup(destination, session)
    except BackupError as exc:
        print(exc.code)
        return 1
    finally:
        session.close()
    print(path)
    return 0


def _restore(args: argparse.Namespace) -> int:
    if not args.confirm:
        print("RESTORE_CONFIRMATION_REQUIRED")
        return 1
    session = _session()
    try:
        if not args.skip_safety_backup:
            safety = PROJECT_ROOT / "data" / "backup" / datetime.now(timezone.utc).strftime("pre_restore_%Y%m%dT%H%M%SZ")
            create_backup(safety, session)
            print(f"safety_backup={safety}")
        result = restore_backup(Path(args.path), confirm=True)
    except BackupError as exc:
        print(exc.code)
        return 1
    finally:
        session.close()
    print(result["restored"])
    return 0


def _audit_storage() -> int:
    session = _session()
    try:
        report = audit_storage(session)
    finally:
        session.close()
    print(report["status"])
    print(report["counts"])
    for item in report["missing"]:
        print(f"missing asset={item['asset_id']} source={item['source_id']}")
    for item in report["corrupt"]:
        print(f"corrupt asset={item['asset_id']} source={item['source_id']}")
    for item in report["orphan"]:
        print(f"orphan {item}")
    return 0 if report["status"] == "PASS" else 1


def _audit_data() -> int:
    session = _session()
    try:
        report = audit_data(session)
    finally:
        session.close()
    print(report["status"])
    print(report["counts"])
    return 0 if report["status"] == "PASS" else 1


def _portable(args: argparse.Namespace) -> int:
    destination = Path(args.dest)
    session = _session()
    try:
        export_library(session, destination, include_raw_files=args.include_raw_files)
    finally:
        session.close()
    print(destination)
    return 0


def _env_report() -> int:
    settings = get_settings()
    print(f"os={platform.platform()}")
    print(f"python={platform.python_version()}")
    print(f"app_version={APP_VERSION}")
    npm_command = ["npm.cmd", "--version"] if os.name == "nt" else ["npm", "--version"]
    for name, command in (("node", ["node", "--version"]), ("npm", npm_command), ("docker", ["docker", "--version"]), ("git", ["git", "rev-parse", "--short", "HEAD"])):
        try:
            result = subprocess.run(command, cwd=PROJECT_ROOT, capture_output=True, text=True, check=False)
            print(f"{name}={result.stdout.strip() or result.stderr.strip()}")
        except OSError:
            print(f"{name}=missing")
    print("postgres_container=insighthub-postgres")
    session = _session()
    try:
        revision = session.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none()
    except Exception:
        revision = None
    finally:
        session.close()
    print(f"alembic={revision}")
    print(f"llm_configured={'yes' if settings.llm_default_provider or settings.llm_enable_fake else 'no'}")
    print(f"embedding_configured={'yes' if settings.embedding_enable_fake or settings.local_embedding_model else 'no'}")
    return 0


def _secret_scan() -> int:
    import re

    token = re.compile(r"(?:sk-|AKIA)[A-Za-z0-9]{24,}")
    tracked = subprocess.run(
        ["git", "ls-files"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    flagged = []
    stdout = tracked.stdout or ""
    for relative in stdout.splitlines():
        name = Path(relative).name
        if name == ".env" or (name.startswith(".env.") and "example" not in name):
            flagged.append(relative)
            continue
        path = PROJECT_ROOT / relative
        if not path.is_file() or path.stat().st_size > 1_000_000:
            continue
        try:
            text_value = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if token.search(text_value):
            flagged.append(relative)
    if flagged:
        print("SECRET_SCAN_FAIL")
        for item in flagged:
            print(item)
        return 1
    print("SECRET_SCAN_PASS")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    backup = sub.add_parser("backup")
    backup.add_argument("--dest")
    restore = sub.add_parser("restore")
    restore.add_argument("--path", required=True)
    restore.add_argument("--confirm", action="store_true")
    restore.add_argument("--skip-safety-backup", action="store_true")
    sub.add_parser("audit-storage")
    sub.add_parser("audit-data")
    portable = sub.add_parser("portable")
    portable.add_argument("--dest", required=True)
    portable.add_argument("--include-raw-files", action="store_true")
    sub.add_parser("env-report")
    sub.add_parser("secret-scan")
    args = parser.parse_args(argv)
    commands = {
        "backup": _backup,
        "restore": _restore,
        "audit-storage": lambda _args: _audit_storage(),
        "audit-data": lambda _args: _audit_data(),
        "portable": _portable,
        "env-report": lambda _args: _env_report(),
        "secret-scan": lambda _args: _secret_scan(),
    }
    return commands[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
