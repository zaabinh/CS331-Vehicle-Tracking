# Tracking pipeline hiện tại

Xem [README](../../README.md), [usage ba tracker](../tracking/USAGE.md) và
[bản đồ file offline](../diagrams/pipeline_explorer.html). Mũi tên trong graph thể hiện import/caller;
không phải tất cả các nhánh đều bật trong cấu hình frozen.

```mermaid
flowchart TD
    detector[YOLO26-L E10 CSV + handoff]
    dataset[dataset_v1.1: INI / images / canonical / metadata]
    frozen[configs/frozen: 3 configs + policies + reviewed camera]
    demo[scripts/tracking/demo.py]
    notebook[04_multi_tracker_test.ipynb]
    detector --> demo
    dataset --> demo
    frozen --> demo
    detector --> notebook
    dataset --> notebook
    frozen --> notebook
    demo --> dsoc[run_tracking.py]
    demo --> bridge[run_ucmc_single_seq.py]
    notebook --> dsoc
    notebook --> bridge
    dsoc --> reader[src/datasets/sequence.py]
    reader --> cache[detection_cache.py + types.py]
    dsoc --> factory[factory.py]
    factory --> ds[deepsort_adapter.py / deep-sort-realtime]
    factory --> oc[ocsort_adapter.py / ocsort_metadata.py / pinned vendor]
    dsoc --> visual[export_mot.py / visualization.py]
    bridge --> geometry[detections.GroundMapper]
    bridge --> motion[gmc.py + lifecycle.py]
    bridge --> core[upstream tracker / Kalman]
    ucmc[tracking_pipeline.py] --> runner[runner.py]
    runner --> registry[calibration.py]
    registry --> geom[geometry.py / physical.py]
    runner --> geometry
    runner --> motion
    runner --> core
    runner --> trace[trace.py / stabilize.py optional]
    calibration[calibration notebook / propose_physical_homographies.py] --> review[review.py]
    review --> registry
    ucmc --> tuning[tuning.py]
    tuning --> runner
    visual --> pred[MOT TXT / track CSV / runtime provenance]
    bridge --> pred
    runner --> pred
    pred --> eval[src/evaluation: prepare + trackeval_adapter + evaluate]
    pred --> ceval[src/tracking/evaluation.py]
    dataset --> eval
    dataset --> ceval
    eval --> report[combined metrics / per-sequence metrics / FPS]
    ceval --> report
    report --> cases[src/analysis: ucmc_comparison / tracking_cases]
```

## Chức năng và điểm vào

| Nhóm | Files |
| --- | --- |
| Chạy và demo | `demo.py`, `run_tracking.py` (DS/OC), `run_ucmc_single_seq.py` (bridge test), `tracking_pipeline.py` (UCMC canonical) |
| Camera | `calibration.py` (registry/review), `geometry.py` (homography/KRT), `physical.py` (camera model), `review.py` (widget/click preview), `propose_physical_homographies.py` (proposal), `inspect_tracking_geometry.py` (QC) |
| Dữ liệu DS/OC | `src/datasets/sequence.py` (INI + full frames), `detection_cache.py` (strict CSV), `types.py` (bbox/detection/track contracts) |
| DS/OC runtime | `factory.py`, `deepsort_adapter.py`, `ocsort_adapter.py`, `ocsort_metadata.py`, `_vendor/ocsort` |
| UCMC runtime | `common.py`, `detections.py`, `runner.py`, `lifecycle.py`, `gmc.py`, `stabilize.py`, `trace.py` |
| Tuning | `tuning.py`; UCMC Tune-8 OFAT/combination/ablation → frozen → Holdout-4 confirmation; DS/OC giữ quy trình notebook của nhóm |
| Metric | `src/evaluation/{types,prepare,trackeval_adapter,evaluate}.py` và `src/tracking/evaluation.py`; ignore union helper trong `src/data/ignore_regions.py`; `subsets.py` phân nhóm thống kê |
| Export / analysis | `export_mot.py`, `visualization.py`, `src/analysis/tracking_cases.py`, `ucmc_comparison.py`, `detection_audit.py` |
| CLI hỗ trợ | `prepare_evaluation.py`, `evaluate_tracking.py`, `run_ucmc_comparison.py`, `audit_tracking_errors.py`, `audit_tracking_detections.py`, `export_tracking_bundle.py`, `verify_tracking_bundle.py`, `warm_tracking_cache.py`, `setup_ucmc.py`, `sync_colab_code.py` |

`run_ucmc_single_seq.py` được khôi phục cùng bản test để không âm thầm đổi implementation đã tạo kết quả.
`runner.py` vẫn là đường chạy canonical cho tuning/before-after; hai điểm vào dùng chung mapper,
upstream tracker, lifecycle và CMC. Bridge không hỗ trợ stabilization; frozen E10 tắt nhánh này.

Protocol cuối: single-class vehicle, chỉ annotated frames, ignore đối xứng GT/pred, CLEAR/Identity IoU 0.7;
HOTA có dải alpha riêng. Geometry/algorithm settings frozen và policy không được đổi khi chỉ render lại demo.
