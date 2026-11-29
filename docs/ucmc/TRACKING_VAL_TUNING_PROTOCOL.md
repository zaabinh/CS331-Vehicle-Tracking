# UCMCTrack: tuning E10 trên validation

Notebook chạy chính: [02_ucmc_validation_and_tuning.ipynb](../../notebooks/tracking/02_ucmc_validation_and_tuning.ipynb).

Pipeline tuning trên train đã được gỡ (`scripts/tracking/tune_train.py` và
test tương ứng). Output thí nghiệm train/E17/E18 đã được dọn sau khi sao lưu
kiểm chứng, không được nạp làm winner hay baseline của đợt này. Không đổi raw, canonical hoặc
fixed splits. Notebook này không chạy test.

## Đối chiếu các notebook tuning mới

| Nội dung | DeepSORT | OC-SORT | UCMCTrack mới |
| --- | --- | --- | --- |
| Notebook | `notebooks/02_deepsort_tuning.ipynb` | `notebooks/03_ocsort_tuning.ipynb` | `notebooks/tracking/02_ucmc_validation_and_tuning.ipynb` |
| Detection | E10, masked RFS, NMS từ detector | Cùng nguồn E10 | Cùng nguồn E10; không chạy lại NMS |
| Tập chọn tham số | Nhóm A (4), shortlist sang B (4), chọn trên A+B | Các nhóm con của Tune-8, cuối cùng chọn trên Tune-8 | Mỗi trial chạy đủ Tune-8 |
| Lịch thử | Confidence, core grid 64 cấu hình, appearance/confidence trên shortlist | Detection/init, association, motion/OCR, BYTE | 15 slot: baseline, 9 OFAT, kết hợp, 4 ablation |
| Xếp hạng chính | Trung bình HOTA theo video, làm tròn 0,01 trước tie-break | Trung bình HOTA theo video, thêm guardrail trong các vòng | HOTA tổng hợp bằng TrackEval, rồi IDF1, ít IDS và runtime |
| Xác nhận | 4 video còn lại | Cùng 4 video còn lại | Cùng 4 video; không chọn lại bằng điểm xác nhận |
| Đóng băng | YAML và provenance | YAML và provenance | YAML, selection JSON, calibration snapshot, handoff và báo cáo xác nhận |

Đây là thống nhất nguồn detection và phân hoạch dữ liệu, **chưa phải ngân sách
tuning bằng nhau**. Notebook UCMC xuất thêm `leaderboard_with_sequence_means.csv`
để thấy chênh lệch giữa HOTA tổng hợp và trung bình theo video. Không tráo đổi
hai loại điểm khi so sánh; bảng so sánh cuối phải dùng cùng evaluator và cùng
cách tổng hợp cho cả ba tracker. Không sao chép các giá trị tham số giữa các
thuật toán vì ý nghĩa của chúng khác nhau.

## Phân hoạch và baseline

- Tune-8: `MVI_20012`, `MVI_20051`, `MVI_20061`, `MVI_39771`, `MVI_39781`,
  `MVI_40991`, `MVI_63521`, `MVI_63554`.
- Hold-out-4: `MVI_20052`, `MVI_39811`, `MVI_40732`, `MVI_40871`.

Các nhóm được kiểm tra với `metadata/sequences.csv` và `metadata/manifest.json`.
Train và test không tham gia chọn tham số. Hold-out-4 chỉ giữ ngoài **đợt tuning
mới**; các video này đã được đánh giá trong thí nghiệm UCMC lịch sử, nên không
gọi chúng là dữ liệu chưa từng được xem trong toàn bộ đồ án.

Baseline ở `configs/tracking/val_e10.yaml`: `conf=0.10`, `high_score=0.60`,
`a1=a2=40`, `wx=wy=10`, `vmax=15`, `max_age=30`; HP, CMC và shared voting bật,
interpolation/stabilization tắt; boundary sigma 10 và horizon margin 0.
Đây là điểm xuất phát từ cấu hình E17 trước đây, không phải kết quả tối ưu E10
hay cấu hình thắng của train-tuning. Lifecycle fix bật trong notebook.

