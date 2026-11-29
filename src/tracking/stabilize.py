"""Cached registration of every frame to its camera's calibration image.

M[t] maps frame-t pixels to the reference image, so ``inv(M[t]) @ A`` is the
ground-to-image map of frame t. Keyframes are registered directly (SIFT on
background, RANSAC homography); frames in between chain the CMC affines from
the last accepted keyframe. After a rejected keyframe M is held instead, so
chained CMC bias never outlives one interval.
"""

import json
import logging
from pathlib import Path

import cv2
import numpy as np

from .calibration import read_registry
from .common import (
    find_detection_csv,
    find_sequence_images,
    fingerprint,
    sha256_file,
    write_json,
)
from .detections import (
    GroundMapper,
    detections_by_frame,
    load_cached_detections,
)
from .gmc import foreground_mask

PARAMETERS = dict(
    keyframe_interval=25,
    sift_features=3000,
    ratio=0.75,
    ransac_px=2.0,
    min_inliers=40,
    max_residual_px=1.5,
)
METHODS = ("reference", "keyframe", "chained", "rejected", "held")


def reference_of(registry_path, sequence, camera):
    """Return the sequence and frame whose image the calibration was drawn on."""
    source = camera.get("calibration_source", f"sequence:{sequence}")
    kind, _, name = source.partition(":")
    if kind == "group":
        name = read_registry(registry_path)["groups"][name][
            "reference_sequence"
        ]
    elif kind != "sequence":
        raise ValueError(f"{sequence}: unknown calibration source {source}")
    return name, int(camera.get("source_frame", 1))


def frame_mapper(ground_to_image, image_points, matrix):
    """Ground mapper of a frame whose pixels map to the reference by matrix."""
    inverse = np.linalg.inv(matrix)
    points = None
    if image_points is not None and len(image_points):
        points = cv2.perspectiveTransform(
            np.asarray(image_points, np.float64)[:, None], inverse
        )[:, 0]
    return GroundMapper(inverse @ np.asarray(ground_to_image), points)


def _features(sift, image, boxes):
    return sift.detectAndCompute(image, foreground_mask(image.shape, boxes))


def register(sift, reference, image, boxes, parameters=PARAMETERS):
    """Directly fit frame->reference; reject weak or loose fits."""
    keys, descriptors = _features(sift, image, boxes)
    ref_keys, ref_descriptors = reference
    if descriptors is None or len(keys) < 2 or ref_descriptors is None:
        return None, 0, np.nan, "insufficient_features"
    pairs = cv2.BFMatcher(cv2.NORM_L2).knnMatch(
        descriptors, ref_descriptors, k=2
    )
    matches = [
        p[0]
        for p in pairs
        if len(p) == 2 and p[0].distance < parameters["ratio"] * p[1].distance
    ]
    if len(matches) < parameters["min_inliers"]:
        return None, len(matches), np.nan, "insufficient_matches"
    source = np.float32([keys[m.queryIdx].pt for m in matches])
    target = np.float32([ref_keys[m.trainIdx].pt for m in matches])
    matrix, inliers = cv2.findHomography(
        source, target, cv2.RANSAC, parameters["ransac_px"]
    )
    if matrix is None or not np.isfinite(matrix).all():
        return None, 0, np.nan, "ransac_failed"
    keep = inliers.ravel() > 0
    error = np.linalg.norm(
        cv2.perspectiveTransform(source[keep][:, None], matrix)[:, 0]
        - target[keep],
        axis=1,
    )
    count, residual = int(keep.sum()), float(np.median(error))
    if count < parameters["min_inliers"]:
        return None, count, residual, "insufficient_inliers"
    if residual > parameters["max_residual_px"]:
        return None, count, residual, "high_residual"
    return matrix / matrix[2, 2], count, residual, None


def estimate_stabilization(
    read_frame,
    boxes_of,
    transforms,
    num_frames,
    reference_image,
    reference_boxes,
    anchor_frame=None,
    parameters=PARAMETERS,
):
    """Return M (num_frames+1, 3, 3) and per-frame quality arrays.

    anchor_frame: the frame that is the reference image (M = I there); None
    when the reference image belongs to another sequence, in which case the
    first accepted keyframe becomes the anchor.
    """
    cv2.setRNGSeed(42)
    sift = cv2.SIFT_create(parameters["sift_features"])
    reference = _features(sift, reference_image, reference_boxes)
    step = parameters["keyframe_interval"]
    matrices = np.repeat(np.eye(3)[None], num_frames + 1, axis=0)
    method = np.zeros(num_frames + 1, np.int8)
    inliers = np.zeros(num_frames + 1, np.int32)
    residual = np.full(num_frames + 1, np.nan)
    failures = []

    def attempt(frame):
        matrix, count, error, reason = register(
            sift, reference, read_frame(frame), boxes_of(frame), parameters
        )
        inliers[frame], residual[frame] = count, error
        if reason:
            failures.append(dict(frame_id=frame, reason=reason))
        return matrix

    if anchor_frame is None:
        for anchor_frame in range(1, num_frames + 1, step):
            matrix = attempt(anchor_frame)
            if matrix is not None:
                break
        else:
            raise ValueError("No keyframe registers to the reference image")
        matrices[anchor_frame], method[anchor_frame] = matrix, 1
    affine = np.zeros((num_frames + 1, 3, 3))
    affine[:, :2], affine[:, 2, 2] = transforms, 1.0
    for frames, forward in (
        (range(anchor_frame + 1, num_frames + 1), True),
        (range(anchor_frame - 1, 0, -1), False),
    ):
        held = False
        for frame in frames:
            previous = frame - 1 if forward else frame + 1
            if held:
                # Chained CMC drifts ~2 px per interval; holding is bounded.
                matrices[frame], method[frame] = matrices[previous], 4
            else:
                # transforms[f] maps frame f-1 pixels to frame f.
                if forward:
                    chained = matrices[previous] @ np.linalg.inv(affine[frame])
                else:
                    chained = matrices[previous] @ affine[previous]
                matrices[frame], method[frame] = chained / chained[2, 2], 2
            if abs(frame - anchor_frame) % step == 0:
                matrix = attempt(frame)
                held = matrix is None
                if held:
                    matrices[frame], method[frame] = matrices[previous], 3
                else:
                    matrices[frame], method[frame] = matrix, 1
    return (
        matrices,
        dict(method=method, inliers=inliers, residual=residual),
        failures,
    )


