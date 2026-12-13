"""Unified end-to-end deterministic pipeline entry point with optional Gemini semantic reasoning."""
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
    parser = argparse.ArgumentParser(
        description="Run full Campaign Ledger pipeline, optional Gemini semantic analysis, audit, CSV generation, and evaluation."
    )
    parser.add_argument("--dataset", type=Path, default=Path("dataset"), help="dataset directory")
    parser.add_argument("--artifacts", type=Path, default=Path("internal-artifacts"), help="internal artifacts directory")
    parser.add_argument("--output", type=Path, default=Path("output.csv"), help="output CSV path")
    parser.add_argument("--evaluation", type=Path, default=Path("evaluation"), help="evaluation output directory")
    parser.add_argument("--enable-gemini", action="store_true", help="Enable bounded Gemini semantic reasoning")
    parser.add_argument(
        "--gemini-max-cases",
        type=int,
        default=None,
        help="Maximum unique case IDs to send to Gemini (retains all eligible categories per selected case)",
    )
    parser.add_argument("--gemini-cache", type=Path, default=None, help="SQLite cache path for Gemini responses")
    args = parser.parse_args()

    code_root = Path(__file__).resolve().parent
    env = dict(os.environ)
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(code_root) if not existing_pp else f"{code_root}{os.pathsep}{existing_pp}"

    stages: list[tuple[Path, list[str]]] = [
        (code_root / "creative_main.py", ["--dataset", str(args.dataset), "--out", str(args.artifacts)]),
        (code_root / "safety_review_main.py", ["--dataset", str(args.dataset), "--out", str(args.artifacts)]),
        (code_root / "blocker_analysis_main.py", ["--dataset", str(args.dataset), "--out", str(args.artifacts)]),
    ]
    if args.enable_gemini:
        gem_args = ["--dataset", str(args.dataset), "--artifacts", str(args.artifacts)]
        if args.gemini_max_cases is not None:
            gem_args.extend(["--max-cases", str(args.gemini_max_cases)])
        if args.gemini_cache is not None:
            gem_args.extend(["--cache", str(args.gemini_cache)])
        stages.append((code_root / "semantic_main.py", gem_args))
    stages.extend(
        [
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
    )

    for script, stage_args in stages:
        rc = _run_stage(script, stage_args, env)
        if rc != 0:
            print(f"Pipeline stage failed ({script.name}) with exit code {rc}", file=sys.stderr)
            return rc
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
