> Historical handoff notes. Use [current usage](../tracking/USAGE.md) to rerun; CLI names below describe an earlier delivery.

> Báo cáo bàn giao trước đó. Đối chứng UCMC Before/After và phân tích lỗi cuối cùng nằm ở [TRACKING_FINAL_REPORT.md](TRACKING_FINAL_REPORT.md).

# Báo cáo UCMCTrack E10: thống nhất tuning một class

Test status: complete. Đã hoàn thành validation, upload/xác minh gói frozen trên Drive, rồi mới chạy đủ 40 test sequences trên local.

## Các thay đổi và động cơ

- `src/tracking/evaluation.py`: thêm `class_mode=class_agnostic`, gộp nhãn thành vehicle khi chấm; giữ nguyên CSV tracking. Mục đích: đo khả năng duy trì quỹ đạo theo cùng hướng chấm một class của notebook test chung.
- `src/tracking/tuning.py`: chọn bằng HOTA trung bình Tune-8 làm tròn 0,01, sau đó IDF1, MOTA, ít IDS và độ lệch chuẩn HOTA thấp hơn. HOTA tổng hợp TrackEval lưu riêng. Mục đích: khớp tiêu chí chính của DeepSORT/OC-SORT.
- Mở rộng lên 25 slots định trước (19 OFAT, baseline, kết hợp và ablation). Giá trị thêm: conf 0.15/0.25/0.40, high score 0.40/0.80, a1=a2=80, wx=wy=3, max_age=20/45/60. Không chọn grid bằng điểm test.
- `scripts/tracking/run_tracking_test.py`: yêu cầu confirmation và biên nhận upload; kiểm tra config/code/calibration/handoff, bắt buộc camera reviewed, chấm một class và tổng hợp độ khó từ metric internals.
- `scripts/tracking/package_validation.py`: ghép predictions winner của Tune-8 và Holdout-4 thành đủ 12 val sequences, kiểm tra checksum và đóng gói code/frozen/results trước test.
- `notebooks/tracking/02_ucmc_validation_and_tuning.ipynb`: output mới, 25 slots, tiến trình tqdm và giải thích tiêu chí mới. Không sửa hoặc chạy tuning DeepSORT/OC-SORT.
- `src/tracking/common.py`: bản sửa lỗi ghi JSON trước đó dùng file tạm riêng và retry PermissionError có giới hạn; không thay thuật toán tracking.

## Kết quả validation

Đã hoàn thành 25 slots / 24 cấu hình khác nhau. Winner `a7e561399cb53469`. Holdout không thay đổi lựa chọn.

Bảng dưới dùng trung bình metric từng sequence; IDS/FP/FN là tổng. Thang điểm 0–100.

| Group | HOTA | IDF1 | MOTA | DetA | AssA | IDS | FP | FN |
|---|---|---|---|---|---|---|---|---|
| Tune-8 baseline | 74.581 | 83.938 | 69.600 | 72.049 | 77.669 | 114 | 12487 | 5479 |
| Tune-8 selected | 76.361 | 86.318 | 73.552 | 74.108 | 79.114 | 109 | 9695 | 5695 |
| Holdout-4 baseline | 81.001 | 92.144 | 83.435 | 78.575 | 83.728 | 1 | 4527 | 3472 |
| Holdout-4 selected | 82.018 | 93.126 | 85.703 | 79.885 | 84.419 | 1 | 3038 | 3600 |

Full val 12 sequences (TrackEval combined): HOTA=80.439, IDF1=89.942, MOTA=80.984. HOTA trung bình video=78.247.

Cấu hình được khóa:

```json
{
  "conf": 0.4,
  "high_score": 0.6,
  "a1": 40.0,
  "a2": 40.0,
  "wx": 10.0,
  "wy": 10.0,
  "vmax": 15.0,
  "max_age": 30,
  "fps": 25,
  "hp": true,
  "interpolation": false,
  "cmc": true,
  "stabilize": false,
  "preview_frames": 0,
  "boundary_sigma": 10.0,
  "horizon_margin_px": 0.0,
  "class_mode": "shared_vote"
}
```

## Phạm vi và giới hạn

Kiểm thử: 81 tests tracking pass, gồm class mismatch, giữ nguyên nhãn CSV, phân biệt sequence-mean/combined HOTA và tổng hợp lại metric internals. Log: `outputs/tracking/verification/singleclass_v2_tests_final.log`. Notebook được kiểm tra syntax và các cell môi trường local; chưa chạy trực tiếp trên Colab trong lượt này.