def load_or_estimate_stabilization(
    sequence,
    images,
    by_frame,
    num_frames,
    cache_dir,
    detections_sha256,
    transforms,
    reference_path,
    reference_boxes,
    anchor_frame,
    reference_sha256=None,
):
    """Cache M against images, detections, CMC, reference image and code."""
    if set(range(1, num_frames + 1)) - set(images):
        raise ValueError(f"{sequence}: incomplete stabilization timeline")
    if transforms.shape != (num_frames + 1, 2, 3):
        raise ValueError(f"{sequence}: CMC transforms have the wrong shape")
    reference_hash = sha256_file(reference_path)
    if reference_sha256 and reference_hash != reference_sha256:
        raise ValueError(f"{sequence}: reference image differs from review")
    provenance = dict(
        code=sha256_file(__file__),
        opencv_version=cv2.__version__,
        sequence=sequence,
        num_frames=num_frames,
        detections_sha256=detections_sha256,
        images_sha256=fingerprint(
            [sha256_file(images[f]) for f in range(1, num_frames + 1)]
        ),
        cmc_sha256=fingerprint(np.round(transforms, 12).tolist()),
        reference_sha256=reference_hash,
        anchor_frame=anchor_frame,
        parameters=PARAMETERS,
    )
    path = Path(cache_dir) / f"{sequence}_{fingerprint(provenance)}.npz"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        manifest = json.loads(path.with_suffix(".json").read_text())
        with np.load(path, allow_pickle=False) as data:
            matrices = data["homographies"]
        if (
            {k: manifest.get(k) for k in provenance} != provenance
            or matrices.shape != (num_frames + 1, 3, 3)
            or not np.isfinite(matrices).all()
        ):
            raise ValueError(f"{sequence}: invalid stabilization cache {path}")
        return matrices, manifest

    def read(frame):
        image = cv2.imread(str(images[frame]), cv2.IMREAD_GRAYSCALE)
        if image is None:
            raise ValueError(f"{sequence}: unreadable frame {frame}")
        return image

    reference = cv2.imread(str(reference_path), cv2.IMREAD_GRAYSCALE)
    if reference is None:
        raise ValueError(f"{sequence}: unreadable reference image")
    matrices, quality, failures = estimate_stabilization(
        read,
        lambda f: [] if f not in by_frame else by_frame[f][:, 2:6],
        transforms,
        num_frames,
        reference,
        reference_boxes,
        anchor_frame,
    )
    for frame in failures:
        logging.warning(
            "Stabilize %s frame %d: %s; holding the last estimate",
            sequence,
            frame["frame_id"],
            frame["reason"],
        )
    temp = path.with_suffix(".tmp")
    with temp.open("wb") as stream:
        np.savez_compressed(stream, homographies=matrices, **quality)
    temp.replace(path)
    keyframes = quality["method"] == 1
    manifest = dict(
        **provenance,
        keyframes_accepted=int(keyframes.sum()),
        keyframes_rejected=int((quality["method"] == 3).sum()),
        frames_held=int((quality["method"] >= 3).sum()),
        median_inliers=(
            float(np.median(quality["inliers"][keyframes]))
            if keyframes.any()
            else None
        ),
        median_residual_px=(
            float(np.median(quality["residual"][keyframes]))
            if keyframes.any()
            else None
        ),
        failures=failures,
    )
    write_json(path.with_suffix(".json"), manifest)
    return matrices, manifest


def stabilize_sequence(
    dataset,
    detections,
    metadata,
    sequence,
    reference,
    camera,
    by_frame,
    transforms,
    cache,
    detections_sha256,
):
    """Resolve the reference image and its vehicle boxes, then load M."""
    source, frame = reference
    rows, anchor = by_frame, frame
    if source != sequence:
        rows, anchor = (
            detections_by_frame(
                load_cached_detections(
                    find_detection_csv(detections, source),
                    source,
                    int(metadata[source]["num_frames"]),
                    Path(cache) / "detections",
                )[0]
            ),
            None,
        )
    return load_or_estimate_stabilization(
        sequence,
        find_sequence_images(dataset, sequence),
        by_frame,
        int(metadata[sequence]["num_frames"]),
        Path(cache) / "stabilize",
        detections_sha256,
        transforms,
        find_sequence_images(dataset, source)[frame],
        rows[frame][:, 2:6] if frame in rows else [],
        anchor,
        camera.get("source_image_sha256"),
    )
