"""Unified end-to-end deterministic pipeline entry point for CAMPAIGN LEDGER."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path


def _run_stage(script: Path, args: list[str], env: dict[str, str]) -> int:
    proc = subprocess.run([sys.executable, str(script), *args], env=env, check=False)
    return proc.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description="Run full Campaign Ledger pipeline, audit, CSV generation, and evaluation.")
    parser.add_argument("--dataset", type=Path, default=Path("dataset"), help="dataset directory")
    parser.add_argument("--artifacts", type=Path, default=Path("internal-artifacts"), help="internal artifacts directory")
    parser.add_argument("--output", type=Path, default=Path("output.csv"), help="output CSV path")
    parser.add_argument("--evaluation", type=Path, default=Path("evaluation"), help="evaluation output directory")
    args = parser.parse_args()

    code_root = Path(__file__).resolve().parent
    env = dict(os.environ)
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(code_root) if not existing_pp else f"{code_root}{os.pathsep}{existing_pp}"

    stages: list[tuple[Path, list[str]]] = [
        (code_root / "creative_main.py", ["--dataset", str(args.dataset), "--out", str(args.artifacts)]),
        (code_root / "safety_review_main.py", ["--dataset", str(args.dataset), "--out", str(args.artifacts)]),
        (code_root / "blocker_analysis_main.py", ["--dataset", str(args.dataset), "--out", str(args.artifacts)]),
        (
            code_root / "submission_main.py",
            [
                "--dataset",
                str(args.dataset),
                "--artifacts",
                str(args.artifacts),
                "--output",
                str(args.output),
                "--evaluation",
                str(args.evaluation),
            ],
        ),
        (
            code_root / "evaluation" / "main.py",
            [
                "--dataset",
                str(args.dataset),
                "--artifacts",
                str(args.artifacts),
                "--csv",
                str(args.output),
                "--evaluation",
                str(args.evaluation),
            ],
        ),
    ]

    for script, stage_args in stages:
        rc = _run_stage(script, stage_args, env)
        if rc != 0:
            print(f"Pipeline stage failed ({script.name}) with exit code {rc}", file=sys.stderr)
            return rc
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
