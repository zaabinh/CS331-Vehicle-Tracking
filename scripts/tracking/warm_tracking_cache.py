"""Fill a run root's detection, CMC and stabilize caches before tracking.



Uses the same cache writers as run_tracking(), so `tracking_pipeline.py run`

later finds matching caches (keys include detector CSV, images and code).

Optional: without it the runner computes CMC itself, one sequence at a time.

With --calibration it also fills the drift-compensation (stabilize) cache.

"""

import argparse

import os

import sys

import time

from concurrent.futures import ProcessPoolExecutor, as_completed

from pathlib import Path


for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):

    os.environ[variable] = "1"


ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT))


from src.tracking.common import (  # noqa: E402
    find_detection_csv,
    find_sequence_images,
    read_sequences,
    sha256_file,
)

from src.tracking.detections import (  # noqa: E402
    detections_by_frame,
    load_cached_detections,
)

from src.tracking.calibration import resolve_calibration  # noqa: E402

from src.tracking.gmc import load_or_estimate_gmc  # noqa: E402

from src.tracking.stabilize import (  # noqa: E402
    reference_of,
    stabilize_sequence,
)


def warm(job):

    import cv2

    cv2.setNumThreads(1)

    dataset, detections, cache, sequence, frames, calibration = job

    begin = time.perf_counter()

    source = find_detection_csv(detections, sequence)

    rows, _ = load_cached_detections(
        source, sequence, frames, cache / "detections"
    )

    by_frame = detections_by_frame(rows)

    transforms, provenance = load_or_estimate_gmc(
        sequence,
        find_sequence_images(dataset, sequence),
        by_frame,
        frames,
        cache / "gmc",
        sha256_file(source),
    )

    rejected = None

    if calibration:

        camera = resolve_calibration(calibration, sequence, "homography")

        _, manifest = stabilize_sequence(
            dataset,
            detections,
            read_sequences(dataset),
            sequence,
            reference_of(calibration, sequence, camera),
            camera,
            by_frame,
            transforms,
            cache,
            sha256_file(source),
        )

        rejected = manifest["keyframes_rejected"]

    return (
        sequence,
        time.perf_counter() - begin,
        len(provenance["failures"]),
        rejected,
    )


def main():

    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--dataset", type=Path, default=ROOT / "outputs/ua_detrac/dataset_v1.1"
    )

    parser.add_argument("--detections", type=Path, required=True)

    parser.add_argument(
        "--run-root",
        type=Path,
        required=True,
        help="Parent of the split run folders; caches go to RUN_ROOT/cache",
    )

    parser.add_argument(
        "--split",
        nargs="+",
        choices=["train", "val", "test"],
        default=["val", "test"],
    )

    parser.add_argument("--workers", type=int, default=4)

    parser.add_argument(
        "--calibration",
        type=Path,
        help="Registry; also build stabilize caches (homography method)",
    )

    args = parser.parse_args()

    metadata = read_sequences(args.dataset)

    names = sorted(
        s for s, row in metadata.items() if row["split"] in args.split
    )

    jobs = [
        (
            args.dataset,
            args.detections,
            args.run_root / "cache",
            s,
            int(metadata[s]["num_frames"]),
            args.calibration,
        )
        for s in names
    ]

    begin = time.perf_counter()

    with ProcessPoolExecutor(max_workers=args.workers) as pool:

        futures = [pool.submit(warm, job) for job in jobs]

        for count, future in enumerate(as_completed(futures), 1):

            sequence, seconds, fallbacks, rejected = future.result()

            extra = (
                "" if rejected is None else f", rejected keyframes={rejected}"
            )

            print(
                f"[CACHE] {count}/{len(jobs)} {sequence}: {seconds:.0f}s, "
                f"identity fallbacks={fallbacks}{extra}",
                flush=True,
            )

    print(f"[CACHE] done in {time.perf_counter() - begin:.0f}s", flush=True)


if __name__ == "__main__":

    main()
