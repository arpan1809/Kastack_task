#!/usr/bin/env python3
"""CLI entry point for processing the message dataset locally."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.pipeline import run_pipeline


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the message intelligence pipeline.")
    parser.add_argument(
        "--messages",
        type=Path,
        default=Path("L1_Candidate_Dataset/messages.csv"),
        help="Path to messages.csv",
    )
    parser.add_argument(
        "--mandatory-ids",
        type=Path,
        default=Path("L1_Candidate_Dataset/mandatory_demo_ids.csv"),
        help="Path to mandatory_demo_ids.csv",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("output"),
        help="Directory for generated JSON files",
    )
    args = parser.parse_args()

    if not args.messages.exists():
        raise SystemExit(
            f"Dataset not found at {args.messages}. "
            "Place messages.csv in L1_Candidate_Dataset/ (this folder is gitignored)."
        )

    result = run_pipeline(args.messages, args.output, args.mandatory_ids)
    print("Pipeline complete.")
    print(f"  Messages processed: {result['summary']['total_messages']}")
    print(f"  Classifications:    {result['paths']['classifications']}")
    print(f"  Tasks/events:       {result['paths']['tasks_events']}")
    print(f"  Sensitive findings: {result['paths']['sensitive_detections']}")
    if "mandatory_demo" in result["paths"]:
        print(f"  Mandatory demo set: {result['paths']['mandatory_demo']}")
    print("\nCategory distribution:")
    for category, count in sorted(result["summary"]["classification_counts"].items()):
        print(f"  {category}: {count}")


if __name__ == "__main__":
    main()