Detector E10, fixed splits, calibration reviewed, timeline 25 FPS và thuật toán tracking giữ nguyên. Predictions cũ được tái sử dụng khi source/output hashes khớp; metric được tính lại. Runtime trong run manifest là thời gian xử lý từng sequence đã lưu, có thể gồm cache từ các lượt trước; không coi đó là phép benchmark tốc độ đồng nhất.

Chỉ chấm frame XML khai báo; giữ ID qua khoảng thiếu annotation. Ignore áp dụng đối xứng GT/prediction với visible union overlap >= 0.5. Không lọc thêm GT theo size/occlusion/truncation. CLEAR/Identity IoU=0.7; HOTA=0.05–0.95. Không gọi kết quả là benchmark PR-MOTA nguyên bản UA-DETRAC.

Đã thống nhất dữ liệu, partition, một class và tiêu chí chọn chính theo notebook của hai tracker còn lại. Evaluator DeepSORT/OC-SORT nằm ở code Drive bên ngoài repo, chưa truy cập được để xác minh toàn bộ implementation ignore/frame policy. Search space/ngân sách khác nhau; OC-SORT còn có BYTE preference riêng. Không tuyên bố cả ba quy trình hoàn toàn giống nhau.

Holdout/test đã từng được xem trong lịch sử đồ án, không mô tả là dữ liệu hoàn toàn chưa từng sử dụng. Không sửa tham số sau khi xem test.

Artifacts: `outputs/tracking/val_E10_singleclass_v2`, `val_selected`, `frozen_for_test`, `leaderboard.csv`; bundle tại `outputs/tracking/delivery_E10_singleclass_v2`.

## So sánh full val (12 sequences, TrackEval combined)

| Run | HOTA | IDF1 | MOTA | AssA | DetA | IDS | FP | FN | Frag |
|---|---|---|---|---|---|---|---|---|
| Baseline | 78.929 | 88.020 | 77.598 | 82.492 | 75.798 | 115 | 17014 | 8951 | 860 |
| Selected | 80.439 | 89.942 | 80.984 | 83.585 | 77.692 | 110 | 12733 | 9295 | 897 |

## Test local: cấu hình frozen, không tuning test

| HOTA | IDF1 | MOTA | AssA | DetA | IDS | FP | FN | Frag |
|---|---|---|---|---|---|---|---|---|
| 79.022 | 87.744 | 82.437 | 81.430 | 77.131 | 296 | 45413 | 64249 | 4443 |

HOTA trung bình 40 video = 79.703; IDF1 trung bình video = 88.885. Đây là chỉ số khác với combined trong bảng trên. Không chạy test baseline hay hai tracker còn lại trong lượt này, nên không suy ra mức tăng test so với các tracker đó.

## Độ khó test theo danh sách toolkit

| system | difficulty | HOTA | IDF1 | MOTA | AssA | DetA | FP | FN | IDS | Frag | sequences | frames | evaluated_frames | gt_observations |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| tracking | easy | 85.258 | 94.574 | 90.990 | 87.609 | 83.227 | 7690 | 3429 | 29 | 437 | 10 | 15170 | 15006 | 123724 |
| tracking | medium | 78.978 | 88.297 | 83.860 | 80.288 | 78.086 | 20796 | 35042 | 122 | 2450 | 19 | 26575 | 26570 | 346725 |
| tracking | hard | 73.968 | 80.818 | 73.300 | 78.000 | 70.889 | 14060 | 25573 | 145 | 1543 | 10 | 13565 | 13561 | 148979 |
| tracking | unassigned | 72.500 | 80.771 | 53.853 | 83.002 | 63.355 | 2867 | 205 | 0 | 13 | 1 | 1030 | 1030 | 6657 |
| detection | easy | 85.843 | 94.522 | 89.789 | 89.131 | 82.894 | 8301 | 2507 | 16 | 275 | 10 | 14435 | 14435 | 106007 |
| detection | medium | 82.242 | 91.988 | 87.872 | 84.210 | 80.736 | 16091 | 15197 | 76 | 1493 | 20 | 27980 | 27807 | 258611 |
| detection | hard | 72.576 | 80.356 | 74.081 | 74.468 | 71.310 | 21021 | 46545 | 204 | 2675 | 10 | 13925 | 13925 | 261467 |

Hai hệ danh sách tracking/detection khác nhau. Tracking có một sequence chưa được xếp nhóm: MVI_40711. Giữ riêng, không tự gán vào medium.

## Thời tiết trên test

