"""M-PIPELINE-R1 Phase B benchmark CLI."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from app.core.config import PROJECT_ROOT
from app.services.benchmark.pipeline_r1.runner import (
    artifact_root,
    build_gate_b_report,
    manifest_path,
    pilot_gate_ok,
    prepare_manifest,
    run_batch,
)
from app.core.config import get_settings
from app.db.session import get_sessionmaker


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["estimate", "prepare", "run-pilot", "run-remainder", "report"])
    args = parser.parse_args()
    if args.action == "estimate" or args.action == "prepare":
        session = get_sessionmaker()()
        try:
            manifest = prepare_manifest(session, get_settings())
            print(json.dumps({"budget_estimate": manifest["budget_estimate"], "sample_count": len(manifest["samples"])}, ensure_ascii=False, indent=2))
        finally:
            session.close()
        return
    if args.action == "run-pilot":
        manifest = run_batch("pilot")
        ok = pilot_gate_ok(manifest)
        print(json.dumps({"pilot_gate_ok": ok, "spent_cny": manifest.get("spent_cny"), "runs": len(manifest.get("runs") or [])}, ensure_ascii=False, indent=2))
        if not ok:
            sys.exit(2)
        return
    if args.action == "run-remainder":
        manifest_path_obj = manifest_path()
        if not manifest_path_obj.exists():
            print("manifest missing; run prepare first", file=sys.stderr)
            sys.exit(1)
        manifest = json.loads(manifest_path_obj.read_text(encoding="utf-8"))
        if not pilot_gate_ok(manifest):
            print("pilot gate not passed; refusing remainder batch", file=sys.stderr)
            sys.exit(2)
        manifest = run_batch("remainder")
        print(json.dumps({"spent_cny": manifest.get("spent_cny"), "runs": len(manifest.get("runs") or [])}, ensure_ascii=False, indent=2))
        return
    if args.action == "report":
        path = manifest_path()
        if not path.exists():
            print("no manifest", file=sys.stderr)
            sys.exit(1)
        manifest = json.loads(path.read_text(encoding="utf-8"))
        report = build_gate_b_report(manifest)
        out = artifact_root() / "gate_b_report.json"
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
