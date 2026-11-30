"""Test the diagnostic distinction between missing and rejected detections."""

import unittest

import pandas as pd

from src.analysis.tracking_cases import diagnose
from src.analysis.ucmc_comparison import fn_detection_context


class DetectionContextTest(unittest.TestCase):
    def test_exported_and_eligible_boxes_are_distinct(self):
        columns = ["frame_id", "track_id", "class_id", "x", "y", "w", "h"]
        gt = pd.DataFrame(
            [[1, i, 0, i * 30, 10, 20, 20] for i in range(3)], columns=columns
        )
        result = diagnose(
            gt,
            pd.DataFrame(columns=columns),
            [1],
            1,
            [],
            200,
            100,
            class_mode="class_agnostic",
        )
        detections = pd.DataFrame(
            [[1, 0, 10, 20, 30, 0.8], [1, 30, 10, 50, 30, 0.2]],
            columns=["frame_id", "x1", "y1", "x2", "y2", "confidence"],
        )
        context = fn_detection_context(result, detections, 0.4)
        self.assertEqual(
            context.category.tolist(),
            [
                "eligible_box_available",
                "only_below_confidence",
                "no_exported_box_iou_07",
            ],
        )


if __name__ == "__main__":
    unittest.main()
