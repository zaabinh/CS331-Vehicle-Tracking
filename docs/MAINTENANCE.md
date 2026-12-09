# Dọn dẹp và đồng bộ code — 2026-12-09

## Nguồn code

- Giữ source UCMC và các thay đổi local đang có trước đợt dọn dẹp.
- DeepSORT/OC-SORT, sequence reader, evaluator và vendor OC-SORT được khôi phục từ
  `code_used.zip` của `test_eval_run_02_e10_v2` trên Drive, file ID
  `1wKXOLm7ecG0yUaWQNSs3PXZQaIAUUyN-`.
- Detector notebook và bản test notebook mới nhất lấy từ cùng Drive dự án.
- `configs/frozen/{deepsort,ocsort,ucmc}` giữ nguyên bytes của YAML/JSON/policy/checksum
  bàn giao trong `frozen_configs_used`. Camera UCMC giữ registry reviewed SHA256 bắt đầu `4f0dde18`.
- OC-SORT giữ code và license upstream commit `8462e7e729a93ccd3bd995c0a79a890336cb3a0b`.
  Metadata trace của project không thay thuật toán association/Kalman upstream.

## Thay đổi cấu trúc

- `scripts/data`: inspect/prepare/subset/package dataset.
- `scripts/tracking`: calibration, demo, chạy tracker, tuning/evaluation và export.
- `src/datasets`: đọc INI, ảnh và detection CSV; `src/evaluation`: adapter metric của nhánh DS/OC.
- `notebooks/data`, `notebooks/detection`, `notebooks/tracking`: phân theo công việc.
- Các notebook bỏ output nhúng; báo cáo kết quả và artifacts gốc vẫn được giữ riêng.
- `aggregate_saved` chuyển từ CLI cũ sang `src/tracking/evaluation.py` để analysis không import script.
- Gộp fixture synthetic của smoke DeepSORT vào runner chung; không tạo thêm smoke CLI.

## Phần đã bỏ

Các script V2/V3/E17/E18 đã được thay bởi E10 và registry reviewed: `revalidate_tracking`,
`refine_tracking`, `finalize_reviewed_tracking`, `compare_tracking_cmc`,
`prepare_test_cameras`, `prepare_tracking_cmc_cache`, `propose_camera_homographies`,
`export_weather_demos`, `package_tracking_delivery`, `package_validation`, `analyze_tracking_test`, `run_tracking_test`.
Ba test chỉ kiểm tra các script lịch sử tương ứng cũng được bỏ.
Các config camera draft/winner cũ không còn caller được bỏ sau khi kiểm tra references.
Không xóa thuật toán core, kiểm tra dữ liệu, calibration reviewed, final reports, raw hoặc predictions.

Bản sao trước chỉnh sửa nằm local tại `outputs/maintenance/repo_sync_20261209/before_cleanup.zip`.
Bản này không upload vì chứa notebook outputs cũ và chỉ phục vụ phục hồi local.
Graphify dùng để kiểm tra quan hệ code/tài liệu; kết luận xóa còn dựa trên caller search và tests.

## Giới hạn kiểm chứng

Đợt này kiểm tra source, notebook syntax, import/CLI, CSV contracts, checksum, synthetic tracking
và regression tests. Không train detector, không tune lại hoặc đánh giá lại 40 test sequences.
Kết quả số trong final report vẫn thuộc lần chạy đã lưu, không phải phép đo mới sau refactor.

## Validation receipt

96 existing regression tests passed, plus 6 restored-workflow tests passed after correcting an expected error-message assertion. All notebook code cells compile with IPython transformation; frozen/vendor SHA256 match. Real OC-SORT synthetic CLI passed on 6 frames. DeepSORT observation contract used a fake backend because PyTorch/ReID is not installed in the local tracking environment. No model training, tuning, full test tracking or Colab GPU execution was performed.

Browser-only QA under tests/diagrams is retained in GitHub and excluded from the Colab/Drive manifest. Its Drive upload was rejected by automatic review as outside the runtime tracking handoff; no alternative upload is attempted. The empty, unused configs/dataset.yaml placeholder and local slide-chart generator were removed. Historical DS/OC evaluation templates are preserved; the shared test notebook explicitly selects Protocol v2.
