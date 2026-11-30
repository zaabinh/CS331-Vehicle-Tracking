"""Exercise interrupted atomic report replacement without losing old results."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.tracking.common import write_json


class JsonWriteTests(unittest.TestCase):
    def test_temporary_permission_error_is_retried(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "run_manifest.json"
            write_json(path, {"status": "running"})
            replace = Path.replace
            attempts = []

            def locked_once(source, target):
                attempts.append(source)
                if len(attempts) == 1:
                    raise PermissionError(13, "Access is denied")
                return replace(source, target)

            with patch.object(Path, "replace", locked_once):
                write_json(path, {"status": "complete"})
            self.assertEqual(len(attempts), 2)
            self.assertEqual(json.loads(path.read_text()), {"status": "complete"})

    def test_persistent_lock_preserves_previous_report(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "run_manifest.json"
            write_json(path, {"status": "running"})
            with patch.object(
                Path, "replace", side_effect=PermissionError(13, "locked")
            ):
                with self.assertRaises(PermissionError):
                    write_json(path, {"status": "complete"})
            self.assertEqual(json.loads(path.read_text()), {"status": "running"})


if __name__ == "__main__":
    unittest.main()
