"""Inspect homography stability on detections without reading ground truth."""

import argparse
import hashlib
import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import pandas as pd
import yaml

from src.tracking.calibration import resolve_calibration
from src.tracking.common import (
    CLASS_NAMES,
    read_sequences,
    sha256_file,
    write_json,
)
from src.tracking.detections import normalize_detections
from src.tracking.geometry import inspect_geometry


def main():
    """Freeze the supplied registry; report warnings without approving cameras."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dataset", type=Path, default=ROOT / "outputs/ua_detrac/dataset_v1.1"
    )
    parser.add_argument(
        "--detections",
        type=Path,
        default=ROOT / "outputs/detections_full_yolo26l_E17",
    )
    parser.add_argument("--calibration", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--config",
        type=Path,
        default=ROOT / "configs/tracking/best_reviewed_h100.yaml",
    )
    parser.add_argument(
        "--split", choices=["train", "val", "test", "all"], default="val"
    )
    parser.add_argument("--sequences", nargs="+")
    parser.add_argument("--trials", type=int, default=32)
    parser.add_argument("--jitter-px", type=float, default=1.5)
    parser.add_argument("--margin-px", type=float, default=30)
    parser.add_argument("--sigma-limit-m", type=float, default=10)
    args = parser.parse_args()
    if args.trials < 0 or args.jitter_px < 0:
        parser.error("trials and jitter must be nonnegative")
    metadata = read_sequences(args.dataset)
    names = args.sequences or sorted(
        s
        for s, row in metadata.items()
        if args.split == "all" or row["split"] == args.split
    )
    if (
        not names
        or len(set(names)) != len(names)
        or set(names) - set(metadata)
    ):
        parser.error("Invalid sequence selection")
    output = args.output.resolve()
    for protected in (args.dataset, args.detections, args.calibration.parent):
        protected = protected.resolve()
        if output == protected or protected in output.parents:
            parser.error(
                "Inspection output must be outside dataset, detections and camera inputs"
            )
    if output.exists() and any(output.iterdir()):
        parser.error("Use a new inspection output directory")
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    handoff = args.detections / "detection_handoff_config.json"
    export = json.loads(handoff.read_text(encoding="utf-8"))
    if export["class_mapping"] != {str(k): v for k, v in CLASS_NAMES.items()}:
        parser.error("Detector class mapping mismatch")
    if config["conf"] < export["conf_threshold"]:
        parser.error("Confidence below detector export floor")
    source = args.calibration.read_bytes()
    source_hash = hashlib.sha256(source).hexdigest()
    output.mkdir(parents=True, exist_ok=True)
    snapshot = output / "registry_snapshot.json"
    snapshot.write_bytes(source)
    sources = {
        str(handoff.resolve()): sha256_file(handoff),
        str(args.config.resolve()): sha256_file(args.config),
        str((args.dataset / "metadata/sequences.csv").resolve()): sha256_file(
            args.dataset / "metadata/sequences.csv"
        ),
    }
    summaries = []
    for index, sequence in enumerate(names, 1):
        info = metadata[sequence]
        logging.info("Geometry %s (%d/%d)", sequence, index, len(names))
        try:
            camera = resolve_calibration(
                snapshot, sequence, "homography", require_reviewed=False
            )
            if camera["image_size"] != [info["width"], info["height"]]:
                raise ValueError("Camera resolution differs from dataset")
            path = args.detections / f"{sequence}.csv"
            sources[str(path.resolve())] = sha256_file(path)
            rows = normalize_detections(
                path, sequence, int(info["num_frames"])
            )
            rows = rows[rows[:, 6] >= config["conf"]]
            summary, details = inspect_geometry(
                camera,
                rows,
                config.get("boundary_sigma", 0),
                args.margin_px,
                args.sigma_limit_m,
                args.trials,
                args.jitter_px,
            )
            risky = (
                details.opposite_side
                | details.near_horizon
                | (details.sigma_max_m > args.sigma_limit_m)
                | details.mapping_error.ne("")
            )
            details[risky].to_csv(
                output / f"{sequence}_risky_detections.csv", index=False
            )
            summary.update(
                sequence=sequence,
                split=info["split"],
                review_status=camera["status"],
                status="inspected",
            )
        except (ValueError, KeyError, FileNotFoundError) as exc:
            summary = dict(
                sequence=sequence,
                status="error",
                error=str(exc),
                warnings=["inspection_error"],
            )
        summaries.append(summary)
    changed = [p for p, digest in sources.items() if sha256_file(p) != digest]
    result = dict(
        status="complete" if not changed else "source_changed",
        sources=sources,
        changed_inputs=changed,
        calibration_sha256=source_hash,
        live_registry_changed_during_inspection=sha256_file(args.calibration)
        != source_hash,
        uses_ground_truth=False,
        modifies_calibration=False,
        thresholds_are_advisory=True,
        confidence=config["conf"],
        boundary_sigma=config.get("boundary_sigma", 0),
        jitter_px=args.jitter_px,
        trials=args.trials,
        seed=42,
        margin_px=args.margin_px,
        sigma_limit_m=args.sigma_limit_m,
        code={
            str(p.relative_to(ROOT)): sha256_file(p)
            for p in [
                Path(__file__),
                ROOT / "src/tracking/geometry.py",
                ROOT / "src/tracking/detections.py",
            ]
        },
        sequences=summaries,
    )
    write_json(output / "geometry_report.json", result)
    pd.DataFrame(
        [{**r, "warnings": ";".join(r["warnings"])} for r in summaries]
    ).to_csv(output / "geometry_summary.csv", index=False)
    print(
        json.dumps(
            dict(
                output=str(output),
                inspected=len(names),
                errors=sum(r["status"] == "error" for r in summaries),
                source_changed=bool(changed),
            )
        )
    )
    return (
        0
        if not changed and all(r["status"] != "error" for r in summaries)
        else 2
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[GEOMETRY] %(message)s")
    sys.exit(main())
