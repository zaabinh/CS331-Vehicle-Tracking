"""Freeze the val-selected tracker, run test once, and report saved-metric subsets."""

import argparse
import json
import logging
import os
import sys
from pathlib import Path

for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import pandas as pd
import numpy as np
import yaml

from src.tracking.common import read_sequences, sha256_file, write_json
from src.tracking.evaluation import (
    _metrics,
    _summary,
    evaluate_run,
    evaluation_fingerprint,
)
from src.tracking.runner import run_tracking
from src.tracking.subsets import difficulty_lists
from src.tracking.tuning import _code

METRICS = ["HOTA", "IDF1", "MOTA", "AssA", "DetA", "FP", "FN", "IDS", "Frag"]


def aggregate_saved(directory, sequences):
    """Combine saved single-vehicle metric internals for a test subset."""
    directory = Path(directory)

    def restore(value):
        if isinstance(value, list):
            return np.asarray(value)
        if isinstance(value, dict):
            return {key: restore(item) for key, item in value.items()}
        return value

    results = restore(json.loads((directory / "metrics.json").read_text()))
    combined = {
        key: metric.combine_sequences(
            {s: results[s]["vehicle"][key] for s in sequences}
        )
        for key, metric in _metrics(ROOT / "UCMC/UCMCTrack").items()
    }
    table = (
        pd.read_csv(directory / "per_sequence.csv").set_index("sequence").loc[sequences]
    )
    return dict(
        **_summary(combined),
        sequences=sequences,
        frames=int(table.num_frames.sum()),
        evaluated_frames=int(table.evaluated_frames.sum()),
        evaluated_gt_count=int(table.evaluated_gt_count.sum()),
        sequence_mean=table[["HOTA", "IDF1", "MOTA", "AssA", "DetA"]].mean().to_dict(),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dataset", type=Path, default=ROOT / "outputs/ua_detrac/dataset_v1.1"
    )
    parser.add_argument(
        "--detections",
        type=Path,
        default=ROOT / "outputs/detections_E10-yolo26l-full-masked-rfs_best_nmsTrue",
    )
    parser.add_argument(
        "--selection",
        type=Path,
        default=ROOT
        / "outputs/tracking/val_E10_singleclass_v2/frozen_for_test/selection.json",
    )
    parser.add_argument(
        "--calibration",
        type=Path,
        default=ROOT
        / "outputs/tracking/val_E10_singleclass_v2/frozen_for_test/calibration.json",
    )
    parser.add_argument("--toolkit", type=Path, default=ROOT / "data/raw/Toolkit")
    parser.add_argument("--upload-receipt", type=Path, required=True)
    parser.add_argument(
        "--output", type=Path, default=ROOT / "outputs/tracking/test_E10_singleclass_v2"
    )
    args = parser.parse_args()
    metadata = read_sequences(args.dataset)
    sequences = sorted(s for s, info in metadata.items() if info["split"] == "test")
    if len(sequences) != 40:
        raise ValueError("Require the fixed 40-sequence test split")
    selected = json.loads(args.selection.read_text())
    confirmation = json.loads((args.selection.parent / "confirmation.json").read_text())
    experiment = json.loads(
        (args.selection.parent.parent / "experiment.json").read_text()
    )
    receipt = json.loads(args.upload_receipt.read_text())
    config = yaml.safe_load(
        (args.selection.parent / "ucmc_frozen_for_test.yaml").read_text()
    )
    if (
        confirmation["status"] != "complete"
        or confirmation["selection_changed"]
        or selected != confirmation["context"]["selection"]
        or config != selected["config"]
        or selected["evaluation_class_mode"] != "class_agnostic"
        or experiment["fingerprint"] != selected["experiment_fingerprint"]
        or experiment["context"]["tracking_code"] != _code(ROOT / "UCMC/UCMCTrack")
        or selected["calibration_sha256"] != sha256_file(args.calibration)
        or selected["handoff_sha256"]
        != sha256_file(args.detections / "detection_handoff_config.json")
    ):
        raise ValueError("Frozen validation changed or confirmation incomplete")
    if (
        not receipt.get("validation_uploaded")
        or not receipt.get("verified_remote_md5")
        or receipt["frozen_selection_sha256"] != sha256_file(args.selection)
        or receipt["archive_sha256"] != sha256_file(receipt["archive_path"])
    ):
        raise ValueError("Upload and verify frozen validation before test")
    expected = evaluation_fingerprint(
        args.dataset, selected=sequences, class_mode="class_agnostic"
    )
    groups, audits = {}, {}
    for system, folder in [
        ("tracking", "DETRAC-Test-Tra"),
        ("detection", "DETRAC-Test-Det"),
    ]:
        groups[system], audits[system] = difficulty_lists(
            args.toolkit / folder / "evaluation/seqs", sequences
        )
    lock = dict(
        selected_on="val_only",
        selected_config_id=selected["config_id"],
        config=selected["config"],
        fix_coasting=selected["fix_coasting"],
        selection_sha256=sha256_file(args.selection),
        upload_receipt_sha256=sha256_file(args.upload_receipt),
        calibration_sha256=sha256_file(args.calibration),
        evaluation_fingerprint=expected,
        sequences=sequences,
        difficulty=groups,
        difficulty_sources=audits,
        test_metrics_used_for_selection=False,
        calibration_review="Reviewed calibration required for all test sequences",
    )
    args.output.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(args.output / "run.log", encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.getLogger().addHandler(handler)
    path = args.output / "selection_lock.json"
    if path.exists() and json.loads(path.read_text()) != lock:
        raise ValueError(
            "Locked test selection/input changed; do not retune this test run"
        )
    write_json(path, lock)
    run = args.output / "run"
    manifest = run_tracking(
        args.dataset,
        args.detections,
        args.calibration,
        run,
        config=selected["config"],
        sequences=sequences,
        resume=True,
        fix_coasting=selected["fix_coasting"],
        method=selected["method"],
    )
    path = run / "evaluation/summary.json"
    result = json.loads(path.read_text()) if path.exists() else None
    checksums = {s: sha256_file(run / "tracks" / f"{s}.csv") for s in sequences}
    if (
        not result
        or result.get("evaluation_fingerprint") != expected
        or result.get("prediction_checksums") != checksums
    ):
        result = evaluate_run(
            args.dataset, run, sequences=sequences, class_mode="class_agnostic"
        )
    recombined = aggregate_saved(run / "evaluation", sequences)
    for key in METRICS:
        if abs(recombined[key] - result[key]) > 1e-9:
            raise AssertionError(f"Saved metric aggregation differs: {key}")
    rows = []
    for system, membership in groups.items():
        for level, names in membership.items():
            if not names:
                continue
            subset = aggregate_saved(run / "evaluation", names)
            write_json(args.output / "difficulty" / system / f"{level}.json", subset)
            rows.append(
                dict(
                    system=system,
                    difficulty=level,
                    **{key: subset[key] for key in METRICS},
                    sequences=len(names),
                    frames=subset["frames"],
                    evaluated_frames=subset["evaluated_frames"],
                    gt_observations=subset["evaluated_gt_count"],
                )
            )
    pd.DataFrame(rows).to_csv(args.output / "difficulty_summary.csv", index=False)
    write_json(
        args.output / "completion.json",
        dict(
            status="complete",
            sequences=40,
            detector_rerun=False,
            selection_locked_before_test=True,
            saved_aggregation_matches=True,
            calibration_reviewed=manifest["provenance"]["calibration_reviewed"],
            evaluation_class_mode="class_agnostic",
            sequence_mean=result["sequence_mean"],
            **{key: result[key] for key in METRICS},
        ),
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[TEST] %(message)s")
    main()
