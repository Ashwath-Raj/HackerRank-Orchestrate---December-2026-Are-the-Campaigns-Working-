"""CLI runner for optional Gemini semantic reasoning stage."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

CODE_ROOT = Path(__file__).resolve().parent
if str(CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(CODE_ROOT))

from campaign_ledger.gemini_client import (
    GeminiClient,
    GeminiConfigurationError,
    resolve_gemini_config,
)
from campaign_ledger.ingestion import load_dataset
from campaign_ledger.semantic_analysis import run_semantic_analysis


def main() -> int:
    parser = argparse.ArgumentParser(description="Run bounded Gemini semantic analysis on extracted artifacts.")
    parser.add_argument("--dataset", type=Path, default=Path("dataset"))
    parser.add_argument("--artifacts", type=Path, default=Path("internal-artifacts"))
    parser.add_argument("--cache", type=Path, default=None, help="SQLite cache path (default: <artifacts>/gemini_cache.sqlite)")
    parser.add_argument(
        "--max-cases",
        type=int,
        default=None,
        help="Maximum unique case IDs to send to Gemini (retains all eligible categories per selected case)",
    )
    parser.add_argument("--no-cache", action="store_true", help="Bypass cached Gemini responses")
    args = parser.parse_args()

    try:
        api_key, model = resolve_gemini_config(Path(".env"))
    except GeminiConfigurationError as exc:
        print(f"GEMINI_CONFIG_ERROR: {exc}", file=sys.stderr)
        return 2

    data = load_dataset(args.dataset)
    cache_path = args.cache or (args.artifacts / "gemini_cache.sqlite")
    client = GeminiClient(api_key=api_key, model=model, cache_path=cache_path)
    proposals, rejections, tracker = run_semantic_analysis(
        data=data,
        artifacts_dir=args.artifacts,
        client=client,
        max_cases=args.max_cases,
        use_cache=not args.no_cache,
    )

    args.artifacts.mkdir(parents=True, exist_ok=True)
    with (args.artifacts / "semantic_proposals.jsonl").open("w", encoding="utf-8") as f:
        for p in proposals:
            f.write(json.dumps(p.to_dict(), ensure_ascii=False, sort_keys=True) + "\n")
    with (args.artifacts / "semantic_rejections.jsonl").open("w", encoding="utf-8") as f:
        for r in rejections:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
    (args.artifacts / "gemini_usage.json").write_text(
        json.dumps(tracker.to_dict(), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(
        f"gemini_model={model} proposals={len(proposals)} rejections={len(rejections)} "
        f"requests={tracker.successful_requests} cache_hits={tracker.cache_hits} "
        f"failed={tracker.failed_requests} total_tokens={tracker.total_tokens}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
