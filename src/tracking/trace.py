"""Observe actual upstream association calls without replacing their cost."""

from contextlib import contextmanager

import numpy as np

COST_COLUMNS = [
    "frame_id",
    "class_id",
    "track_id",
    "det_id",
    "cost",
    "tracker_class",
    "stage",
    "gate_limit",
    "above_gate",
    "assigned",
    "mahalanobis",
    "logdet_s",
    "innovation_x",
    "innovation_y",
    "predicted_x",
    "predicted_y",
    "measurement_sigma_max",
    "innovation_sigma_max",
    "track_status",
    "diagnostic_error",
]


@contextmanager
def capture_costs(tracker, detections, rows, frame, category):
    """Restore every patched instance method, including when update raises."""
    lookup = {id(d.y): d for d in detections}
    originals, recorded = [], []
    try:
        for track in tracker.trackers:
            original = track.distance
            originals.append((track, original))

            def distance(y, covariance, original=original, track=track):
                cost = original(y, covariance)
                detection = lookup.get(id(y))
                stage = (
                    "tentative"
                    if track.status.name == "Tentative"
                    else (
                        "high"
                        if detection is not None
                        and detection.conf >= tracker.high_score
                        else "low"
                    )
                )
                gate = tracker.a2 if stage == "low" else tracker.a1
                predicted = track.kf.H @ track.kf.x
                innovation = y - predicted
                s = track.kf.H @ track.kf.P @ track.kf.H.T + covariance
                item = dict(
                    frame_id=frame,
                    tracker_class=category,
                    class_id=(
                        detection.class_id if detection is not None else None
                    ),
                    track_id=track.id,
                    det_id=detection.id if detection is not None else None,
                    cost=float(cost),
                    stage=stage,
                    gate_limit=gate,
                    above_gate=bool(cost > gate),
                    assigned=False,
                    innovation_x=float(innovation[0, 0]),
                    innovation_y=float(innovation[1, 0]),
                    predicted_x=float(predicted[0, 0]),
                    predicted_y=float(predicted[1, 0]),
                    track_status=track.status.name,
                    diagnostic_error="",
                )
                try:
                    sign, logdet = np.linalg.slogdet(s)
                    item.update(
                        mahalanobis=float(
                            (innovation.T @ np.linalg.solve(s, innovation))[
                                0, 0
                            ]
                        ),
                        logdet_s=float(logdet) if sign > 0 else float("nan"),
                        measurement_sigma_max=float(
                            np.sqrt(max(0, np.linalg.eigvalsh(covariance)[-1]))
                        ),
                        innovation_sigma_max=float(
                            np.sqrt(max(0, np.linalg.eigvalsh(s)[-1]))
                        ),
                    )
                except (
                    ValueError,
                    np.linalg.LinAlgError,
                    FloatingPointError,
                ) as exc:
                    # A diagnostic failure must not replace a valid upstream result.
                    item["diagnostic_error"] = str(exc)
                rows.append(item)
                recorded.append(item)
                return cost

            track.distance = distance
        yield
        matched = {
            (t.id, detections[t.detidx].id)
            for t in tracker.trackers
            if 0 <= t.detidx < len(detections)
        }
        for item in recorded:
            item["assigned"] = (item["track_id"], item["det_id"]) in matched
    finally:
        for track, original in originals:
            track.distance = original
