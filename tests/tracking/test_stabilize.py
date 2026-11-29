"""Drift compensation: registration accuracy, fallback, cache and config."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
import pandas as pd

from src.tracking.calibration import fit_homography
from src.tracking.common import CLASS_NAMES, resolve_config
from src.tracking.detections import GroundMapper, SOURCE_COLUMNS
from src.tracking.runner import run_tracking
from src.tracking.stabilize import (
    PARAMETERS,
    estimate_stabilization,
    frame_mapper,
    load_or_estimate_stabilization,
    reference_of,
)

SIZE = (320, 240)
FAST = dict(PARAMETERS, keyframe_interval=5)
GRID = np.array(
    [[u, v] for u in (20, 160, 300) for v in (20, 120, 220)], np.float64
)


def texture(seed=0):
    noise = np.random.default_rng(seed).integers(0, 256, SIZE[::-1])
    return cv2.GaussianBlur(noise.astype(np.uint8), (0, 0), 1.5)


def drift(t):
    """Frame-t to reference map: slow pan plus a little roll."""
    angle = np.deg2rad(0.05 * t)
    c, s = np.cos(angle), np.sin(angle)
    return np.array([[c, -s, 0.8 * t], [s, c, 0.5 * t], [0, 0, 1.0]])


def frames(count, blank=()):
    reference = texture()
    return reference, {
        t: (
            np.zeros_like(reference)
            if t in blank
            else cv2.warpPerspective(
                reference,
                drift(t),
                SIZE,
                flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                borderMode=cv2.BORDER_REFLECT,
            )
        )
        for t in range(1, count + 1)
    }


def error(estimated, t):
    mapped = cv2.perspectiveTransform(GRID[:, None], estimated)[:, 0]
    truth = cv2.perspectiveTransform(GRID[:, None], drift(t))[:, 0]
    return np.linalg.norm(mapped - truth, axis=1).max()


def exact_cmc(count):
    transforms = np.zeros((count + 1, 2, 3))
    transforms[:, :, :2] = np.eye(2)
    for t in range(2, count + 1):
        transforms[t] = (np.linalg.inv(drift(t)) @ drift(t - 1))[:2]
    return transforms


def identity_cmc(count):
    transforms = np.zeros((count + 1, 2, 3))
    transforms[:, :, :2] = np.eye(2)
    return transforms


class StabilizeTests(unittest.TestCase):
    def estimate(self, images, transforms, reference, anchor=None):
        return estimate_stabilization(
            images.__getitem__,
            lambda f: [],
            transforms,
            len(images),
            reference,
            [],
            anchor,
            FAST,
        )

    def test_keyframes_recover_known_drift_despite_biased_cmc(self):
        reference, images = frames(21)
        matrices, quality, failures = self.estimate(
            images, identity_cmc(21), reference
        )
        self.assertEqual(failures, [])
        keyframes = np.flatnonzero(quality["method"] == 1)
        self.assertEqual(keyframes.tolist(), [1, 6, 11, 16, 21])
        for t in keyframes:
            self.assertLess(error(matrices[t], t), 0.3)
        # Without CMC motion, error is bounded by one interval's drift.
        self.assertLess(max(error(matrices[t], t) for t in images), 4.5)

    def test_exact_cmc_between_keyframes_keeps_all_frames_registered(self):
        reference, images = frames(21)
        matrices, quality, _ = self.estimate(images, exact_cmc(21), reference)
        self.assertTrue((quality["method"][2:6] == 2).all())
        self.assertLess(max(error(matrices[t], t) for t in images), 0.3)

    def test_reference_frame_anchor_is_identity(self):
        reference, images = frames(11)
        images[3] = reference
        matrices, quality, _ = self.estimate(
            images, exact_cmc(11), reference, anchor=3
        )
        np.testing.assert_array_equal(matrices[3], np.eye(3))
        self.assertEqual(quality["method"][3], 0)
        self.assertEqual(np.flatnonzero(quality["method"] == 1).tolist(), [8])

    def test_failed_keyframe_holds_until_the_next_accepted_one(self):
        reference, images = frames(16, blank={6})
        matrices, quality, failures = self.estimate(
            images, exact_cmc(16), reference
        )
        self.assertEqual(
            failures, [dict(frame_id=6, reason="insufficient_features")]
        )
        self.assertEqual(quality["method"][6], 3)
        self.assertTrue((quality["method"][7:11] == 4).all())
        for t in range(6, 11):
            np.testing.assert_array_equal(matrices[t], matrices[5])
        self.assertEqual(quality["method"][11], 1)
        self.assertLess(error(matrices[11], 11), 0.3)
        self.assertLess(error(matrices[12], 12), 0.3)

    def test_no_registrable_keyframe_without_anchor_raises(self):
        reference, images = frames(6, blank=set(range(1, 7)))
        with self.assertRaisesRegex(ValueError, "No keyframe"):
            self.estimate(images, identity_cmc(6), reference)

    def test_identity_frame_mapper_matches_static_mapper(self):
        record = fit_homography(
            [[100, 60], [220, 60], [300, 230], [20, 230]], 3.5, 12, SIZE
        )
        a, marks = record["A_ground_to_image"], record["image_points"]
        static = GroundMapper(a, marks)
        same = frame_mapper(a, marks, np.eye(3))
        moved = frame_mapper(a, marks, drift(10))
        box = [140, 150, 40, 30]
        for margin in (0.0, 30.0):
            np.testing.assert_allclose(
                static.mapto(box, SIZE, 10, margin)[0],
                same.mapto(box, SIZE, 10, margin)[0],
            )
        # A foot in frame t lands where its reference-image pixel lands.
        foot = np.array([[[160.0, 180.0]]])
        in_reference = cv2.perspectiveTransform(foot, drift(10))[0, 0]
        np.testing.assert_allclose(
            moved.uv2xy(foot[0, 0], np.eye(2))[0],
            static.uv2xy(in_reference, np.eye(2))[0],
        )

    def test_group_calibration_uses_the_group_reference_sequence(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "registry.json"
            path.write_text(
                json.dumps(
                    dict(
                        schema_version=1,
                        groups=dict(g=dict(reference_sequence="S0")),
                    )
                )
            )
            camera = dict(calibration_source="group:g", source_frame=7)
            self.assertEqual(reference_of(path, "S1", camera), ("S0", 7))
            self.assertEqual(reference_of(path, "S1", {}), ("S1", 1))


class StabilizeCacheTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        reference, images = frames(6)
        self.images = {}
        for t, image in images.items():
            self.images[t] = self.root / f"{t:06d}.png"
            cv2.imwrite(str(self.images[t]), image)
        self.reference = self.root / "reference.png"
        cv2.imwrite(str(self.reference), reference)

    def load(self, cache="cache", reference_sha256=None):
        return load_or_estimate_stabilization(
            "S1",
            self.images,
            {},
            6,
            self.root / cache,
            "detections",
            identity_cmc(6),
            self.reference,
            [],
            None,
            reference_sha256,
        )

    def test_cache_is_reused_and_invalidated_by_image_changes(self):
        first, manifest = self.load()
        self.assertEqual(manifest["keyframes_accepted"], 1)
        with patch(
            "src.tracking.stabilize.estimate_stabilization",
            side_effect=AssertionError("cache not reused"),
        ):
            again, _ = self.load()
        np.testing.assert_array_equal(first, again)
        cv2.imwrite(str(self.images[4]), np.zeros(SIZE[::-1], np.uint8))
        _, changed = self.load()
        self.assertNotEqual(
            manifest["images_sha256"], changed["images_sha256"]
        )
        self.assertEqual(len(list((self.root / "cache").glob("*.npz"))), 2)

    def test_invalid_cache_or_reference_is_an_error(self):
        self.load()
        path = next((self.root / "cache").glob("*.npz"))
        np.savez_compressed(path, homographies=np.zeros((3, 3, 3)))
        with self.assertRaisesRegex(ValueError, "invalid stabilization"):
            self.load()
        with self.assertRaisesRegex(ValueError, "reference image differs"):
            self.load("other", reference_sha256="0" * 64)


class StabilizeConfigTests(unittest.TestCase):
    def test_default_off_and_validation(self):
        self.assertFalse(resolve_config()["stabilize"])
        self.assertTrue(resolve_config({"stabilize": True})["stabilize"])
        with self.assertRaisesRegex(ValueError, "cmc"):
            resolve_config({"stabilize": True, "cmc": True})
        with self.assertRaisesRegex(ValueError, "boolean"):
            resolve_config({"stabilize": 1})


class StabilizeRunnerTests(unittest.TestCase):
    def test_unregistrable_frames_reproduce_static_tracks(self):
        from tests.tracking.test_pipeline import TrackingTests

        case = TrackingTests("test_runner_complete_timeline_hp_and_resume")
        case.setUp()
        self.addCleanup(case.doCleanups)
        registry = case.camera()
        pd.DataFrame(
            [[f, 0, 0.9, 20 + 2 * f, 20, 40 + 2 * f, 40] for f in range(1, 7)],
            columns=SOURCE_COLUMNS,
        ).to_csv(case.det / "S1.csv", index=False)
        (case.det / "detection_handoff_config.json").write_text(
            json.dumps(
                dict(
                    conf_threshold=0.05,
                    class_mapping={str(k): v for k, v in CLASS_NAMES.items()},
                )
            )
        )
        runs = {}
        for name, config in (("static", {}), ("stable", {"stabilize": True})):
            runs[name] = case.root / name
            run_tracking(
                case.dataset,
                case.det,
                registry,
                runs[name],
                config,
                sequences=["S1"],
            )
        # Identity CMC on flat frames and no keyframe in 6 frames: M = I.
        self.assertEqual(
            (runs["static"] / "tracks/S1.csv").read_bytes(),
            (runs["stable"] / "tracks/S1.csv").read_bytes(),
        )
        report = json.loads(
            (runs["stable"] / "sequence_reports/S1_stabilize.json").read_text()
        )
        self.assertEqual(report["keyframes_accepted"], 0)


if __name__ == "__main__":
    unittest.main()