Chín biến thể độc lập: confidence 0,05/0,20/0,30; high score 0,70; age 15;
gate `a1=a2` 20/60; noise `wx=wy` 1; initial velocity prior `vmax` 0,5.
Ghép các thay đổi tăng HOTA theo từng nhóm tham số. Sau đó thử đảo trạng thái
HP, interpolation, CMC riêng lẻ và ghép những thay đổi có lợi. Có tối đa 15
slot, cấu hình trùng dùng lại tracking run có provenance khớp.

## Chạy notebook hoặc CLI

Local dùng kernel `.venv-tracking`; Colab cài `requirements-tracking.txt` và
để ảnh/dataset trên `/content` khi có thể. Sửa các biến input ở đầu notebook,
hoặc dùng `UA_DETRAC_PROJECT`, `UA_DETRAC_DATASET`, `UA_DETRAC_DETECTIONS`,
`UA_DETRAC_CALIBRATION`, `UA_DETRAC_TUNING_OUTPUT`. Mặc định dùng E10 và
`outputs/tracking/val_E10_tune8_v1` (Colab ghi vào `/content/ucmc_tracking`).

Chạy cell từ trên xuống: preflight → tune → xem bảng → freeze/confirm.
`tqdm.auto` hiển thị trial/sequence/frame; frame log cập nhật mỗi 250 frame.
Chạy lại cell tune với input không đổi để resume. Sau khi freeze, cell tune
giữ nguyên lựa chọn, không tự xếp hạng lại. Đổi input/code/protocol phải dùng
thư mục experiment mới. Cell backup tùy chọn copy sang thư mục Drive mới.

CLI tương đương (chạy từ repo, thay đường dẫn calibration nếu cần):

```powershell
python scripts/tracking/tracking_pipeline.py tune --split val --config configs/tracking/val_e10.yaml --calibration outputs/tracking/calibration/registry_reviewed_physical_v1_4f0dde18.json --output outputs/tracking/val_E10_tune8_v1 --max-trials 15 --fix-coasting --resume
python scripts/tracking/tracking_pipeline.py confirm-val --split val --calibration outputs/tracking/calibration/registry_reviewed_physical_v1_4f0dde18.json --output outputs/tracking/val_E10_tune8_v1
```

`--max-trials 1` chỉ chạy baseline để kiểm tra môi trường; phải hoàn thành
đủ 15 slot trước `confirm-val`. CLI mặc định detections E10; vẫn có thể truyền
`--detections` rõ ràng. Notebook kiểm tra đúng E10 handoff trước khi chạy.

## Code và artifact quan trọng

- `src/tracking/tuning.py`: `validation_groups` kiểm tra phân hoạch; `tune`
  chỉ gọi runner/evaluator trên Tune-8; `confirm_validation` khóa lựa chọn
  trước khi đọc metric Hold-out-4. Hold-out không cập nhật winner.
- `scripts/tracking/tracking_pipeline.py`: CLI `tune`/`confirm-val` và
  `ProgressHandler` dùng được với `tqdm.auto` trong notebook.
- Runner, mapper, lifecycle và evaluator tiếp tục dùng logic tracking hiện có.
  Config, CSV input, calibration, GT/protocol và code được kiểm tra khi resume.
- `experiment.json`, `trials.csv`, `leaderboard.csv`, `best_config.json/yaml`:
  kết quả chọn tham số trên Tune-8.
- `holdout/comparison.csv`: baseline và winner trên Hold-out-4, báo cáo riêng
  với Tune-8; không gộp hai điểm HOTA bằng trung bình đơn giản.
- `frozen_for_test/selection.json`, `ucmc_frozen_for_test.yaml`, `calibration.json`,
  `detection_handoff.json`, `confirmation.json`: bộ cấu hình và bằng chứng xác nhận.

Khi chạy YAML đã đóng băng bằng command `run`, truyền `--fix-coasting` và dùng
calibration/detection tương ứng. `tune` và `confirm-val` không chạy test tự động.
