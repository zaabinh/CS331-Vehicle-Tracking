"""Physically constrained road-plane homographies for review proposals.

A = K [r1 r2 t] with a centred principal point and square pixels, so the
horizon cannot be placed arbitrarily as in a free four-point homography.
Focal length is scanned; label-free car-size constancy on detector boxes
breaks ties. Metre scale still comes from the reviewer's declared priors.
"""

import cv2
import numpy as np
import pandas as pd
from scipy.optimize import least_squares


def camera(focal, size):
    width, height = size
    return np.array(
        [[focal, 0, width / 2], [0, focal, height / 2], [0, 0, 1.0]]
    )


def ground_to_image(focal, rvec, tvec, size):
    rotation = cv2.Rodrigues(np.asarray(rvec, float))[0]
    a = camera(focal, size) @ np.c_[rotation[:, :2], np.asarray(tvec, float)]
    return a / a[2, 2], rotation


def pose_from_matrix(focal, a, size):
    """Recover (rvec, t) of a physical A, choosing the camera-in-front sign."""
    m = np.linalg.inv(camera(focal, size)) @ np.asarray(a, float)
    m = m / np.linalg.norm(m[:, 0])
    if m[2, 2] < 0:
        m = -m
    rotation = np.c_[m[:, 0], m[:, 1], np.cross(m[:, 0], m[:, 1])]
    u, _, vt = np.linalg.svd(rotation)
    return cv2.Rodrigues(u @ vt)[0], m[:, 2]


def residuals(a, points, lines):
    """Pixel residuals of (u,v,x,y) marks and (u,v,axis,c) ground-line marks."""
    parts = []
    if len(points):
        marks = np.asarray(points, float)
        projected = a @ np.c_[marks[:, 2:4], np.ones(len(marks))].T
        parts.append((projected[:2] / projected[2]).T - marks[:, :2])
    if len(lines):
        inverse_t = np.linalg.inv(a).T
        for u, v, axis, c in lines:
            ground = [1.0, 0, -c] if axis == "x" else [0, 1.0, -c]
            line = inverse_t @ ground
            parts.append([(line @ [u, v, 1.0]) / np.hypot(*line[:2])])
    return np.concatenate([np.ravel(p) for p in parts])


def car_boxes(path, frame=None, window=150, size=(960, 540)):
    """Confident, unclipped car boxes, optionally near the reference frame."""
    boxes = pd.read_csv(path)
    width, height = size
    boxes = boxes[
        (boxes.class_id == 0)
        & (boxes.confidence >= 0.6)
        & (boxes.x1 > 3)
        & (boxes.x2 < width - 4)
        & (boxes.y2 < height - 3)
    ]
    if frame is not None:
        boxes = boxes[(boxes.frame_id - frame).abs() <= window]
    return boxes.reset_index(drop=True)


def _bottom_widths(a, boxes, size):
    h = np.linalg.inv(a)
    reference = np.sign(h[2] @ [size[0] / 2, size[1] - 1, 1])

    def project(u, v):
        p = h @ np.vstack([u, v, np.ones_like(u)])
        return p[:2] / p[2], np.sign(p[2]) == reference

    left, front_left = project(boxes.x1.to_numpy(), boxes.y2.to_numpy())
    right, front_right = project(boxes.x2.to_numpy(), boxes.y2.to_numpy())
    return np.linalg.norm(left - right, axis=0), front_left & front_right


def size_quality(a, boxes, size=(960, 540)):
    """Horizon side, horizon margin and spread of car ground width by row."""
    width, front = _bottom_widths(a, boxes, size)
    ok = front & np.isfinite(width) & (width > 0)
    rows = boxes.y2.to_numpy()
    medians = (
        pd.Series(np.log(width[ok]))
        .groupby(pd.qcut(rows[ok], 8, duplicates="drop"), observed=True)
        .median()
    )
    line = np.linalg.inv(a)[2]
    reference = np.sign(line @ [size[0] / 2, size[1] - 1, 1])
    centres = (boxes.x1.to_numpy() + boxes.x2.to_numpy()) / 2
    horizon = -(line[0] * centres + line[2]) / line[1]
    margin = (rows - horizon) * np.sign(line[1]) * reference
    return dict(
        behind_pct=float(100 * (1 - front.mean())),
        size_spread=float(medians.std()),
        car_width_m=float(np.exp(np.median(np.log(width[ok])))),
        horizon_margin_px=float(margin.min()),
    )


def _size_residuals(a, boxes, cells, weight, size):
    width, front = _bottom_widths(a, boxes, size)
    log_width = np.log(np.maximum(width, 1e-3))
    log_width[~front] = np.log(1e3)  # strongly penalise the far side
    medians = pd.Series(log_width).groupby(cells).median()
    return weight * (medians.to_numpy() - medians.mean())


def size_cells(boxes, min_count=15):
    """8 row x 3 column image cells with enough cars for a stable median."""
    rows = pd.qcut(boxes.y2, 8, labels=False, duplicates="drop")
    columns = pd.qcut(
        (boxes.x1 + boxes.x2) / 2, 3, labels=False, duplicates="drop"
    )
    cells = rows.astype(str) + "|" + columns.astype(str)
    keep = (cells.map(cells.value_counts()) >= min_count).to_numpy()
    return boxes[keep].reset_index(drop=True), cells[keep].to_numpy()


