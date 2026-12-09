# Vehicle Detection & Tracking — UA-DETRAC

Chuẩn bị dữ liệu → YOLO26-L E10 → DeepSORT / OC-SORT / UCMCTrack → TrackEval.
Code chạy trên local Windows/Linux và Google Colab; data, weights và kết quả lưu riêng.

## Cài đặt

```bash
git clone --recurse-submodules https://github.com/zaabinh/CS331-Vehicle-Tracking.git
cd CS331-Vehicle-Tracking
python -m venv .venv-tracking
```

Kích hoạt môi trường: Windows PowerShell `.venv-tracking/Scripts/Activate.ps1`;
Linux `source .venv-tracking/bin/activate`. Sau đó:

```bash
python -m pip install -r requirements-demo.txt
python scripts/tracking/setup_ucmc.py
```

`requirements.txt` dành cho data; `requirements-tracking.txt` cho UCMC/OC-SORT;
`requirements-deepsort.txt` thêm PyTorch/ReID; `requirements-demo.txt` thêm TrackEval/notebook.
Cài `requirements-detection.txt` nếu cần train/export YOLO. Chọn PyTorch/CUDA phù hợp máy.

## Đầu vào

```text
outputs/ua_detrac/dataset_v1.1/
  canonical/                  # annotations.csv, ignored_regions.csv
  metadata/                   # sequences.csv, annotated_frames.csv, ...
  tracking/MVI_xxxxx/
    seqinfo.ini
    img1/000001.jpg ...
    gt/gt.txt
outputs/detections_E10-yolo26l-full-masked-rfs_best_nmsTrue/
  detection_handoff_config.json
  MVI_xxxxx.csv ...
configs/frozen/                # Exact test configs + reviewed camera
```

CSV detector: `frame_id,class_id,confidence,x1,y1,x2,y2`; frame 1-based, pixel gốc, class 0–3.
Không dùng GT làm detections. Không cần chạy YOLO lại nếu CSV E10 đã có.
[Drive dự án](https://drive.google.com/drive/folders/1RmtLDxNiZFKA7VztYEd8oYvOqE8yzRQK)
chứa code đồng bộ và data/results có sẵn; đồng bộ code không copy data/outputs/weights.

## Demo ba thuật toán

```bash
python scripts/tracking/demo.py --tracker OC-SORT --dataset outputs/ua_detrac/dataset_v1.1 --detections outputs/detections_E10-yolo26l-full-masked-rfs_best_nmsTrue --sequence MVI_20012 --output outputs/demo/ocsort_01
```

Đổi `--tracker` thành `DeepSORT` hoặc `UCMCTrack` và chọn output mới.
DeepSORT frozen dùng GPU/MobileNetV2; lần đầu có thể tải weights. Hướng dẫn CPU:
[Tracking usage](docs/tracking/USAGE.md). UCMC dùng 100 camera reviewed trong repo.
Demo tracking đủ timeline, xuất MOT TXT/CSV và MP4; UCMC mặc định render 250 frame,
`--render-frames 0` để render hết.

Hoặc mở [05_tracking_demo](notebooks/tracking/05_tracking_demo.ipynb), chỉnh paths/tracker và chạy.

## Notebook theo công việc

| Công việc | Notebook |
| --- | --- |
| Download/inspect raw | [00_data_preparation](notebooks/data/00_data_preparation.ipynb) |
| Smoke/full preparation | [00b_run_pipeline](notebooks/data/00b_run_pipeline.ipynb) |
| Thống kê và review dataset | `notebooks/data/01..04` |
| Train, mask/RFS, export E10 | [01_detector_yolo26](notebooks/detection/01_detector_yolo26.ipynb) |
| Calibration UCMC | [00_camera_calibration](notebooks/tracking/00_camera_calibration.ipynb) |
| Tune DeepSORT | [02_deepsort_tuning](notebooks/tracking/02_deepsort_tuning.ipynb) |
| Tune OC-SORT | [03_ocsort_tuning](notebooks/tracking/03_ocsort_tuning.ipynb) |
| Tune UCMC trên val | [02_ucmc_validation_and_tuning](notebooks/tracking/02_ucmc_validation_and_tuning.ipynb) |
| Test ba tracker frozen | [04_multi_tracker_test](notebooks/tracking/04_multi_tracker_test.ipynb) |
| UCMC trước/sau tune | [04_ucmc_before_after_test](notebooks/tracking/04_ucmc_before_after_test.ipynb) |
| Phân tích lỗi UCMC | [03_tracking_case_analysis](notebooks/tracking/03_tracking_case_analysis.ipynb) |

Colab: mount Drive và đặt `UA_DETRAC_PROJECT` tới root code đồng bộ. Có thể override
`UA_DETRAC_DATASET`, `UA_DETRAC_DETECTIONS`, `UA_DETRAC_DRIVE_HOME`, `UA_DETRAC_WORKSPACE`,
`UA_DETRAC_RESULTS`. DS/OC/test tự tìm root; dữ liệu đã giải nén thì chọn `DATA_MODE='folder'`.
Notebook detector gốc ưu tiên Colab: chỉnh `CFG` trước khi stage/train.

## Tái lập đánh giá

Notebook test: validate input → pilot → batch 40 test sequences → TrackEval → báo cáo.
Dùng chung E10, single-class vehicle; HOTA alpha 0.05–0.95, CLEAR/IDF1 IoU 0.7.
Chấm annotated frames, union ignore đối xứng GT/prediction theo Protocol v2.
Điểm chính dùng `combine_sequences`; macro mean/std theo video là số bổ sung.
Không tune trên test; không dùng FPS render MP4 thay FPS tracking thuần.

Bản test notebook khôi phục từ lần test mới nhất; mặc định chạy mới, không lấy prediction cũ.
`configs/frozen/` giữ checksum gốc; không sửa chúng để thử tham số.
[UCMC guide](docs/ucmc/TRACKING_USAGE_GUIDE.md) có lệnh trước/sau tune và resume.

## Cấu trúc code

```text
src/data/          parse → canonical → validate → detection/MOT export
src/datasets/      sequence reader và detection CSV contract
src/tracking/      UCMC geometry/CMC/lifecycle; DeepSORT/OC-SORT adapters
src/evaluation/    adapter metric DS/OC; notebook test dùng chung protocol
src/analysis/      data analysis, tracking errors và before/after comparison
scripts/data/      CLI data
scripts/tracking/  CLI tracking, demo, evaluation và code sync
notebooks/         data/ · detection/ · tracking/
configs/           data/ · tracking/ · frozen/
docs/              hướng dẫn, kiến trúc, protocol và báo cáo
tests/             data và tracking regression tests
UCMC/UCMCTrack/    pinned upstream submodule; compatibility patch trong patches/
```

[Danh mục tài liệu](docs/README.md) · [Tracking pipeline](docs/ucmc/TRACKING_PIPELINE_DIAGRAM.md)
· [Final UCMC report](docs/ucmc/TRACKING_FINAL_REPORT.md)
· [So sánh ba tracker](docs/TRACKING_MULTI_TRACKER_TEST_COMPARISON_REPORT.md).

## Kiểm tra và đồng bộ

```bash
python -m pytest tests -q
python scripts/tracking/sync_colab_code.py --destination "G:/My Drive/.../code"
```

Đích phải riêng/rỗng hoặc có manifest do helper quản lý. `--watch` cập nhật code,
`--snapshot` khóa một bản Colab. Không copy data/outputs/weights/.git.
[Maintenance](docs/MAINTENANCE.md) ghi nguồn khôi phục, file đã bỏ và giới hạn kiểm chứng.
