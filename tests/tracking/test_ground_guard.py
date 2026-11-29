"""Horizon guard in GroundMapper: off by default, finite and road-side when on."""

import unittest

import numpy as np

from src.tracking.calibration import fit_homography
from src.tracking.common import resolve_config
from src.tracking.detections import GroundMapper

# A small far quad: its horizon cuts the image near v = 100.
RECORD = fit_homography(
    [[430, 200], [530, 200], [560, 300], [400, 300]], 3.5, 12.0, [960, 540]
)
A = np.asarray(RECORD["A_ground_to_image"])
MARKS = RECORD["image_points"]


def foot_box(u, v, h=40.0):
    return [u - 20, v - h, 40.0, h]


class GroundGuardTests(unittest.TestCase):
    def test_horizon_is_inside_this_image(self):
        mapper = GroundMapper(A, MARKS)
        self.assertLess(mapper.horizon_distance(480, 0), 0)
        self.assertGreater(mapper.horizon_distance(480, 539), 0)

    def test_margin_zero_keeps_upstream_mapping(self):
        mapper = GroundMapper(A, MARKS)
        box = foot_box(480, 250)
        y0, r0 = mapper.mapto(box, (960, 540), 10.0)
        y1, r1 = mapper.mapto(box, (960, 540), 10.0, 0.0)
        self.assertTrue(np.array_equal(y0, y1) and np.array_equal(r0, r1))

    def test_far_side_foot_is_moved_to_margin_and_inflated(self):
        mapper = GroundMapper(A, MARKS)
        u, v = 480.0, 20.0
        self.assertLess(mapper.horizon_distance(u, v), 0)
        raw, _ = mapper.mapto(foot_box(u, v))  # flipped, behind the camera
        guarded, covariance = mapper.mapto(foot_box(u, v), horizon_margin=30)
        self.assertTrue(np.isfinite(guarded).all())
        self.assertTrue(np.isfinite(covariance).all())
        self.assertFalse(np.allclose(raw, guarded))
        moved = self._margin_point(mapper, u)
        self.assertAlmostEqual(mapper.horizon_distance(*moved), 30.0)
        # The moved foot projects on the reviewed patch's side of the camera.
        w_moved = (mapper.H @ [*moved, 1.0])[2]
        w_patch = (mapper.H @ [*np.mean(MARKS, axis=0), 1.0])[2]
        self.assertGreater(w_moved * w_patch, 0)
        expected, _ = mapper.uv2xy(moved, np.eye(2))
        self.assertTrue(np.allclose(guarded, expected))
        # Extra variance lies along the horizon normal only.
        base = np.diag([2.0**2, 2.0**2])
        shift = 30 - mapper.horizon_distance(u, v)
        normal = mapper.horizon[:2]
        _, plain = mapper.uv2xy(moved, base)
        self.assertTrue(
            np.allclose(
                covariance,
                mapper.uv2xy(
                    moved, base + shift**2 * np.outer(normal, normal)
                )[1],
            )
        )
        self.assertGreater(np.trace(covariance), np.trace(plain))

    def test_points_beyond_margin_are_unchanged(self):
        mapper = GroundMapper(A, MARKS)
        box = foot_box(480, 400)
        self.assertGreater(mapper.horizon_distance(480, 400), 30)
        a = mapper.mapto(box, horizon_margin=30)
        b = mapper.mapto(box)
        self.assertTrue(
            np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1])
        )

    def test_side_is_invariant_to_homography_sign(self):
        u, v = 480.0, 20.0
        a = GroundMapper(A, MARKS).mapto(foot_box(u, v), horizon_margin=30)
        b = GroundMapper(-A, MARKS).mapto(foot_box(u, v), horizon_margin=30)
        c = GroundMapper(A).mapto(foot_box(u, v), horizon_margin=30)
        for other in (b, c):
            self.assertTrue(np.allclose(a[0], other[0]))
            self.assertTrue(np.allclose(a[1], other[1]))

    def test_affine_map_has_no_horizon(self):
        mapper = GroundMapper(np.diag([10.0, 10.0, 1.0]))
        self.assertEqual(mapper.horizon_distance(0, 0), np.inf)
        a = mapper.mapto(foot_box(100, 100), horizon_margin=30)
        b = mapper.mapto(foot_box(100, 100))
        self.assertTrue(np.array_equal(a[0], b[0]))

    def test_config_validation(self):
        self.assertEqual(resolve_config()["horizon_margin_px"], 0.0)
        with self.assertRaises(ValueError):
            resolve_config({"horizon_margin_px": -1.0})
        mapper, box = GroundMapper(A), foot_box(1, 1)
        with self.assertRaises(ValueError):
            mapper.mapto(box, horizon_margin=float("inf"))

    @staticmethod
    def _margin_point(mapper, u):
        # Foot moved along the unit normal from (u, 20) to distance 30.
        d = mapper.horizon_distance(u, 20.0)
        return np.array([u, 20.0]) + (30 - d) * mapper.horizon[:2]


if __name__ == "__main__":
    unittest.main()
