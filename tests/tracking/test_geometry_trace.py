"""Check projective diagnostics and non-invasive association observations."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.tracking.calibration import fit_homography
from src.tracking.detections import GroundMapper
from src.tracking.geometry import (
    horizon_distance,
    inspect_geometry,
    sensitivity,
)
from src.tracking.runner import _upstream
from src.tracking.common import UPSTREAM
from src.tracking.trace import capture_costs


class GeometryTests(unittest.TestCase):
    def setUp(self):
        self.record = fit_homography(
            [[0, 0], [200, 0], [200, 200], [0, 200]], 20, 20, [200, 200]
        )
        self.rows = np.array(
            [
                [1, 1, 20, 20, 20, 20, 0.9, 0, -1, -1],
                [2, 2, 40, 80, 20, 20, 0.9, 1, -1, -1],
            ]
        )

    def test_horizon_signed_distance_is_projective_scale_invariant(self):
        h = np.array([[1, 0, 0], [0, 1, 0], [0, 0.01, -1.0]])
        points = np.array([[40, 130], [60, 90], [10, 100]])
        expected = np.array([30.0, -10, 0])
        for scale in [1, -7, 1e-6]:
            np.testing.assert_allclose(
                horizon_distance(scale * h, points, [50, 150]), expected
            )

    def test_affine_and_empty_detections_have_explicit_missing_statistics(
        self,
    ):
        report, details = inspect_geometry(self.record, self.rows, trials=0)
        self.assertIsNone(report["min_horizon_distance_px"])
        self.assertEqual(report["opposite_side_count"], 0)
        self.assertFalse(report["warnings"])
        empty, details = inspect_geometry(self.record, np.empty((0, 10)))
        self.assertIsNone(empty["sigma_p95_m"])
        self.assertIn("no_detections", empty["warnings"])
        self.assertTrue(details.empty)

    def test_covariance_uses_exact_mapper_and_keeps_boundary_noise(self):
        row = self.rows[:1].copy()
        row[0, 3] = 180
        report, details = inspect_geometry(
            self.record, row, boundary_sigma=10, trials=0
        )
        covariance = GroundMapper(self.record["A_ground_to_image"]).mapto(
            row[0, 2:6], [200, 200], 10
        )[1]
        self.assertAlmostEqual(
            details.sigma_max_m.iloc[0],
            np.sqrt(np.linalg.eigvalsh(covariance)[-1]),
        )
        self.assertEqual(report["mapping_error_count"], 0)

    def test_exact_horizon_is_reported_without_clamping_or_dropping_rows(self):
        h = np.array([[1, 0, 0], [0, 1, 0], [0, 0.01, -1.0]])
        record = {
            **self.record,
            "A_ground_to_image": np.linalg.inv(h).tolist(),
            "H_image_to_ground": h.tolist(),
            "image_points": [[20, 120], [100, 120], [120, 190], [10, 190]],
        }
        report, details = inspect_geometry(record, self.rows, trials=0)
        self.assertEqual(len(details), 2)
        self.assertEqual(report["mapping_error_count"], 1)
        self.assertIn("projection_failure", report["warnings"])
        self.assertIn("opposite_horizon_side", report["warnings"])

    def test_monte_carlo_is_repeatable_and_zero_jitter_preserves_distances(
        self,
    ):
        feet = np.array([[30, 40], [50, 100]])
        zero = sensitivity(self.record, feet, trials=5, jitter_px=0)
        self.assertAlmostEqual(zero["mc_distance_ratio_p05"], 1)
        self.assertAlmostEqual(zero["mc_distance_ratio_p95"], 1)
        self.assertEqual(
            sensitivity(self.record, feet), sensitivity(self.record, feet)
        )

    def test_cli_freezes_camera_without_gt(self):
        from scripts.tracking.inspect_tracking_geometry import main
        from src.tracking.common import CLASS_NAMES
        from src.tracking.detections import SOURCE_COLUMNS

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            dataset, detections, cameras = [
                root / name for name in ["dataset", "detections", "cameras"]
            ]
            for folder in [dataset / "metadata", detections, cameras]:
                folder.mkdir(parents=True)
            pd.DataFrame(
                [
                    dict(
                        sequence="S1",
                        num_frames=2,
                        width=200,
                        height=200,
                        fps=25,
                        split="val",
                    )
                ]
            ).to_csv(dataset / "metadata/sequences.csv", index=False)
            pd.DataFrame(
                [[1, 0, 0.9, 20, 20, 40, 40]], columns=SOURCE_COLUMNS
            ).to_csv(detections / "S1.csv", index=False)
            (detections / "detection_handoff_config.json").write_text(
                json.dumps(
                    dict(
                        class_mapping={
                            str(k): v for k, v in CLASS_NAMES.items()
                        },
                        conf_threshold=0.05,
                    )
                )
            )
            registry = cameras / "registry.json"
            source = json.dumps(
                dict(
                    schema_version=1,
                    groups={},
                    sequences=dict(
                        S1=dict(
                            image_size=[200, 200],
                            methods=dict(homography=self.record),
                        )
                    ),
                )
            )
            registry.write_text(source)
            config = root / "config.yaml"
            config.write_text("conf: 0.05\nboundary_sigma: 0\n")
            output = root / "report"

            def inspect_and_edit(*args, **kwargs):
                registry.write_text(source + "\n")
                return inspect_geometry(*args, **kwargs)

            argv = [
                "inspect_tracking_geometry.py",
                "--dataset",
                str(dataset),
                "--detections",
                str(detections),
                "--calibration",
                str(registry),
                "--config",
                str(config),
                "--output",
                str(output),
                "--trials",
                "0",
            ]
            with patch("sys.argv", argv), patch(
                "scripts.tracking.inspect_tracking_geometry.inspect_geometry",
                side_effect=inspect_and_edit,
            ):
                self.assertEqual(main(), 0)
            result = json.loads((output / "geometry_report.json").read_text())
            self.assertFalse(result["uses_ground_truth"])
            self.assertTrue(result["live_registry_changed_during_inspection"])
            self.assertEqual(
                (output / "registry_snapshot.json").read_text(), source
            )
            self.assertEqual(result["sequences"][0]["review_status"], "draft")


class TraceTests(unittest.TestCase):
    def fixture(self):
        _, kalman = _upstream(UPSTREAM)
        track = kalman(np.zeros((2, 1)), np.eye(2), 10, 10, 15, 20, 20)
        tracker = SimpleNamespace(
            trackers=[track], a1=40, a2=20, high_score=0.6
        )
        detections = [
            SimpleNamespace(
                id=i, y=np.ones((2, 1)), R=np.eye(2), class_id=0, conf=0.9
            )
            for i in [1, 2]
        ]
        return track, tracker, detections

    def test_records_actual_cost_terms_and_duplicate_positions_without_id_loss(
        self,
    ):
        track, tracker, dets = self.fixture()
        rows = []
        expected = track.distance(dets[0].y, dets[0].R)
        with capture_costs(tracker, dets, rows, 9, None):
            for det in dets:
                self.assertEqual(track.distance(det.y, det.R), expected)
            track.detidx = 1
        self.assertEqual([r["det_id"] for r in rows], [1, 2])
        self.assertEqual([r["class_id"] for r in rows], [0, 0])
        self.assertEqual([r["assigned"] for r in rows], [False, True])
        for row in rows:
            self.assertAlmostEqual(
                row["mahalanobis"] + row["logdet_s"], row["cost"]
            )

    def test_restores_distance_when_update_raises(self):
        track, tracker, dets = self.fixture()
        original = track.distance
        with self.assertRaisesRegex(RuntimeError, "update failed"):
            with capture_costs(tracker, dets, [], 1, 0):
                raise RuntimeError("update failed")
        self.assertEqual(track.distance, original)

    def test_diagnostic_failure_preserves_original_return_and_low_stage_gate(
        self,
    ):
        track, tracker, dets = self.fixture()
        track.status = type(track.status).Confirmed
        dets[0].conf = 0.2
        track.distance = lambda y, covariance: 7.0
        track.kf.P[:] = 0
        dets[0].R[:] = 0
        rows = []
        with capture_costs(tracker, dets, rows, 1, None):
            self.assertEqual(track.distance(dets[0].y, dets[0].R), 7.0)
        self.assertEqual(rows[0]["stage"], "low")
        self.assertEqual(rows[0]["gate_limit"], 20)
        self.assertTrue(rows[0]["diagnostic_error"])

    def test_logdet_cost_changes_with_units_even_when_mahalanobis_does_not(
        self,
    ):
        track, tracker, dets = self.fixture()
        d = dets[0]
        cost = track.distance(d.y, d.R)
        scale = 1.7
        track.kf.x *= scale
        track.kf.P *= scale**2
        self.assertAlmostEqual(
            track.distance(d.y * scale, d.R * scale**2) - cost,
            4 * np.log(scale),
        )
