"""Contracts that must survive recovery of the Colab DS/OC workflows."""

import hashlib
import json
from pathlib import Path

import pytest

from scripts.tracking.run_tracking import make_synthetic_sequence
from scripts.tracking.sync_colab_code import source_files, sync_once
from src.datasets import SequenceReader, load_sequence_config
from src.tracking.factory import create_tracker, load_tracker_spec

ROOT = Path(__file__).resolve().parents[2]


def test_sequence_keeps_empty_first_last_frames_and_class_zero(tmp_path):
    config_path = make_synthetic_sequence(tmp_path)
    config = load_sequence_config(config_path)
    config.detections_file.write_text(
        "frame_id,class_id,confidence,x1,y1,x2,y2\n3,0,0.8,20,20,40,40\n",
        encoding="utf-8",
    )
    frames = list(SequenceReader(config))
    assert [f for f, _, _ in frames] == list(range(1, 7))
    assert not frames[0][2] and not frames[-1][2]
    detection = frames[2][2][0]
    assert detection.class_id == 0 and detection.confidence == .8
    assert detection.bbox.x1 == 20 and detection.bbox.width == 20
    config.detections_file.write_text(
        "frame_id,class_id,confidence,x1,y1,x2,y2\n7,0,0.8,20,20,40,40\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="line 2: frame_id must be in 1..6"):
        SequenceReader(config)


def test_deepsort_adapter_preserves_observation_metadata_without_gpu():
    from types import SimpleNamespace
    import numpy as np
    from src.tracking.deepsort_adapter import DeepSortAdapter
    from src.tracking.types import BoundingBox, Detection

    class Backend:
        def update_tracks(self, detections, **kwargs):
            if not detections:
                return []
            box, score, label = detections[0]
            assert box == [20, 20, 20, 20] and label == 0
            return [SimpleNamespace(
                is_confirmed=lambda: True, time_since_update=0, track_id="1",
                to_ltrb=lambda **kwargs: [20, 20, 40, 40],
                get_det_conf=lambda: score, get_det_class=lambda: label,
            )]

    spec = load_tracker_spec(ROOT / "configs/deepsort.yaml")
    adapter = DeepSortAdapter(spec.config, backend_factory=lambda **kwargs: Backend())
    image = np.zeros((64, 64, 3), dtype=np.uint8)
    detection = Detection(1, BoundingBox(20, 20, 40, 40), .8, 0)
    track = adapter.update(1, image, [detection])[0]
    assert (track.track_id, track.class_id, track.confidence) == (1, 0, .8)
    assert adapter.update(2, image, []) == []


def test_real_ocsort_backend_and_lazy_deepsort_configuration(tmp_path):
    config_path = make_synthetic_sequence(tmp_path)
    config = load_sequence_config(config_path)
    tracker = create_tracker(load_tracker_spec(ROOT / "configs/ocsort.yaml"))
    outputs = [tracker.update(f, image, dets) for f, image, dets in SequenceReader(config)]
    assert outputs[0][0].track_id == outputs[1][0].track_id
    assert outputs[3] == []
    ds = load_tracker_spec(ROOT / "configs/frozen/deepsort/deepsort_frozen_for_test.yaml")
    assert ds.algorithm == "DeepSORT" and ds.config.max_age == 30


def test_frozen_checksums_and_vendor_are_unmodified():
    for folder in (ROOT / "configs/frozen").iterdir():
        for line in (folder / "SHA256SUMS.txt").read_text().splitlines():
            digest, name = line.split(maxsplit=1)
            assert hashlib.sha256((folder / name.lstrip("*")).read_bytes()).hexdigest() == digest
    vendor = ROOT / "src/tracking/_vendor/ocsort"
    manifest = json.loads((vendor / "UPSTREAM.json").read_text())
    for name, entry in manifest["files"].items():
        assert hashlib.sha256((vendor / name).read_bytes()).hexdigest() == entry["sha256"]
    camera = ROOT / "configs/frozen/ucmc/registry_reviewed_h100_4f0dde18.json"
    assert hashlib.sha256(camera.read_bytes()).hexdigest().startswith("4f0dde18")


def test_source_sync_excludes_data_and_only_removes_owned_files(tmp_path):
    source, destination = tmp_path / "source", tmp_path / "destination"
    for name in ("scripts/tracking/run_tracking.py", "configs/deepsort.yaml", "requirements.txt", "src/x.py"):
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("original", encoding="utf-8")
    (source / "data").mkdir()
    (source / "data/private.csv").write_text("private")
    (source / "outputs").mkdir()
    (source / "outputs/results.json").write_text("private")
    sync_once(source, destination)
    assert not (destination / "data").exists() and not (destination / "outputs").exists()
    (destination / "user_note.txt").write_text("preserve")
    (source / "src/x.py").unlink()
    _, removed, _ = sync_once(source, destination)
    assert removed == 1 and (destination / "user_note.txt").read_text() == "preserve"
    (destination / "requirements.txt").write_text("tampered")
    with pytest.raises(ValueError, match="incomplete|outdated"):
        sync_once(destination, tmp_path / "snapshot", snapshot=True)


def test_all_notebooks_compile_and_relocated_scripts_exist():
    from IPython.core.inputtransformer2 import TransformerManager
    import nbformat

    transform = TransformerManager()
    for path in (ROOT / "notebooks").rglob("*.ipynb"):
        notebook = nbformat.read(path, as_version=4)
        nbformat.validate(notebook)
        for index, cell in enumerate(notebook.cells):
            if cell.cell_type == "code":
                compile(transform.transform_cell(cell.source), f"{path.name}:{index}", "exec")
                assert not cell.outputs
                for old in ("scripts/run_tracking.py", "scripts/sync_colab_code.py", "scripts/rebase_dataset.py"):
                    assert old not in cell.source, (path, old)
    for name in source_files(ROOT):
        assert not name.startswith(("data/", "outputs/", "weights/"))