| sence_weather | sequences | HOTA | IDF1 | MOTA | AssA | DetA | IDS | FP | FN | HOTA_sequence_mean |
|---|---|---|---|---|---|---|---|---|---|---|
| cloudy | 11 | 80.723 | 89.997 | 83.796 | 83.353 | 78.451 | 45 | 15897 | 15478 | 78.415 |
| night | 12 | 79.736 | 88.143 | 85.943 | 81.396 | 78.678 | 113 | 7536 | 14239 | 81.019 |
| rainy | 9 | 76.479 | 84.631 | 77.464 | 79.766 | 73.904 | 109 | 16120 | 29547 | 78.105 |
| sunny | 8 | 79.761 | 89.280 | 85.176 | 80.429 | 79.354 | 29 | 5860 | 4985 | 81.296 |

## Trạng thái camera trên test

| camera_state | sequences | HOTA | IDF1 | MOTA | AssA | DetA | IDS | FP | FN | HOTA_sequence_mean |
|---|---|---|---|---|---|---|---|---|---|---|
| stable | 31 | 80.407 | 89.330 | 83.590 | 83.300 | 78.064 | 136 | 36239 | 45325 | 81.210 |
| unstable | 9 | 73.372 | 81.401 | 77.963 | 73.658 | 73.500 | 160 | 9174 | 18924 | 74.512 |

## Các sequences có kết quả thấp nhất

| sequence | HOTA | IDF1 | MOTA | FP | FN | IDS | FN_rate_percent | sence_weather |
|---|---|---|---|---|---|---|---|---|
| MVI_40761 | 54.471 | 59.131 | 67.519 | 1041 | 5485 | 69 | 27.014 | night |
| MVI_39501 | 64.761 | 73.229 | 46.547 | 1320 | 1295 | 1 | 26.461 | cloudy |
| MVI_40864 | 66.380 | 75.796 | 71.521 | 2367 | 9793 | 38 | 22.864 | rainy |
| MVI_39511 | 67.441 | 76.794 | 60.584 | 429 | 499 | 3 | 21.126 | cloudy |
| MVI_40763 | 67.958 | 75.407 | 75.011 | 716 | 1602 | 16 | 17.152 | night |

FN_rate dùng số GT observations sau policy ignore. Bảng mô tả nơi lỗi tập trung; chưa đủ để quy nguyên nhân cho detector, homography hay association nếu không đối chiếu từng frame. Không sửa tham số dựa trên các kết quả test này.

Nhận xét: nhóm camera unstable có HOTA thấp hơn stable khoảng 7,03 điểm; rainy thấp nhất trong các nhóm thời tiết. Các nhóm khác nhau về nội dung và độ khó, nên đây là tương quan, không phải phép ablation để kết luận nguyên nhân. `MVI_40761` tập trung 69/296 IDS và có FN rate 27,01%; `MVI_40864` có 9.793 FN. Đây là hai video ưu tiên kiểm tra trực quan khi phân tích lỗi. Trên full val, tăng confidence lên 0,40 giảm 4.281 FP nhưng tăng 344 FN; HOTA vẫn tăng 1,51 điểm. Điều này mô tả đánh đổi đã quan sát trên validation, không chứng minh mọi lỗi test đều do confidence.

Biểu đồ: [HOTA của 40 sequences](../../outputs/tracking/test_E10_singleclass_v2/report_figures/test_hota_by_sequence.png), [HOTA theo độ khó](../../outputs/tracking/test_E10_singleclass_v2/report_figures/test_difficulty.png).

## Tính toàn vẹn và bàn giao

Tất cả checksum outputs khớp manifest; cấu hình và code khớp validation; calibration reviewed cho đủ 40 sequences; biên nhận upload không thay đổi. Xem `final_verification.json`, `selection_lock.json`, `completion.json` và `evaluation/protocol.json`.

CMC cache được tính trước bằng các tiến trình local, gọi nguyên hàm hiện tại với seed 42; một sequence đã hoàn tất được replay để kiểm tra bitwise equality trước khi prime cache. Tracker vẫn chạy tuần tự. Không dùng runtime sau cache làm benchmark end-to-end.

Drive: https://drive.google.com/drive/folders/11i-VSQWqPrC2Jq2jJXzDGGiju7JMmliy

Validation archive đã được tải lại từ Drive và khớp SHA-256/MD5 trước khi test bắt đầu. Code/frozen/CSV predictions mọi cấu hình ở validation ZIP; MOT/raw chỉ giữ cho baseline và winner để dưới giới hạn upload 100 MB. Bản đầy đủ vẫn ở local.
