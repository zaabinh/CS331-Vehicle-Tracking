"""Reproduce the fixed E10 before/after comparison without tuning on test."""

import argparse
import json
import os
import sys
from pathlib import Path

for variable in ["OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"]:
    os.environ.setdefault(variable, "1")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    """Run frozen trackers, evaluate saved predictions, or reconstruct errors."""
    import yaml
    from src.analysis.ucmc_comparison import analyze_errors, compare_runs
    from src.tracking.common import read_sequences, sha256_file, write_json
    from src.tracking.evaluation import evaluate_run
    from src.tracking.runner import run_tracking

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stage", choices=["run", "evaluate", "analyze", "all"], default="evaluate"
    )
    parser.add_argument(
        "--variant", choices=["before", "after", "both"], default="both"
    )
    parser.add_argument(
        "--dataset", type=Path, default=ROOT / "outputs/ua_detrac/dataset_v1.1"
    )
    parser.add_argument(
        "--detections",
        type=Path,
        default=ROOT / "outputs/detections_E10-yolo26l-full-masked-rfs_best_nmsTrue",
    )
    parser.add_argument(
        "--frozen",
        type=Path,
        default=ROOT / "configs/frozen/ucmc",
    )
    parser.add_argument(
        "--before", type=Path, default=ROOT / "outputs/tracking/test_E10_upstream_v1"
    )
    parser.add_argument(
        "--after",
        type=Path,
        default=ROOT / "outputs/tracking/test_E10_singleclass_v2/run",
    )
    parser.add_argument(
        "--output", type=Path, default=ROOT / "outputs/tracking/final_E10_comparison"
    )
    args = parser.parse_args()
    runs = {"Before": args.before, "After": args.after}
    selected = list(runs) if args.variant == "both" else [args.variant.title()]
    sequences = sorted(
        s for s, info in read_sequences(args.dataset).items() if info["split"] == "test"
    )
    assert len(sequences) == 40, "Expected the fixed 40-sequence test split"
    if args.stage in ("run", "all"):
        selection = json.loads((args.frozen / "selection.json").read_text())
        assert selection["fix_coasting"] is True
        assert (
            sha256_file(args.frozen / "registry_reviewed_h100_4f0dde18.json")
            == selection["calibration_sha256"]
        )
        assert (
            sha256_file(args.detections / "detection_handoff_config.json")
            == selection["handoff_sha256"]
        )
        before_config = yaml.safe_load(
            (ROOT / "configs/tracking/upstream_test.yaml").read_text(
                encoding="utf-8-sig"
            )
        )
        write_json(
            args.output / "reproduction_selection.json",
            dict(
                before=before_config,
                after=selection["config"],
                frozen_selection_sha256=sha256_file(args.frozen / "selection.json"),
                calibration_sha256=selection["calibration_sha256"],
                test_metrics_used_for_selection=False,
            ),
        )
        for name in selected:
            run_tracking(
                args.dataset,
                args.detections,
                args.frozen / "registry_reviewed_h100_4f0dde18.json",
                runs[name],
                before_config if name == "Before" else selection["config"],
                method="homography",
                sequences=sequences,
                resume=True,
                fix_coasting=name == "After",
            )
    if args.stage in ("evaluate", "all"):
        for name in selected:
            score = evaluate_run(
                args.dataset,
                runs[name],
                sequences=sequences,
                class_mode="class_agnostic",
            )
            print(
                name, {k: score[k] for k in ["HOTA", "IDF1", "MOTA", "IDS"]}, flush=True
            )
    if args.variant == "both" and args.stage != "run":
        compare_runs(args.dataset, runs, args.output)
        if args.stage in ("analyze", "all"):
            analyze_errors(
                args.dataset, args.detections, runs, args.output / "case_analysis"
            )


if __name__ == "__main__":
    main()