def scan_focal(
    points,
    lines,
    init_corners,
    boxes,
    focals,
    size=(960, 540),
    size_weight=0.0,
    cells=None,
):
    """Least-squares pose per focal; size_weight adds car-size constancy.

    With size_weight, pass boxes and cells from size_cells().
    """
    if size_weight and (cells is None or len(cells) != len(boxes)):
        raise ValueError("Car-size constancy needs size_cells() output")
    image, ground = (np.asarray(c, float) for c in init_corners)
    marked = np.array([p[2:4] for p in points], float).reshape(-1, 2)
    table = []
    for focal in focals:
        k = camera(focal, size)
        _, rvecs, tvecs, _ = cv2.solvePnPGeneric(
            np.c_[ground, np.zeros(4)], image, k, None, flags=cv2.SOLVEPNP_IPPE
        )
        best = None
        for rvec, tvec in zip(rvecs, tvecs):

            def objective(p):
                a, _ = ground_to_image(focal, p[:3], p[3:], size)
                r = residuals(a, points, lines)
                if size_weight:
                    r = np.r_[
                        r, _size_residuals(a, boxes, cells, size_weight, size)
                    ]
                return r

            start = np.r_[rvec.ravel(), tvec.ravel()]
            if size_weight:
                fit = least_squares(
                    objective,
                    start,
                    method="trf",
                    loss="soft_l1",
                    f_scale=3.0,
                    max_nfev=3000,
                )
            else:
                fit = least_squares(
                    objective, start, method="lm", max_nfev=4000
                )
            a, rotation = ground_to_image(focal, fit.x[:3], fit.x[3:], size)
            depth = (
                np.c_[marked, np.zeros(len(marked))] @ rotation.T + fit.x[3:]
            )
            if fit.x[5] <= 0 or (len(marked) and (depth[:, 2] <= 0).any()):
                continue
            geometric = residuals(a, points, lines)
            score = float(np.mean(fit.fun**2))
            if best is None or score < best["cost"]:
                best = dict(
                    cost=score,
                    rmse=float(np.sqrt(np.mean(geometric**2))),
                    A=a,
                    height_m=float(abs((rotation.T @ fit.x[3:])[2])),
                )
        if best:
            table.append(dict(focal=float(focal), **best))
    return pd.DataFrame(table)


def select_focal(table, boxes, size, tolerance, relative=False):
    """Feasible horizon first; then the geometric middle of the tie band."""
    quality = pd.DataFrame([size_quality(a, boxes, size) for a in table.A])
    table = pd.concat([table.reset_index(drop=True), quality], axis=1)
    feasible = table[(table.behind_pct == 0) & (table.horizon_margin_px > 10)]
    if feasible.empty:
        return None, table
    column = "cost" if relative else "rmse"
    best = feasible[column].min()
    limit = best * (1 + tolerance) if relative else best + tolerance
    band = feasible[feasible[column] <= limit]
    band = band[band.size_spread <= band.size_spread.min() + 0.02]
    middle = np.sqrt(band.focal.min() * band.focal.max())
    pick = band.loc[(np.log(band.focal) - np.log(middle)).abs().idxmin()]
    result = pick.to_dict()
    result["focal_band_px"] = [
        float(band.focal.min()),
        float(band.focal.max()),
    ]
    return result, table


def click_sensitivity(
    points, focal, a, boxes, size=(960, 540), trials=100, sigma=1.5, seed=0
):
    """p5/p95 far-field distance ratio when marks move by N(0, sigma) px."""
    rng = np.random.default_rng(seed)
    feet = np.c_[(boxes.x1 + boxes.x2) / 2, boxes.y2]
    far = feet[feet[:, 1] <= np.percentile(feet[:, 1], 5)]
    origin = [size[0] / 2, size[1] - 1, 1]

    def far_distance(matrix):
        h = np.linalg.inv(matrix)
        p = h @ np.c_[far, np.ones(len(far))].T
        o = h @ origin
        return np.median(
            np.linalg.norm((p[:2] / p[2]).T - o[:2] / o[2], axis=1)
        )

    base = far_distance(a)
    rvec, tvec = pose_from_matrix(focal, a, size)
    ratios = []
    for _ in range(trials):
        noisy = [
            (u + rng.normal(0, sigma), v + rng.normal(0, sigma), x, y)
            for u, v, x, y in points
        ]

        def objective(p):
            return residuals(
                ground_to_image(focal, p[:3], p[3:], size)[0], noisy, []
            )

        fit = least_squares(
            objective, np.r_[rvec.ravel(), tvec], method="lm", max_nfev=4000
        )
        if fit.x[5] > 0:
            matrix, _ = ground_to_image(focal, fit.x[:3], fit.x[3:], size)
            ratios.append(far_distance(matrix) / base)
    return [float(np.percentile(ratios, 5)), float(np.percentile(ratios, 95))]
