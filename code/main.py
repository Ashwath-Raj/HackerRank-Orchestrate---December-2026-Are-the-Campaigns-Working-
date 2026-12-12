"""Dataset validation entry point; decision generation is added in later stages."""

from __future__ import annotations

import argparse
from pathlib import Path

from campaign_ledger.ingestion import load_dataset


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Campaign Ledger source data")
    parser.add_argument("--dataset", type=Path, default=Path("dataset"), help="dataset directory")
    args = parser.parse_args()
    dataset = load_dataset(args.dataset)
    print(f"scored_requests={len(dataset.requests)}")
    print(f"sample_requests={len(dataset.sample_requests)}")
    print(f"campaign_briefs={len(dataset.briefs)}")
    for name, rows in sorted(dataset.tables.items()):
        print(f"{name}={len(rows)}")
    print("relationships=valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
