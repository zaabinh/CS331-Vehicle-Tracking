"""Camera preparation, detection adaptation, UCMC tracking and evaluation."""

import argparse
import json
import logging
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    import yaml
    from src.tracking.common import (
        CLASS_NAMES,
        read_sequences,
        sha256_file,
        write_json,
    )

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=[
            "prepare-camera",
            "calibrate",
            "status",
            "adapt",
            "adapt-detections",
            "run",
            "track",
            "evaluate",
            "eval",
            "smoke",
            "tune",
            "confirm-val",
        ],
    )
    parser.add_argument(
        "--dataset", type=Path, default=ROOT / "outputs/ua_detrac/dataset_v1.1"
    )
    parser.add_argument(
        "--detections",
        type=Path,
        default=ROOT
        / "outputs/detections_E10-yolo26l-full-masked-rfs_best_nmsTrue",
    )
    parser.add_argument(
        "--calibration",
        type=Path,
        default=ROOT / "outputs/tracking/calibration/registry.json",
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--upstream", type=Path, default=ROOT / "UCMC/UCMCTrack"
    )
    parser.add_argument(
        "--method", choices=["homography", "krt"], default="homography"
    )
    parser.add_argument(
        "--split", choices=["train", "val", "test", "all"], default="val"
    )
    parser.add_argument("--sequences", nargs="+")
    parser.add_argument(
        "--config",
        type=Path,
        help=(
            "Tracker YAML; tune defaults to val_e10.yaml, "
            "run to baseline.yaml"
        ),
    )
    parser.add_argument("--resume", action="store_true")
    parser.add_argument(
        "--trace-frames",
        type=int,
        nargs=2,
        metavar=("FIRST", "LAST"),
        help="Observe actual association costs over a val frame range",
    )
    parser.add_argument(
        "--fix-coasting",
        action="store_true",
        help="Correct expiry of unmatched confirmed upstream tracks",
    )
    parser.add_argument(
        "--allow-unreviewed",
        action="store_true",
        help=(
            "Experimental run only: use draft camera matrices "
            "without marking them reviewed"
        ),
    )
    parser.add_argument("--max-trials", type=int, default=25)
    parser.add_argument(
        "--evaluation-class-mode", choices=["class_aware", "class_agnostic"],
        default="class_aware",
        help="Evaluation grouping; validation tuning always uses class_agnostic",
    )
    args = parser.parse_args()
    # Keep aliases compatible with existing CLI calls.
    args.command = {
        "calibrate": "prepare-camera",
        "adapt-detections": "adapt",
        "track": "run",
        "eval": "evaluate",
    }.get(args.command, args.command)
    if args.trace_frames is not None and (
        args.command != "run"
        or not args.sequences
        or not 1 <= args.trace_frames[0] <= args.trace_frames[1]
    ):
        parser.error(
            "--trace-frames requires run, explicit --sequences "
            "and 1 <= FIRST <= LAST"
        )
    if args.fix_coasting and args.command not in ("run", "tune"):
        parser.error("--fix-coasting applies to run or tune commands only")
    if args.allow_unreviewed and args.command != "run":
        parser.error(
            "--allow-unreviewed is restricted to experimental run commands"
        )
    from src.tracking.calibration import prepare_registry, resolve_calibration

    if args.command == "prepare-camera":
        if args.calibration.name != "registry.json":
            parser.error(
                "prepare-camera writes registry.json; "
                "use that calibration filename"
            )
        print(
            json.dumps(
                prepare_registry(args.dataset, args.calibration.parent),
                indent=2,
            )
        )
        return 0
    metadata = read_sequences(args.dataset)
    names = args.sequences or sorted(
        s
        for s, info in metadata.items()
        if args.split == "all" or info["split"] == args.split
    )
    if args.command == "smoke":
        from src.tracking.tuning import SMOKE_SEQUENCES

        if args.sequences and set(args.sequences) != set(SMOKE_SEQUENCES):
            parser.error("Smoke uses the three fixed smoke sequences")
        names = SMOKE_SEQUENCES
    if (
        not names
        or len(set(names)) != len(names)
        or set(names) - set(metadata)
    ):
        parser.error("Invalid sequence selection")
    if args.trace_frames is not None and any(
        metadata[s]["split"] != "val" for s in names
    ):
        parser.error(
            "Association trace experiments are restricted to val sequences"
        )
    if args.command == "status":
        status = []
        for name in names:
            try:
                camera = resolve_calibration(
                    args.calibration, name, args.method
                )
                status.append(
                    dict(
                        sequence=name,
                        method=args.method,
                        status=camera["status"],
                    )
                )
            except (ValueError, KeyError, FileNotFoundError) as exc:
                status.append(
                    dict(
                        sequence=name,
                        method=args.method,
                        status="needs_review",
                        reason=str(exc),
                    )
                )
        print(json.dumps(status, indent=2))
        return 0 if all(r["status"] == "reviewed" for r in status) else 2
    output = (
        args.output
        or ROOT / "outputs/tracking" / f"{args.command}_{args.method}"
    )
    if args.command == "adapt":
        from src.tracking.detections import (
            normalize_detections,
            write_mot_detections,
        )

        handoff = json.loads(
            (args.detections / "detection_handoff_config.json").read_text()
        )
        if handoff.get("class_mapping") != {
            str(k): v for k, v in CLASS_NAMES.items()
        }:
            raise ValueError("Detector handoff class mapping mismatch")
        if (
            output.resolve() == args.detections.resolve()
            or args.detections.resolve() in output.resolve().parents
        ):
            raise ValueError(
                "Adapted output must be outside source detections"
            )
        output.mkdir(parents=True, exist_ok=True)
        sources = {}
        for name in names:
            source = args.detections / f"{name}.csv"
            rows = normalize_detections(
                source, name, int(metadata[name]["num_frames"])
            )
            write_mot_detections(output / f"{name}.txt", rows)
            sources[name] = dict(
                sha256=sha256_file(source),
                output_sha256=sha256_file(output / f"{name}.txt"),
                rows=len(rows),
                frames=int(metadata[name]["num_frames"]),
            )
        from src.tracking import detections as adapter

        result = dict(
            sequences=names,
            sources=sources,
            handoff=handoff,
            adapter_sha256=sha256_file(adapter.__file__),
            output_columns=adapter.MOT_COLUMNS,
            id_policy="1-based original source row, stable frame sort",
        )
        write_json(output / "adapter_manifest.json", result)
    elif args.command == "evaluate":
        from src.tracking.evaluation import evaluate_run

        result = evaluate_run(
            args.dataset, output, args.upstream, args.sequences,
            class_mode=args.evaluation_class_mode,
        )
    elif args.command == "run":
        from src.tracking.runner import run_tracking

        config_path = args.config or ROOT / "configs/tracking/baseline.yaml"
        config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        result = run_tracking(
            args.dataset,
            args.detections,
            args.calibration,
            output,
            config,
            args.method,
            names,
            args.resume,
            args.upstream,
            allow_unreviewed=args.allow_unreviewed,
            fix_coasting=args.fix_coasting,
            trace_frames=args.trace_frames,
        )
    elif args.command == "smoke":
        from src.tracking.tuning import run_smoke

        result = run_smoke(
            args.dataset,
            args.detections,
            args.calibration,
            output,
            args.upstream,
            args.resume,
        )
    else:
        from src.tracking.tuning import confirm_validation, tune

        val = {s for s, info in metadata.items() if info["split"] == "val"}
        if args.split != "val" or set(names) != val:
            parser.error(
                "Validation commands require the fixed val split; "
                "Tune-8 is selected internally"
            )
        if args.command == "confirm-val":
            result = confirm_validation(
                args.dataset,
                args.detections,
                args.calibration,
                output,
                args.upstream,
            )
            print(json.dumps(result, indent=2, default=str))
            return 0
        config = (
            yaml.safe_load(args.config.read_text(encoding="utf-8"))
            if args.config
            else None
        )
        result = tune(
            args.dataset,
            args.detections,
            args.calibration,
            output,
            args.method,
            args.upstream,
            args.resume,
            args.max_trials,
            config=config,
            fix_coasting=args.fix_coasting,
        )
    print(json.dumps(result, indent=2, default=str))
    return 0


