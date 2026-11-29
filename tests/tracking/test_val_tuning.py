"""Keep selection on Tune-8 and freeze it before Hold-out-4 evaluation."""

import json
import logging
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from PIL import Image

from scripts.tracking.tracking_pipeline import ProgressHandler, main
from src.tracking.calibration import (
    fit_homography,
    prepare_registry,
    save_calibration,
)
from src.tracking.common import CLASS_NAMES, fingerprint
from src.tracking.detections import SOURCE_COLUMNS
from src.tracking.evaluation import GT_COLUMNS
from src.tracking.tuning import (
    HOLDOUT_SEQUENCES,
    TUNE_SEQUENCES,
    _trial,
    confirm_validation,
    tune,
    validation_groups,
)


class ValidationTuningTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.dataset = self.root / "dataset"
        self.det = self.root / "detections"
        self.output = self.root / "tuning"
        (self.dataset / "metadata").mkdir(parents=True)
        self.det.mkdir()
        names = TUNE_SEQUENCES + HOLDOUT_SEQUENCES
        pd.DataFrame(
            [dict(sequence=s, split="val") for s in names]
            + [dict(sequence="TRAIN", split="train")]
        ).to_csv(self.dataset / "metadata/sequences.csv", index=False)
        (self.dataset / "metadata/manifest.json").write_text(
            json.dumps({"splits": {"val": names}})
        )
        for name in [
            "detection_handoff_config.json",
            *[f"{s}.csv" for s in names],
        ]:
            (self.det / name).write_text("{}")
        self.calibration = self.root / "camera.json"
        self.calibration.write_text("{}")
        self.calls = []

    def trial(self, *args, **kwargs):
        config, selected, role = args[4], args[6], args[9]
        if set(selected) == set(HOLDOUT_SEQUENCES):
            self.assertTrue(
                (self.output / "frozen_for_test/selection.json").is_file()
            )
        else:
            self.assertEqual(set(selected), set(TUNE_SEQUENCES))
        self.assertTrue(kwargs["fix_coasting"])
        self.calls.append((role, selected))
        return dict(
            config_id=fingerprint(config),
            role=role,
            config=config,
            run_dir="synthetic",
            HOTA=50 + config["conf"],
            IDF1=60,
            MOTA=40,
            AssA=50,
            DetA=50,
            IDS=1,
            FP=1,
            FN=1,
            Frag=1,
            runtime_seconds=1,
        )

    def patches(self):
        return (
            patch("src.tracking.tuning._preflight", return_value={}),
            patch(
                "src.tracking.tuning.evaluation_fingerprint",
                return_value="metrics",
            ),
            patch("src.tracking.tuning._trial", side_effect=self.trial),
        )

    def test_select_then_freeze_then_confirm_without_reselection(self):
        cameras, metrics, trials = self.patches()
        with cameras, metrics, trials:
            result = tune(
                self.dataset, self.det, self.calibration, self.output
            )
            self.assertEqual(len(self.calls), 15)
            chosen = result["best"]["config"]
            confirmation = confirm_validation(
                self.dataset, self.det, self.calibration, self.output
            )
            self.assertEqual(len(self.calls), 17)
            self.assertFalse(confirmation["selection_changed"])
            selection = json.loads(
                (self.output / "frozen_for_test/selection.json").read_text()
            )
            self.assertEqual(selection["config"], chosen)
            self.assertFalse(selection["test_executed_by_this_experiment"])
            # Re-running the notebook cannot re-rank an already-frozen winner.
            tune(self.dataset, self.det, self.calibration, self.output)
            self.assertEqual(len(self.calls), 17)
            (self.det / f"{TUNE_SEQUENCES[0]}.csv").write_text("changed")
            with self.assertRaisesRegex(
                ValueError, "Frozen experiment changed"
            ):
                tune(self.dataset, self.det, self.calibration, self.output)

    def test_partial_search_cannot_confirm_and_wrong_split_is_rejected(self):
        cameras, metrics, trials = self.patches()
        with cameras, metrics, trials:
            tune(
                self.dataset,
                self.det,
                self.calibration,
                self.output,
                max_trials=1,
            )
            with self.assertRaisesRegex(ValueError, "all 15"):
                confirm_validation(
                    self.dataset, self.det, self.calibration, self.output
                )
        manifest = self.dataset / "metadata/manifest.json"
        manifest.write_text(json.dumps({"splits": {"val": TUNE_SEQUENCES}}))
        with self.assertRaisesRegex(ValueError, "manifest"):
            validation_groups(self.dataset)

    def test_trial_forwards_lifecycle_fix_to_real_runner_interface(self):
        scores = {
            k: 1
            for k in [
                "HOTA",
                "IDF1",
                "MOTA",
                "AssA",
                "DetA",
                "IDS",
                "FP",
                "FN",
                "Frag",
            ]
        }
        with patch(
            "src.tracking.tuning.run_tracking",
            return_value={"runtime_seconds": 1},
        ) as runner, patch(
            "src.tracking.tuning.evaluate_run", return_value=scores
        ):
            _trial(
                self.dataset,
                self.det,
                self.calibration,
                self.output,
                {},
                "homography",
                TUNE_SEQUENCES,
                None,
                True,
                "baseline",
                fix_coasting=True,
            )
        self.assertTrue(runner.call_args.kwargs["fix_coasting"])

    def test_cli_rejects_train_selection(self):
        with patch(
            "sys.argv",
            [
                "tracking_pipeline.py",
                "tune",
                "--dataset",
                str(self.dataset),
                "--split",
                "train",
                "--output",
                str(self.output),
            ],
        ), self.assertRaises(SystemExit) as error:
            main()
        self.assertEqual(error.exception.code, 2)
        self.assertFalse(self.output.exists())

    def test_progress_uses_injected_bar_and_resets_between_phases(self):
        from unittest.mock import Mock

        bars = []

        def factory(**kwargs):
            bar = Mock(n=0, total=kwargs["total"])
            bars.append(bar)
            return bar

        handler = ProgressHandler(tqdm_class=factory, position=1)
        for message in [
            "Tracking A (1/8)",
            "A frame 250/250",
            "Evaluating A (1/4)",
        ]:
            handler.emit(logging.makeLogRecord({"msg": message}))
        self.assertEqual([bar.total for bar in bars], [8, 250, 4])
        self.assertEqual(bars[0].n, 1)
        bars[0].close.assert_called_once()
        bars[1].close.assert_called_once()
        handler.close()

    def test_real_baseline_runs_only_tune8_and_resumes(self):
        names = TUNE_SEQUENCES + HOLDOUT_SEQUENCES
        rows = [
            dict(
                sequence=s,
                split="val",
                num_frames=6,
                width=200,
                height=100,
                fps=25,
            )
            for s in names
        ]
        pd.DataFrame(rows).to_csv(
            self.dataset / "metadata/sequences.csv", index=False
        )
        annotated, gt = [], []
        for sequence in names:
            folder = self.dataset / "tracking" / sequence / "img1"
            folder.mkdir(parents=True)
            for frame in range(1, 7):
                Image.new("RGB", (200, 100), "gray").save(
                    folder / f"{frame:06d}.jpg"
                )
                annotated.append(dict(sequence=sequence, frame_id=frame))
                gt.append(
                    dict(
                        sequence=sequence,
                        frame_id=frame,
                        track_id=1,
                        class_id=0,
                        x=20,
                        y=20,
                        w=20,
                        h=20,
                    )
                )
            pd.DataFrame(
                [[f, 0, 0.9, 20, 20, 40, 40] for f in range(1, 7)],
                columns=SOURCE_COLUMNS,
            ).to_csv(self.det / f"{sequence}.csv", index=False)
        pd.DataFrame(annotated).to_csv(
            self.dataset / "metadata/annotated_frames.csv", index=False
        )
        (self.dataset / "canonical").mkdir()
        pd.DataFrame(gt, columns=GT_COLUMNS).to_csv(
            self.dataset / "canonical/annotations.csv", index=False
        )
        pd.DataFrame(columns=["sequence", "x", "y", "w", "h"]).to_csv(
            self.dataset / "canonical/ignored_regions.csv", index=False
        )
        (self.det / "detection_handoff_config.json").write_text(
            json.dumps(
                dict(
                    conf_threshold=0.05,
                    class_mapping={str(k): v for k, v in CLASS_NAMES.items()},
                )
            )
        )
        prepare_registry(self.dataset, self.root / "cameras")
        registry = self.root / "cameras/registry.json"
        record = fit_homography(
            [[0, 0], [200, 0], [200, 100], [0, 100]], 20, 10, [200, 100]
        )
        record["evidence"] = "Synthetic known rectangle"
        for sequence in names:
            save_calibration(
                registry, sequence, record, True, "Synthetic test"
            )
        result = tune(
            self.dataset,
            self.det,
            registry,
            self.output,
            max_trials=1,
            config={"cmc": False, "hp": True},
        )
        run = Path(result["best"]["run_dir"])
        self.assertEqual(
            {p.stem for p in (run / "tracks").glob("*.csv")},
            set(TUNE_SEQUENCES),
        )
        self.assertGreater(result["best"]["HOTA"], 99)
        checksum = (run / "tracks" / f"{TUNE_SEQUENCES[0]}.csv").read_bytes()
        tune(
            self.dataset,
            self.det,
            registry,
            self.output,
            max_trials=1,
            config={"cmc": False, "hp": True},
        )
        self.assertEqual(
            checksum,
            (run / "tracks" / f"{TUNE_SEQUENCES[0]}.csv").read_bytes(),
        )


if __name__ == "__main__":
    unittest.main()
