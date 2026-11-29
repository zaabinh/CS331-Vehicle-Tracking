"""Physical homography fit: synthetic camera recovery, QA and approval."""

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from src.tracking.calibration import resolve_calibration, save_calibration
from src.tracking.physical import (
    ground_to_image,
    pose_from_matrix,
    scan_focal,
    select_focal,
    size_quality,
)

SIZE = (960, 540)


def synthetic_camera(focal=800.0, tilt_deg=25.0, height=8.0):
    """Camera looking down the +y road axis; horizon above the image."""
    t = np.radians(tilt_deg)
    # Columns: camera axes expressed for ground x (right) and y (forward).
    rotation = np.array(
        [
            [1, 0, 0],
            [0, -np.sin(t), -np.cos(t)],
            [0, np.cos(t), -np.sin(t)],
        ]
    )
    rvec = __import__("cv2").Rodrigues(rotation)[0]
    tvec = -rotation @ [0, 0, height]
    return ground_to_image(focal, rvec.ravel(), tvec, SIZE)[0]


def project(a, ground):
    p = a @ np.c_[np.asarray(ground, float), np.ones(len(ground))].T
    return (p[:2] / p[2]).T


def car_boxes_for(a):
    rows = []
    for y in np.linspace(10, 60, 40):
        for x in (-3.5, 0, 3.5):
            (u1, v1), (u2, _) = project(a, [[x - 0.9, y], [x + 0.9, y]])
            if 5 < u1 < u2 < 950 and 0 < v1 < 535:
                rows.append([1, 0, 0.9, u1, v1 - 40, u2, v1])
    return pd.DataFrame(
        rows * 3,
        columns=["frame_id", "class_id", "confidence", "x1", "y1", "x2", "y2"],
    )


class PhysicalFitTests(unittest.TestCase):
    def setUp(self):
        self.a = synthetic_camera()
        self.ground = [[0, 20], [3.5, 20], [3.5, 32], [0, 32]]
        self.image = project(self.a, self.ground)
        self.boxes = car_boxes_for(self.a)

    def test_pose_round_trip(self):
        rvec, tvec = pose_from_matrix(800.0, self.a, SIZE)
        again, _ = ground_to_image(800.0, rvec.ravel(), tvec, SIZE)
        self.assertTrue(np.allclose(again, self.a, atol=1e-9))

    def test_recovers_marks_and_keeps_cars_below_horizon(self):
        points = [(*p, *g) for p, g in zip(self.image, self.ground)]
        table = scan_focal(
            points,
            [],
            (self.image, self.ground),
            self.boxes,
            np.geomspace(400, 1600, 15),
            SIZE,
        )
        pick, _ = select_focal(table, self.boxes, SIZE, tolerance=0.5)
        self.assertIsNotNone(pick)
        error = np.abs(project(pick["A"], self.ground) - self.image).max()
        self.assertLess(error, 0.5)
        self.assertEqual(pick["behind_pct"], 0.0)
        self.assertGreater(pick["horizon_margin_px"], 10)
        self.assertLess(pick["size_spread"], 0.05)

    def test_quality_flags_horizon_inside_the_image(self):
        h = np.linalg.inv(self.a)
        # Put the vanishing line through the middle row of the car boxes.
        h[2] = [0, 1, -np.median(self.boxes.y2)]
        quality = size_quality(np.linalg.inv(h), self.boxes, SIZE)
        self.assertGreater(quality["behind_pct"], 0)
        self.assertLess(quality["horizon_margin_px"], 0)
        good = size_quality(self.a, self.boxes, SIZE)
        self.assertEqual(good["behind_pct"], 0)

    def test_approval_uses_review_rules(self):
        record = dict(
            method="homography",
            status="needs_review",
            units="m",
            image_size=list(SIZE),
            image_points=self.image.tolist(),
            ground_points=self.ground,
            A_ground_to_image=self.a.tolist(),
            H_image_to_ground=np.linalg.inv(self.a).tolist(),
            evidence="synthetic prior",
        )
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "registry.json"
            path.write_text(
                json.dumps(
                    dict(
                        schema_version=1,
                        sequences={
                            "S": dict(image_size=list(SIZE), methods={})
                        },
                        groups={},
                    )
                )
            )
            with self.assertRaises(ValueError):
                save_calibration(path, "S", record, reviewed=True)
            save_calibration(path, "S", record, reviewed=True, reviewer="me")
            camera = resolve_calibration(path, "S", "homography")
        self.assertEqual(camera["status"], "reviewed")


if __name__ == "__main__":
    unittest.main()
