# UCMCTrack: sử dụng và tái lập E10

## Chạy bản đã khóa

Dùng [demo chung](../tracking/USAGE.md) hoặc `04_multi_tracker_test.ipynb` để chạy ba tracker.
Các tham số UCMC E10 nằm tại `configs/frozen/ucmc/ucmctrack_frozen_for_test.yaml`.
Registry reviewed SHA256 bắt đầu `4f0dde18` có đủ 100 sequence.
Không mặc định 24 địa điểm tương ứng chính xác 24 geometry.

Tái lập UCMC gốc và sau tune bằng evaluator canonical:

```bash
python scripts/tracking/run_ucmc_comparison.py --stage all --variant both --dataset outputs/ua_detrac/dataset_v1.1 --detections outputs/detections_E10-yolo26l-full-masked-rfs_best_nmsTrue
```

Lệnh đọc `configs/frozen/ucmc/selection.json`, kiểm tra checksum camera/detector,
chạy đủ 40 test sequences rồi đánh giá/so sánh/analysis.
`--variant before --stage run` chỉ chạy bản gốc; `--stage evaluate` chỉ chấm prediction đã lưu.
Resume chỉ hợp lệ khi provenance khớp. Code/input thay đổi cần output mới qua
`--before`, `--after`, `--output`; không trộn với output cũ.

Notebook `04_ucmc_before_after_test.ipynb` gọi cùng CLI.
`03_tracking_case_analysis.ipynb` đọc kết quả đã lưu. Metric trong final report thuộc lần chạy trước,
không coi dọn code là lượt đo cải thiện mới.

## Calibration, smoke và tuning

- `00_camera_calibration.ipynb`: click 4 điểm, nhập kích thước/nguồn prior, xem lưới/horizon/contact
  ở nhiều frame rồi review. Không tự duyệt nghiệm camera.
- `01_ucmc_smoke_and_evaluation.ipynb`: tracking đủ sequence qua cả đoạn thiếu XML.
- `02_ucmc_validation_and_tuning.ipynb`: chỉ tune val, tối đa 25 slot theo
  [E10 protocol](TRACKING_VAL_TUNING_PROTOCOL.md), resume bằng checksum.
- `tracking_pipeline.py`: CLI camera/status/adapt/run/evaluate/smoke/tune/confirm-val; dùng `--help`.
- `run_ucmc_single_seq.py`: bridge đã dùng trong notebook test, xuất report + MOT TXT + class-aware CSV.

## Các module quan trọng trong src/tracking

| Module | Chức năng |
| --- | --- |
| `calibration.py`, `geometry.py`, `physical.py` | Registry/review, homography/KRT, projection và road plane |
| `review.py` | Chọn điểm, preview và lưu review cùng hash |
| `detections.py` | CSV validation; đáy giữa bbox → mặt đất; Jacobian/covariance |
| `runner.py` | Full timeline, class voting, HP, interpolation, provenance |
| `lifecycle.py` | Sửa expiry của track mất detection khi bật `fix_coasting` |
| `gmc.py` | Flow/RANSAC affine previous→current, mask xe, identity fallback, cache |
| `stabilize.py` | Nhánh drift compensation; E10 frozen tắt |
| `trace.py` | Quan sát cost/assignment, không đổi matching |
| `tuning.py` | OFAT/combination/ablation/confirmation và chống trộn cache |
| `evaluation.py`, `subsets.py` | Canonical TrackEval adapter, frame map và subset aggregation |
| `common.py` | Config validation, hashes, timeline, atomic JSON retry trên Windows |

Xem [UCMC patches](../UCMC_LOCAL_PATCHES.md) cho sửa upstream.
Muốn thử camera/siêu tham số khác phải tạo input/config mới; không ghi đè bản frozen để render demo.
