"""Run one complete sequence with a frozen tracker and export a demo MP4."""

import argparse
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def run_demo(tracker, dataset, detections, sequence, output, render_frames=250):
    """Keep the frozen settings; only resolve input/output paths for this run."""
    import yaml

    dataset, detections, output = map(Path, (dataset, detections, output))
    if output.exists():
        raise FileExistsError(f"Choose a fresh output folder: {output}")
    seq_dir = dataset / "tracking" / sequence
    det_csv = detections / f"{sequence}.csv"
    if tracker in ("DeepSORT", "OC-SORT"):
        from scripts.tracking.run_tracking import run_tracking

        tag = "deepsort" if tracker == "DeepSORT" else "ocsort"
        source = ROOT / f"configs/frozen/{tag}/{tag}_frozen_for_test.yaml"
        config = yaml.safe_load(source.read_text(encoding="utf-8"))
        config["dataset"]["sequence"].update(
            directory=str(seq_dir.resolve()), detections_file=str(det_csv.resolve())
        )
        config["output"]["root_dir"] = str(output.resolve().parent)
        config["visualization"]["ignored_regions_file"] = str(
            (dataset / "canonical/ignored_regions.csv").resolve()
        )
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "run.yaml"
            path.write_text(yaml.safe_dump(config), encoding="utf-8")
            # Full video is produced by the existing streaming renderer.
            return run_tracking(path, output.name)

    if tracker != "UCMCTrack":
        raise ValueError(f"Unknown tracker: {tracker}")
    from scripts.tracking.run_ucmc_single_seq import run_single_sequence

    frozen = ROOT / "configs/frozen/ucmc"
    run_single_sequence(SimpleNamespace(
        sequence=sequence, seq_dir=seq_dir, det_csv=det_csv,
        calib_json=frozen / "registry_reviewed_h100_4f0dde18.json",
        frozen_yaml=frozen / "ucmctrack_frozen_for_test.yaml",
        gmc_cache_dir=output.parent / "cache/gmc", output_dir=output,
    ))
    from src.datasets.sequence import read_sequence_info
    from src.tracking.visualization import AnnotatedVideoWriter
    import cv2
    import numpy as np
    import pandas as pd

    metadata, frames_dir, pattern = read_sequence_info(seq_dir)
    table = pd.read_csv(output / f"predictions/{sequence}_class_aware.csv")
    # Render a short preview after tracking the complete timeline.
    limit = min(metadata.num_frames, render_frames or metadata.num_frames)
    video = output / "demo.mp4"
    with AnnotatedVideoWriter(video, metadata) as writer:
        for frame in range(1, limit + 1):
            path = frames_dir / pattern.format(frame_id=frame)
            image = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
            if image is None:
                raise ValueError(f"Unreadable image: {path}")
            for row in table[table.frame_id == frame].itertuples():
                x, y, w, h = map(round, (row.x, row.y, row.w, row.h))
                cv2.rectangle(image, (x, y), (x + w, y + h), (0, 220, 80), 2)
                cv2.putText(image, f"ID {row.track_id}", (x, max(y - 4, 15)),
                            cv2.FONT_HERSHEY_SIMPLEX, .5, (0, 220, 80), 1)
            writer.write(image)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tracker", choices=("DeepSORT", "OC-SORT", "UCMCTrack"), required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--detections", type=Path, required=True)
    parser.add_argument("--sequence", default="MVI_20012")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--render-frames", type=int, default=250,
                        help="UCMC preview length; 0 renders the complete sequence")
    args = parser.parse_args()
    if args.render_frames < 0:
        parser.error("--render-frames must be nonnegative")
    print(run_demo(args.tracker, args.dataset, args.detections, args.sequence,
                   args.output, args.render_frames))


if __name__ == "__main__":
    main()
