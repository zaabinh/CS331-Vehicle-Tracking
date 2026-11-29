"""Detection-only road-plane diagnostics; thresholds are advisory, not GT."""

import cv2
import numpy as np
import pandas as pd

from .detections import GroundMapper


def horizon_distance(homography, points, reference):
    """Signed pixel distance, positive on the marked road patch's side.

    Opposite side is a projective inconsistency, not proof of negative physical
    camera depth. An affine map has no finite horizon and returns infinity.
    """
    line = np.asarray(homography, float)[2].copy()
    reference_value = line @ np.r_[reference, 1.0]
    if abs(reference_value) <= np.linalg.norm(line) * 1e-12:
        raise ValueError("Road reference lies on the projective horizon")
    norm = np.linalg.norm(line[:2])
    if norm == 0:
        return np.full(len(points), np.inf)
    line *= np.sign(reference_value) / norm
    return np.column_stack([points, np.ones(len(points))]) @ line


def sensitivity(record, feet, trials=32, jitter_px=1.5, seed=42):
    """Perturb four clicks uniformly; keep the declared ground marks fixed.

    Measure distance-to-ground-centroid ratios at up to 128 far detections.
    These are sensitivity measurements, not calibration error estimates.
    """
    if trials < 0 or jitter_px < 0 or not np.isfinite(jitter_px):
        raise ValueError("Invalid Monte Carlo settings")
    image = np.asarray(record.get("image_points", []), float)
    ground = np.asarray(record.get("ground_points", []), float)
    if not trials or not len(feet) or image.shape != (4, 2):
        return dict(mc_status="not_run")
    if ground.shape != (4, 2):
        return dict(mc_status="missing_ground_marks")
    h = np.asarray(record["H_image_to_ground"], float)
    reference = image.mean(axis=0)
    order = np.argsort(horizon_distance(h, feet, reference))
    far = feet[order[: max(1, (len(feet) + 3) // 4)]]
    far = far[np.linspace(0, len(far) - 1, min(128, len(far))).astype(int)]
    points = np.column_stack([far, np.ones(len(far))])
    base = points @ h.T
    valid = np.abs(base[:, 2]) > 1e-12
    points, base = points[valid], base[valid]
    distance = np.linalg.norm(
        base[:, :2] / base[:, 2, None] - ground.mean(axis=0), axis=1
    )
    points, distance = points[distance > 1e-9], distance[distance > 1e-9]
    if not len(points):
        return dict(mc_status="no_finite_reference_distances")
    rng = np.random.default_rng(seed)
    ratios, opposite, invalid = [], [], 0
    for _ in range(trials):
        marks = image + rng.uniform(-jitter_px, jitter_px, image.shape)
        candidate, _ = cv2.findHomography(marks, ground, method=0)
        if (
            candidate is None
            or not np.isfinite(candidate).all()
            or np.linalg.matrix_rank(candidate) < 3
            or not cv2.isContourConvex(marks.astype(np.float32))
        ):
            invalid += 1
            continue
        try:
            signed = horizon_distance(candidate, points[:, :2], marks.mean(0))
        except ValueError:
            invalid += 1
            continue
        opposite.append(float(np.mean(signed <= 0)))
        projected = points @ candidate.T
        finite = np.abs(projected[:, 2]) > 1e-12
        values = (
            np.linalg.norm(
                projected[finite, :2] / projected[finite, 2, None]
                - ground.mean(axis=0),
                axis=1,
            )
            / distance[finite]
        )
        ratios.extend(values[np.isfinite(values)].tolist())
    return dict(
        mc_status="complete" if ratios else "no_finite_trials",
        mc_trials=trials,
        mc_invalid_trials=invalid,
        mc_points=len(points),
        mc_jitter_px=jitter_px,
        mc_distance_ratio_p05=(
            float(np.percentile(ratios, 5)) if ratios else None
        ),
        mc_distance_ratio_p95=(
            float(np.percentile(ratios, 95)) if ratios else None
        ),
        mc_opposite_fraction_p95=(
            float(np.percentile(opposite, 95)) if opposite else None
        ),
    )


def inspect_geometry(
    record,
    rows,
    boundary_sigma=0.0,
    margin_px=30.0,
    sigma_limit_m=10.0,
    trials=32,
    jitter_px=1.5,
    seed=42,
):
    """Inspect normalized, confidence-filtered detections with upstream R.

    No ground truth, target filtering, matrix correction or review-state edits
    occur here. A low reported sigma can still come from an incorrect scale.
    """
    if (
        not np.isfinite([margin_px, sigma_limit_m]).all()
        or min(margin_px, sigma_limit_m) <= 0
    ):
        raise ValueError("Geometry warning limits must be finite and positive")
    image = np.asarray(record["image_points"], float)
    if image.shape != (4, 2) or not np.isfinite(image).all():
        raise ValueError("Diagnostics require four finite ordered image marks")
    mapper = GroundMapper(record["A_ground_to_image"])
    feet = np.column_stack(
        [rows[:, 2] + rows[:, 4] / 2, rows[:, 3] + rows[:, 5]]
    )
    signed = horizon_distance(mapper.H, feet, image.mean(axis=0))
    data = []
    for row, foot, distance in zip(rows, feet, signed):
        item = dict(
            frame_id=int(row[0]),
            det_id=int(row[1]),
            class_id=int(row[7]),
            confidence=float(row[6]),
            foot_u=float(foot[0]),
            foot_v=float(foot[1]),
            horizon_distance_px=(
                float(distance) if np.isfinite(distance) else None
            ),
            opposite_side=bool(distance <= 0),
            near_horizon=bool(distance < margin_px),
            ground_x=None,
            ground_y=None,
            sigma_max_m=None,
            mapping_error="",
        )
        try:
            position, covariance = mapper.mapto(
                row[2:6], record["image_size"], boundary_sigma
            )
            item.update(
                ground_x=float(position[0, 0]),
                ground_y=float(position[1, 0]),
                sigma_max_m=float(
                    np.sqrt(max(0, np.linalg.eigvalsh(covariance)[-1]))
                ),
            )
        except (ValueError, np.linalg.LinAlgError) as exc:
            item["mapping_error"] = str(exc)
        data.append(item)
    columns = [
        "frame_id",
        "det_id",
        "class_id",
        "confidence",
        "foot_u",
        "foot_v",
        "horizon_distance_px",
        "opposite_side",
        "near_horizon",
        "ground_x",
        "ground_y",
        "sigma_max_m",
        "mapping_error",
    ]
    details = pd.DataFrame(data, columns=columns)
    sigma = details.sigma_max_m.dropna().to_numpy(float)
    area = (
        abs(
            np.dot(image[:, 0], np.roll(image[:, 1], 1))
            - np.dot(image[:, 1], np.roll(image[:, 0], 1))
        )
        / 2
    )
    width, height = record["image_size"]
    summary = dict(
        detections=len(rows),
        quad_area_fraction=float(area / (width * height)),
        quad_height_px=float(np.ptp(image[:, 1])),
        opposite_side_count=int(np.sum(signed <= 0)),
        near_horizon_count=int(np.sum(signed < margin_px)),
        horizon_margin_px=margin_px,
        min_horizon_distance_px=(
            float(np.min(signed))
            if len(signed) and np.isfinite(signed).any()
            else None
        ),
        sigma_limit_m=sigma_limit_m,
        sigma_p95_m=float(np.percentile(sigma, 95)) if len(sigma) else None,
        sigma_above_limit_count=int(np.sum(sigma > sigma_limit_m)),
        mapping_error_count=sum(bool(r["mapping_error"]) for r in data),
        **sensitivity(record, feet, trials, jitter_px, seed),
    )
    warnings = []
    for condition, label in (
        (not len(rows), "no_detections"),
        (summary["quad_area_fraction"] < 0.05, "small_quad"),
        (summary["quad_height_px"] < 150, "short_quad"),
        (summary["opposite_side_count"] > 0, "opposite_horizon_side"),
        (summary["near_horizon_count"] > 0, "horizon_margin"),
        (summary["sigma_above_limit_count"] > 0, "large_covariance"),
        (summary["mapping_error_count"] > 0, "projection_failure"),
        (summary.get("mc_invalid_trials", 0) > 0, "unstable_click_fit"),
    ):
        if condition:
            warnings.append(label)
    low, high = summary.get("mc_distance_ratio_p05"), summary.get(
        "mc_distance_ratio_p95"
    )
    if low is not None and (low < 1 / 1.3 or high > 1.3):
        warnings.append("click_distance_sensitivity")
    if summary.get("mc_opposite_fraction_p95", 0) not in (None, 0):
        warnings.append("click_horizon_sensitivity")
    summary["warnings"] = warnings
    return summary, details
