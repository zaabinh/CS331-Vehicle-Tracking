"""Unified entry point for UA-DETRAC data inspection and preparation.

The older standalone scripts remain supported. This command groups the data
workflow behind one small CLI so local and Colab runs use the same interface.
"""

import argparse
import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def build_parser() -> argparse.ArgumentParser:
    """Build the data-only command line interface."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("inspect", "prepare"))
    parser.add_argument("--raw", type=Path, default=ROOT / "data/raw")
    parser.add_argument("--configs", type=Path, default=ROOT / "configs/data")
    parser.add_argument(
        "--report", type=Path, help="Inventory JSON for the inspect command"
    )
    parser.add_argument(
        "--output", type=Path, default=ROOT / "data/processed/dataset_v1.1"
    )
    parser.add_argument("--splits", type=Path, default=ROOT / "splits")
    parser.add_argument("--version", default="1.1")
    parser.add_argument(
        "--smoke", action="store_true", help="Prepare one sequence per split"
    )
    parser.add_argument(
        "--labels-only",
        action="store_true",
        help="Rebuild labels and metadata while keeping exported images",
    )
    return parser


def main(argv=None) -> int:
    """Run one data workflow command."""
    args = build_parser().parse_args(argv)

    if args.command == "inspect":
        if args.report is None:
            raise ValueError("inspect requires --report")
        from src.data.parse_detrac import inspect_raw
        from src.data.utils import read_yaml, write_json

        raw = args.raw.resolve()
        report = args.report.resolve()
        if report == raw or raw in report.parents:
            raise ValueError("Inventory report must be outside immutable raw")
        official = read_yaml(args.configs / "official_sequences.yaml")
        inventory, _, _ = inspect_raw(
            raw, official["train"] + official["test"]
        )
        write_json(report, inventory)
        print(json.dumps(inventory, indent=2))
        return 0

    from scripts.data.prepare_dataset import prepare

    prepare(
        args.raw,
        args.output,
        args.splits,
        args.configs,
        args.smoke,
        args.version,
        args.labels_only,
    )
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[DATA] %(message)s")
    try:
        raise SystemExit(main())
    except (ValueError, FileNotFoundError, FileExistsError) as exc:
        logging.error("%s", exc)
        raise SystemExit(2)
