# Vehicle Detection & Tracking — UA-DETRAC

## Project links

- [Tracking Demo](https://pduytan-vehicle-tracking-yolo26.hf.space/)

The page was reachable over public HTTP on 17 December 2026. End-to-end inference and parity with the current repository revision have not been verified.

Chuẩn bị dữ liệu → YOLO26-L E10 → DeepSORT / OC-SORT / UCMCTrack → TrackEval.
Code chạy trên local Windows/Linux và Google Colab; data, weights và kết quả lưu riêng.

## Tổng quan

Đồ án CS331 nghiên cứu bài toán **Multi-Object Vehicle Tracking (MOT)** từ camera giám sát giao thông trên UA-DETRAC, tập trung vào chất lượng duy trì danh tính, mô hình chuyển động trên mặt phẳng đường và đánh đổi giữa độ chính xác và chi phí tính toán.

| Dataset | Detector | Trackers | Evaluation |
| --- | --- | --- | --- |
| UA-DETRAC (48 train / 12 validation / 40 test) | YOLO26-L E10 | DeepSORT, OC-SORT, UCMCTrack | TrackEval |

### Pipeline

```mermaid
flowchart LR
    A[UA-DETRAC] --> B[Data preparation]
    B --> C[YOLO26-L E10]
    C --> D[Shared detection CSV]
    D --> E[DeepSORT]
    D --> F[OC-SORT]
    D --> G[UCMCTrack]
    H[Reviewed camera homography] --> G
    E --> I[TrackEval]
    F --> I
    G --> I
    I --> J[Comparison and error analysis]
```

## Đóng góp hiện tại (Current contributions)

1. **Experimental framework:** Xây dựng pipeline từ chuẩn hóa dữ liệu, fine-tune/export detector đến tracking và evaluation; so sánh ba họ tracker với chung nguồn detections, cấu hình được khóa và protocol nhất quán trong lượt so sánh đa tracker.
2. **Ground-plane tracking adaptation:** Tích hợp UCMCTrack cho UA-DETRAC, xây dựng registry calibration đã review cho 100 sequences, bổ sung boundary-aware measurement covariance, affine camera motion compensation (CMC), history preservation (HP) và sửa vòng đời coasting trong adapter. Đây là các thích nghi kỹ thuật của đồ án, không phải tuyên bố phát minh UCMCTrack hay từng cơ chế thành phần.
3. **Measured pipeline improvement:** So với mốc upstream qua adapter với tham số ban đầu, pipeline UCMCTrack sau cải tiến tăng HOTA từ 67,519 lên 79,022 (+11,503 điểm), IDF1 từ 70,987 lên 87,744 và giảm ID switches từ 15.092 xuống 296 (−98,04%). HOTA tăng ở 40/40 test sequences. Hai lượt dùng chung detector và Homography; hiệu quả thuộc về gói cải tiến và cấu hình, chưa tách nhân quả từng thành phần.
4. **Empirical findings:** Khảo sát OFAT trên validation cho thấy prior vận tốc khởi tạo (`vmax`) có độ nhạy HOTA lớn nhất trong các mức đã thử; tăng ngưỡng confidence giảm FP nhưng đánh đổi recall. So sánh ba tracker cũng chỉ ra UCMCTrack có lợi thế association, còn OC-SORT có throughput tracking cao nhất và MOTA nhỉnh hơn trong cấu hình hiện tại.
5. **Reproducibility:** Cung cấp notebook, frozen configs, camera registry, data contracts, scripts evaluation và báo cáo phân tích lỗi theo sequence. Data, weights và một số raw artifacts được lưu riêng trên Drive.

Các kết quả trên là đóng góp kỹ thuật và bằng chứng thực nghiệm của đồ án. Tính mới khoa học so với toàn bộ literature và khả năng tổng quát hóa chưa được xác lập; chưa tuyên bố một thuật toán tracking mới hoặc SOTA.

## Kết quả thực nghiệm (Experimental results)

### Thiết lập

- UA-DETRAC canonical v1.1: train 48, validation 12 (Tune-8 / Holdout-4), test 40 sequences. Detector E10 sử dụng biến thể dữ liệu detection masked/RFS; export `best.pt` tại imgsz 960, confidence floor 0,05, NMS IoU 0,7.
- Tracking trên 56.340 frames ở 25 FPS; evaluation trên 56.167 frames có annotation entry, một lớp vehicle, 626.085 GT observations sau preprocessing trong lượt so sánh ba tracker.
- TrackEval combined; HOTA/DetA/AssA trên alpha 0,05–0,95; CLEAR/Identity IoU 0,7; ignore policy v2. Đây không phải PR-MOTA protocol gốc của UA-DETRAC.
- Các tracker sử dụng chung CSV detection nguồn nhưng có ngưỡng giữ detection riêng đã chọn trên validation; không phải phép cô lập association với ngưỡng hoàn toàn giống nhau.

### 1. UCMCTrack: tuning và ablation trên validation

25 experiment slots / 24 cấu hình duy nhất: 19 OFAT, baseline, combination và các ablation. Cấu hình cuối chỉ đổi `conf` từ 0,10 lên 0,40 so với project baseline B; Holdout-4 dùng để xác nhận, không thay đổi lựa chọn.

| Split | HOTA baseline B | HOTA selected C | IDF1 baseline B | IDF1 selected C |
| --- | ---: | ---: | ---: | ---: |
| Tune-8 (macro mean) | 74,581 | **76,361** | 83,938 | **86,318** |
| Holdout-4 (macro mean) | 81,001 | **82,018** | 92,144 | **93,126** |
| Full validation 12 (combined) | 78,929 | **80,439** | 88,020 | **89,942** |

| Nhóm tham số | Biên độ HOTA (điểm) | Mức tăng tối đa so với B |
| --- | ---: | ---: |
| `vmax` | 8,165 | 0,000 |
| `conf` | 2,660 | +1,779 |
| `max_age` | 1,586 | +0,367 |
| `high_score` | 0,996 | 0,000 |
| `a1=a2` | 0,387 | 0,000 |
| `wx=wy` | 0,279 | +0,204 |

Biên độ chỉ có ý nghĩa trong các mức khảo sát; `vmax` xác lập prior covariance của vận tốc ban đầu, không phải giới hạn tốc độ cứng. `wx/wy` là process noise. Không suy rộng thứ hạng độ nhạy ngoài phạm vi OFAT.

Combination (conf=0,40, wx=wy=3, max_age=15) đạt HOTA 76,247, thấp hơn winner 76,361. Ablation trên **Combination**:

| Biến thể | HOTA Tune-8 | Δ so với Combination |
| --- | ---: | ---: |
| Combination | 76,247 | — |
| HP tắt | 76,076 | −0,172 |
| CMC tắt | 76,224 | −0,023 |
| Interpolation bật | 76,131 | −0,116 |

Chưa có ablation độc lập của boundary covariance/coasting trên test. Xem [phân tích OFAT, combination, ablation và frozen selection](docs/ucmc/TRACKING_FINAL_REPORT.md#4-tuning-validation-và-phân-tích-độ-nhạy-siêu-tham-số).

### 2. UCMCTrack: Before vs After trên 40 test sequences

| Metric | Before A | After C | Thay đổi |
| --- | ---: | ---: | ---: |
| HOTA ↑ | 67,519 | **79,022** | +11,503 điểm |
| IDF1 ↑ | 70,987 | **87,744** | +16,757 điểm |
| MOTA ↑ | 73,985 | **82,437** | +8,453 điểm |
| AssA ↑ | 63,443 | **81,430** | +17,987 điểm |
| DetA ↑ | 72,312 | **77,131** | +4,819 điểm |
| FP ↓ | 52.964 | **45.413** | −14,26% |
| FN ↓ | 94.822 | **64.249** | −32,24% |
| IDSW ↓ | 15.092 | **296** | −98,04% |
| Frag ↓ | 17.790 | **4.443** | −75,03% |

A: upstream tracker/Kalman qua adapter, tham số ban đầu, tắt các cải tiến tùy chọn. B: project baseline đã cải tiến. C: B với confidence đã chọn trên validation. A→C là hiệu quả tổng hợp trên cùng Homography và detector; B→C chỉ có đối chứng riêng trên validation, chưa có run B trên test. Baseline A không phải upstream đã được tối ưu đầy đủ trên UA-DETRAC.

| Nhóm camera | Số sequences | HOTA before | HOTA after |
| --- | ---: | ---: | ---: |
| Stable | 31 | 69,803 | 80,407 |
| Unstable | 9 | 57,685 | 73,372 |

Chênh lệch camera stable/unstable là quan sát theo nhóm cảnh, không phải bằng chứng nhân quả về calibration hoặc CMC. Chi tiết [báo cáo cuối UCMCTrack](docs/ucmc/TRACKING_FINAL_REPORT.md).

### 3. So sánh DeepSORT, OC-SORT và UCMCTrack

Nguồn: run `test_eval_run_02_e10_v2`, kết quả combined qua lượt đánh giá đa tracker.

| Metric | DeepSORT | OC-SORT | UCMCTrack |
| --- | ---: | ---: | ---: |
| HOTA ↑ | 77,94 | 78,26 | **79,02** |
| DetA ↑ | 76,95 | 76,81 | **77,13** |
| AssA ↑ | 79,44 | 80,22 | **81,43** |
| IDF1 ↑ | 86,10 | 86,91 | **87,74** |
| MOTA ↑ | 81,99 | **82,49** | 82,44 |
| MOTP ↑ | 88,52 | **88,59** | 88,54 |
| IDSW ↓ | 858 | 305 | **296** |
| Frag ↓ | 4.551 | 4.545 | **4.443** |
| FP ↓ | 47.982 | **39.753** | 45.413 |
| FN ↓ | **63.919** | 69.569 | 64.249 |
| Tracking FPS (pooled) ↑ | 6,20 | **124,54** | 36,54 |
| Wall FPS (pooled) ↑ | 6,02 | **107,66** | 34,87 |

UCMCTrack đứng đầu HOTA ở 23/40 sequences, OC-SORT 11/40 và DeepSORT 6/40. UCMCTrack dẫn về HOTA/AssA/IDF1, trong khi OC-SORT nhanh nhất và có MOTA cao hơn khoảng 0,053 điểm. Không có tracker thắng mọi cảnh.

Runtime đo trên Colab CPU, không gồm YOLO inference; DeepSORT dùng MobileNetV2/ImageNet trên CPU. Phạm vi timer, cache và lần chạy không hoàn toàn tương đương; không suy ra tốc độ nội tại hay ý nghĩa thống kê. Xem [báo cáo so sánh ba tracker](docs/TRACKING_MULTI_TRACKER_TEST_COMPARISON_REPORT.md).

### 4. So sánh với các nghiên cứu trên UA-DETRAC (Related work)

![Grouped comparison of HOTA, IDF1 and MOTA on UA-DETRAC](docs/diagrams/literature_tracking_comparison.svg)

| Detector + Tracker | Paper | HOTA (%) | IDF1 (%) | MOTA (%) |
| --- | --- | ---: | ---: | ---: |
| Evolving Boxes + KIOU | [Wen et al. (2020), Table 2][wen] | — | — | 62,10 (peak) |
| EMOT (joint detection & tracking) | [Lee et al. (2021), Table 3][lee] | — | — | 68,50 |
| YOLO11-m + ByteTrack | [Dikilitaş & Sayar (2026), Table 11][dik] | 66,40 | 78,50 | 67,10 |
| YOLO11-m + BoT-SORT | [Dikilitaş & Sayar (2026), Table 11][dik] | 68,10 | 79,00 | 68,40 |
| YOLO11-m + OC-SORT | [Dikilitaş & Sayar (2026), Table 11][dik] | 66,70 | 77,30 | 68,20 |
| YOLOv11s KD + ByteTrack | [Meskova et al. (2026), Table 11][mes] | — | 89,56 | 79,74 |
| YOLOv11s KD + BoT-SORT | [Meskova et al. (2026), Table 11][mes] | — | 89,50 | 80,94 |
| YOLO26-L E10 + DeepSORT | This project | 77,94 | 86,10 | 81,99 |
| YOLO26-L E10 + OC-SORT | This project | 78,26 | 86,91 | 82,49 |
| YOLO26-L E10 + UCMCTrack | This project | 79,02 | 87,74 | 82,44 |

**Interpretation:** So sánh tham chiếu, không phải leaderboard SOTA đồng protocol. Detector, confidence, IoU, timeline, GT/ignore policy và aggregation có thể khác. Peak MOTA của Wen et al. khác PR-MOTA; dấu — biểu thị metric không được báo cáo, không phải 0. Meskova et al. báo cáo IDF1 cao hơn các pipeline đồ án về số học. Không quy toàn bộ chênh lệch liên nghiên cứu cho tracker.

Các số liệu literature lấy từ bảng nguồn đã đối chiếu trong [mục 7 của báo cáo so sánh](docs/TRACKING_MULTI_TRACKER_TEST_COMPARISON_REPORT.md#7-nghiên-cứu-trước-trên-ua-detrac-và-mức-độ-so-sánh-được); biểu đồ được dựng lại từ bảng này và slide báo cáo.

[wen]: https://doi.org/10.1016/j.cviu.2020.102907
[lee]: https://doi.org/10.3390/s21196358
[dik]: https://doi.org/10.3390/s26216815
[mes]: https://doi.org/10.3390/s26227304

## Hướng phát triển (Research directions)

**Research interest: Robust and Uncertainty-aware Ground-plane Multi-Object Vehicle Tracking.**

[UCMCTrack (AAAI 2024)](https://arxiv.org/abs/2312.08952) mô hình hóa chuyển động và lan truyền bất định qua phép chiếu ground plane, đồng thời đã khảo sát lỗi tham số camera. [EscapeTrack](https://www.sciencedirect.com/science/article/pii/S0165168425000726) xử lý calibration errors thông qua trạng thái tọa độ ground plane ẩn; [IMM-JHSE](https://arxiv.org/abs/2409.02562) đồng ước lượng Homography và trạng thái đối tượng, kết hợp association trên hai không gian. Adaptive covariance cũng đã được nghiên cứu trong [adaptive noise covariance estimation for MOT](https://doi.org/10.1109/TIV.2023.3286979) và [DCMTrack (2025)](https://proceedings.mlr.press/v278/li25a.html).

Vì vậy, ba hướng dưới đây là **candidate research gaps**, cần literature review sâu hơn và kiểm chứng độc lập trước khi tuyên bố novelty.

### Gap 1 — Calibration sensitivity and robustness analysis

- **Khoảng trống cần xác minh:** Mối tương tác giữa dạng/mức sai số calibration, đặc điểm góc nhìn camera giao thông cố định, motion parameters và hiệu quả association; điều kiện mà ground-plane tracking mất lợi thế so với image-plane tracking.
- **Research question:** Khi nào và vì sao sai số Homography làm giảm HOTA/AssA/IDF1? Có ngưỡng hoặc failure mode nào lặp lại được trên nhiều camera?
- **Phương pháp:** Nhiễu calibration có kiểm soát, đo sai số bằng điểm kiểm tra độc lập, giữ detection nguồn cố định, nhiều seeds, đối chiếu UCMCTrack với OC-SORT và các phương pháp robust geometry như EscapeTrack; phân tích tương tác với motion parameters.
- **Đóng góp kỳ vọng:** Một robustness benchmark/protocol có thể tái lập và kết luận định lượng về điều kiện áp dụng, giới hạn, failure modes. Hiện chưa có thí nghiệm riêng đo tác động sai số Homography.

### Gap 2 — Adaptive process noise compensation

- **Khoảng trống cần xác minh:** Khả năng thích nghi của process noise và velocity initialization trong ground-plane MOT với động học phương tiện, camera geometry và tình huống mất quan sát, thay cho cấu hình cố định được tune trước.
- **Research question:** Một cơ chế điều chỉnh noise trực tuyến dựa trên innovation residual, chuyển động và độ tin cậy hình học có cải thiện association và giảm chi phí tuning trên camera mới không?
- **Phương pháp:** Thiết kế Q thích nghi có ràng buộc covariance dương bán xác định, tách process noise khỏi measurement noise và prior vận tốc; so với fixed-Q, adaptive Kalman baselines và ablation từng tín hiệu; đo thêm runtime.
- **Đóng góp kỳ vọng:** Cơ chế thích nghi cụ thể có bằng chứng cải thiện robustness/generalization với chi phí thấp. OFAT hiện tại cho thấy prior `vmax` nhạy hơn `wx/wy` trong các mức đã thử; đây là động lực khảo sát, chưa chứng minh adaptive Q hiệu quả.

### Gap 3 — Calibration uncertainty-aware data association

- **Khoảng trống cần xác minh:** Cách định lượng bất định của chính Homography và sử dụng độ tin cậy phép chiếu trong data association cho camera giao thông cố định; cần phân biệt với các cơ chế đã có của UCMCTrack, EscapeTrack và IMM-JHSE.
- **Research question:** Mô hình hóa calibration uncertainty và điều chỉnh association theo độ tin cậy ground-plane geometry có giảm identity fragmentation/ID switches khi calibration không hoàn hảo không?
- **Phương pháp:** Ước lượng covariance của tham số Homography từ calibration correspondences hoặc bootstrap, lan truyền cùng detection covariance (xấp xỉ bậc nhất nếu thích hợp), xem xét sai số hệ thống tương quan theo thời gian và thử geometry-aware weighting/fallback. So sánh với ground-plane và hybrid-association baselines.
- **Đóng góp kỳ vọng:** Phương pháp uncertainty-aware association có cơ chế mới được phân biệt rõ với prior work, kiểm chứng trên sai số có kiểm soát và camera/dataset độc lập. Công thức lan truyền covariance tự thân không phải novelty.

**Lộ trình:** Gap 1 (empirical study) → Gap 2/3 (methodological research) → khóa luận về robust ground-plane tracking. Không dùng 40 test sequences đã xem để tiếp tục tuning rồi coi chính tập đó là đánh giá độc lập; cần camera-held-out hoặc benchmark mới, parity evaluator, ablation và uncertainty/statistical analysis phù hợp.

---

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
DeepSORT frozen có cấu hình MobileNetV2; lần đầu có thể tải weights. Lượt test so sánh được báo cáo chạy CPU. Hướng dẫn CPU:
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
