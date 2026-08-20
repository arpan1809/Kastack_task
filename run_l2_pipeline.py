#!/usr/bin/env python3
"""Run the L2 extension pipeline (L1 + L2 messages)."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.l2.pipeline import run_l2_pipeline


def main() -> None:
    parser = argparse.ArgumentParser(description="Run L2 pipeline extending L1 outputs.")
    parser.add_argument("--l1", type=Path, default=Path("L1_Candidate_Dataset/messages.csv"))
    parser.add_argument("--l2", type=Path, default=Path("L2_Candidate_Dataset/l2_messages.csv"))
    parser.add_argument("--demo-messages", type=Path, default=Path("L2_Candidate_Dataset/l2_demo_messages.csv"))
    parser.add_argument("--demo-queries", type=Path, default=Path("L2_Candidate_Dataset/l2_demo_queries.csv"))
    parser.add_argument("--output", type=Path, default=Path("output"))
    args = parser.parse_args()

    if not args.l1.exists():
        raise SystemExit(f"L1 dataset not found: {args.l1}")
    if not args.l2.exists():
        raise SystemExit(f"L2 dataset not found: {args.l2}")

    result = run_l2_pipeline(
        args.l1,
        args.l2,
        args.output,
        demo_messages_path=args.demo_messages if args.demo_messages.exists() else None,
        demo_queries_path=args.demo_queries if args.demo_queries.exists() else None,
    )
    print("L2 pipeline complete.")
    for key, value in result["summary"].items():
        print(f"  {key}: {value}")
    print("\nL2 outputs:")
    for name, path in result["paths"].items():
        print(f"  {name}: {path}")
    print(f"\nBenchmark speedup: {result['benchmark']['comparison']['response_time_speedup_x']}x")


if __name__ == "__main__":
    main()
