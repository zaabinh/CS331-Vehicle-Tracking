# Chạy Detection → Tracking → Evaluation

## 1. Dữ liệu dùng chung

Ba tracker nhận cùng CSV E10: `frame_id,class_id,confidence,x1,y1,x2,y2`.
Frame bắt đầu từ 1, tọa độ pixel gốc, lớp `0..3`. Không chạy lại NMS trong tracking.
CSV có thể không có dòng ở frame đầu/cuối; timeline luôn lấy từ metadata, không lấy từ CSV.

Dataset chuẩn bị gồm `tracking/<sequence>/{seqinfo.ini,img1,gt/gt.txt}`,
`canonical/{annotations.csv,ignored_regions.csv}` và `metadata/*.csv`.
UCMC cần thêm camera reviewed. Các bản frozen đã dùng trong test nằm ở `configs/frozen/`;
checksum gốc giữ nguyên. Không sửa trực tiếp chúng để tạo một thí nghiệm khác.

## 2. Chạy demo nhanh

Cài `requirements-demo.txt`, rồi chạy từ root repo:

```bash
python scripts/tracking/demo.py --tracker OC-SORT --dataset outputs/ua_detrac/dataset_v1.1 --detections outputs/detections_E10-yolo26l-full-masked-rfs_best_nmsTrue --sequence MVI_20012 --output outputs/demo/ocsort_01
```

Đổi `--tracker` thành `DeepSORT` hoặc `UCMCTrack`, đồng thời đổi thư mục output.
DeepSORT dùng MobileNetV2 từ `deep-sort-realtime`, không dùng checkpoint YOLO làm ReID;
cấu hình frozen bật GPU. Lần khởi tạo đầu có thể cần tải trọng số MobileNet.
Nếu cần CPU, tạo config riêng từ `configs/deepsort.yaml`, đặt `embedder_gpu: false`,
điền hai đường dẫn `dataset.sequence`, rồi gọi:

```bash
python scripts/tracking/run_tracking.py --config my_deepsort.yaml --run-name cpu_demo
```

Demo chạy đủ sequence. DeepSORT/OC-SORT xuất MP4 đầy đủ; UCMC mặc định render 250 frame
sau khi tracking xong, dùng `--render-frames 0` để render cả sequence.
Mỗi run ghi config đã resolve, predictions và runtime report. Không ghi đè một run đã có.
Notebook [05_tracking_demo.ipynb](../../notebooks/tracking/05_tracking_demo.ipynb) gọi chính CLI này.

## 3. Tuning và test

| Công việc | Notebook |
| --- | --- |
| Train/export detector E10 | `notebooks/detection/01_detector_yolo26.ipynb` |
| Tune DeepSORT | `notebooks/tracking/02_deepsort_tuning.ipynb` |
| Tune OC-SORT | `notebooks/tracking/03_ocsort_tuning.ipynb` |
| Tune UCMC | `notebooks/tracking/02_ucmc_validation_and_tuning.ipynb` |
| Test ba tracker với cấu hình frozen | `notebooks/tracking/04_multi_tracker_test.ipynb` |
| UCMC gốc so với sau tune | `notebooks/tracking/04_ucmc_before_after_test.ipynb` |
| Phân tích ca lỗi UCMC | `notebooks/tracking/03_tracking_case_analysis.ipynb` |

Tune chỉ trên validation; các notebook giữ quy trình riêng đã được nhóm thực hiện,
bao gồm Tune-8/Holdout-4 của DeepSORT/OC-SORT và xác nhận đủ Val-12.
Không mặc nhiên coi số trial hay tiêu chí tổng hợp của ba notebook là giống nhau.
Notebook test đọc cấu hình đã khóa, kiểm tra split, checksum detector, camera và protocol;
chạy theo thứ tự các phần 1–5 để validate → pilot → batch tracking → evaluation.
Phần 6–7 chỉ tạo báo cáo/visualization từ kết quả đã lưu.
Mặc định một lần chạy mới không tái sử dụng prediction lịch sử.

## 4. Local và Colab

Local: mở notebook bằng kernel môi trường vừa cài, chạy từ repo hoặc thư mục con.
Nếu cần, đặt trước khi chạy notebook:

```python
import os
os.environ['UA_DETRAC_PROJECT'] = r'D:\path\CS331-Vehicle-Tracking'
os.environ['UA_DETRAC_DATASET'] = r'D:\datasets\dataset_v1.1'
os.environ['UA_DETRAC_DETECTIONS'] = r'D:\detections_E10'
```

Colab: mount Drive trước, đặt `UA_DETRAC_PROJECT` tới root code đã đồng bộ.
`UA_DETRAC_DRIVE_HOME` trỏ tới `CS331_Colab` chứa shortcuts dataset/detections/artifacts/results.
Giữ staging và CMC cache trên `/content` khi có đủ đĩa. Dataset chưa giải nén thì chọn
`DATA_MODE='archives'`; nếu đã có folder thì chọn `'folder'`.
Không cần thư mục code UCMC riêng: cả ba dùng chung một snapshot.

## 5. Đánh giá đúng protocol

Kết quả cuối dùng single-class vehicle, HOTA với alpha `0.05..0.95`, CLEAR/Identity IoU `0.7`.
Chỉ chấm frame được XML khai báo; frame XML rỗng vẫn chấm, frame thiếu XML được bỏ khỏi
timeline evaluation và có frame map riêng. Ignore dùng union overlap ≥50% phần bbox nhìn thấy,
lọc đối xứng GT và prediction theo Protocol v2; không lọc GT theo kích thước/occlusion/truncation.
Điểm tổng hợp dùng `combine_sequences` của TrackEval; macro mean theo video là số bổ sung.
FPS phải ghi rõ gồm CMC, đọc ảnh, ReID, render hay không; không dùng FPS demo MP4 làm FPS thuần.

`src/evaluation` là evaluator được khôi phục cùng nhánh DeepSORT/OC-SORT; `src/tracking/evaluation.py`
là evaluator canonical của UCMC. Notebook test dùng chung policy và kiểm tra parity Protocol v2.
Giữ hai adapter dữ liệu vì format đầu vào khác nhau; không thay công thức metric khi dọn code.

## 6. Đồng bộ code lần sau

```bash
python scripts/tracking/sync_colab_code.py --destination "G:/My Drive/.../code" --watch
```

Đích phải là thư mục riêng, rỗng hoặc đã có `colab_source_manifest.json` do helper quản lý.
Helper chỉ copy allowlist code/config/docs/notebooks/tests/upstream runtime; không copy data,
outputs, weights hoặc `.git`. Chỉ xóa file do manifest trước sở hữu và ghi manifest cuối cùng.
Colab dùng cùng helper với `--snapshot` để kiểm tra bytes trước khi chạy.

Sau khi refactor, tạo run/session mới nếu checksum code hoặc cache cũ không khớp. Không xóa kết quả E10 cũ để ép resume. Các config template DS/OC giữ nguyên policy lịch sử; notebook test mới áp dụng Protocol v2 một cách tường minh. configs/frozen không thay đổi.