class ProgressHandler(logging.Handler):
    """Turn the pipeline's progress log lines into tqdm bars.

    Kept here, not in src/tracking, so the run fingerprint does not change.
    """

    SEQUENCE = re.compile(r"^(Tracking|Evaluating) (\S+) \((\d+)/(\d+)\)$")
    FRAME = re.compile(r"^(\S+) frame (\d+)/(\d+)$")

    def __init__(self, tqdm_class=None, position=0):
        super().__init__()
        from tqdm import tqdm

        self.tqdm = tqdm_class or tqdm
        self.position = position
        self.phase = None
        self.sequences = self.frames = None

    def emit(self, record):
        message = record.getMessage()
        if match := self.SEQUENCE.match(message):
            verb, name, index, total = match.groups()
            if self.phase != verb or int(index) == 1:
                if self.sequences is not None:
                    self.sequences.close()
                self.sequences = self.tqdm(
                    total=int(total),
                    desc=verb,
                    unit="seq",
                    position=self.position,
                    leave=False,
                )
                self.phase = verb
            self.sequences.n = int(index) - 1
            self.sequences.set_postfix_str(name)
            if self.frames is not None:
                self.frames.close()
                self.frames = None
            return
        if match := self.FRAME.match(message):
            name, frame, total = match.groups()
            if self.frames is None:
                self.frames = self.tqdm(
                    total=int(total),
                    desc=name,
                    unit="frame",
                    position=self.position + 1,
                    leave=False,
                )
            self.frames.n = int(frame)
            self.frames.refresh()
            if self.sequences is not None and frame == total:
                self.sequences.n += 1
                self.sequences.refresh()
            return
        self.tqdm.write(f"[TRACKING] {message}", file=sys.stderr)

    def close(self):
        for bar in (self.frames, self.sequences):
            if bar is not None:
                bar.close()
        super().close()


if __name__ == "__main__":
    if "--no-progress" in sys.argv:
        sys.argv.remove("--no-progress")
        logging.basicConfig(
            level=logging.INFO, format="[TRACKING] %(message)s"
        )
    else:
        logging.basicConfig(level=logging.INFO, handlers=[ProgressHandler()])
    try:
        sys.exit(main())
    except (ValueError, KeyError, FileNotFoundError, FileExistsError) as exc:
        logging.error("%s", exc)
        sys.exit(2)
