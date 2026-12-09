# Báo cáo cuối: UCMCTrack trên UA-DETRAC với detections E10

Ngày thực hiện: 30/11/2026. Báo cáo này là bản tổng hợp cuối của lượt thực nghiệm E10, bổ sung đối chứng trước cải tiến cho [báo cáo bàn giao validation/test trước đó](TRACKING_E10_SINGLECLASS_REPORT.md).

Bổ sung ngày 01/12/2026: phân tích độ nhạy siêu tham số tại mục 4 từ artifacts E10 single-class đã lưu. Không chạy lại train, detection, tracking, tuning hoặc evaluation; không đổi cấu hình đã khóa.

## 1. Kết quả chính và cách hiểu “trước/sau”

Trên cùng 40 test sequences, HOTA tăng **67,519 → 79,022**, IDF1 tăng **70,987 → 87,744**, IDS giảm **15.092 → 296**. HOTA của cả **40/40 sequences** đều tăng. Mức tăng nổi bật nằm ở chất lượng liên kết ID: AssA tăng 17,987 điểm, lớn hơn mức tăng DetA 4,819 điểm.

Đây là hiệu quả **tổng hợp của pipeline cải tiến và cấu hình đã chọn trên validation**. Không gọi toàn bộ mức tăng test là tác động riêng của tuning confidence. Cần phân biệt ba mốc:

| Mốc | Ý nghĩa | Có kết quả nào? |
|---|---|---|
| A — Before | Tracker/Kalman upstream qua adapter UA-DETRAC, tham số khởi đầu, tắt các cải tiến tùy chọn | Test đủ 40 sequences |
| B — Project baseline | Pipeline đồ án đã có CMC, HP, boundary covariance và sửa coasting; confidence 0,10 | Tune-8, Holdout-4 và full val 12 sequences |
| C — After | Pipeline B với cấu hình tốt nhất đã khóa từ validation; confidence 0,40 | Validation và test đủ 40 sequences |

**A → C** đo hiệu quả tổng thể. **B → C** đo phần tuning cuối trên cùng pipeline. Chưa có run B trên test trong bộ đối chứng này, nên không tách phần đóng góp của tuning cuối trên test bằng một phép trừ độc lập.

Before không phải demo MOT17 nguyên bản: vẫn cần adapter detection, homography mặt đường, timeline UA-DETRAC và xuất kết quả. Các file tracker/Kalman trong clone không bị sửa. Bộ tham số khởi đầu cũng không đại diện cho một upstream đã được tuning tối ưu trên UA-DETRAC. Vì vậy không dùng bảng này để khẳng định một thuật toán mới vượt mọi cấu hình UCMCTrack gốc.

![So sánh metric và lỗi](../../outputs/tracking/final_E10_comparison/overall_comparison.png)

## 2. Dữ liệu, điều kiện đối chứng và protocol

- Dataset canonical `outputs/ua_detrac/dataset_v1.1`; detector `outputs/detections_E10-yolo26l-full-masked-rfs_best_nmsTrue`. Không chạy lại YOLO.
- Fixed splits giữ nguyên: train 48, val 12, test 40. Chọn cấu hình trên Tune-8, xác nhận trên Holdout-4; không dùng train để tuning và không thay cấu hình sau khi xem test.
- Test chạy đủ **56.340 frame gốc ở 25 FPS**, trong đó **56.167 frame được chấm**. Frame không có entry XML không được xem là negative; frame XML khai báo rỗng vẫn được chấm. Giữ ID xuyên khoảng thiếu annotation.
- Calibration homography đã reviewed cho đủ 40 test sequences. Hai run dùng cùng ma trận; do đó mức tăng A → C không phải phép đo tác động của việc sửa homography.
- Chấm **một class vehicle**, cùng GT và predictions được lọc theo diện tích phần bbox nhìn thấy nằm trong union ignore ≥ 50%. Không tự lọc GT theo kích thước, occlusion hoặc truncation.
- CLEAR/Identity dùng **IoU 0,7**. HOTA/AssA/DetA lấy trung bình trên dải alpha **0,05–0,95** chuẩn của TrackEval. Score theo thang 0–100; FP/FN/IDS/Frag là count.
- Điểm toàn tập dùng `TrackEval.combine_sequences`, không thay bằng trung bình điểm video. Trung bình video chỉ là thống kê phụ.

[parity_checks.json](../../outputs/tracking/final_E10_comparison/parity_checks.json) xác nhận hai run khớp sequences, detection checksums, metadata, camera matrices, handoff, source-code fingerprints, evaluation fingerprint và protocol. Tất cả output hashes được kiểm tra với manifest. `fix_coasting` là khác biệt tùy chọn thực thi đã ghi nhận, không phải thay code ngầm giữa hai run.

Evaluator dùng TrackEval trong clone với patch NumPy compatibility và patch CLEAR reset trạng thái ở frame rỗng. Patch CLEAR có thể ảnh hưởng Frag và matching; cả hai run đều dùng cùng bản này. Chi tiết ở [UCMC_LOCAL_PATCHES.md](../UCMC_LOCAL_PATCHES.md). Đây là protocol của đồ án, **không phải PR-MOTA benchmark nguyên bản UA-DETRAC**.

Các metric/ngưỡng chính khớp ý định của `notebooks/tracking/04_multi_tracker_test.ipynb`; lượt này chấm qua evaluator UCMC riêng. Chưa xác minh tương đương đầy đủ với `prepare_evaluation.py`, frozen policies và phiên bản TrackEval bên ngoài của DeepSORT/OC-SORT. Bảng cuối này là đối chứng nội bộ UCMC, không thay thế bảng so sánh ba tracker qua cùng evaluator chung.

## 3. Những thay đổi đã thực hiện và chúng giúp gì

| Thành phần | Before A | After C | Động cơ và tác dụng dự kiến |
|---|---|---|---|
| `conf` | 0,10 | 0,40 | Loại nhiều detection chất lượng thấp trước association; có thể giảm FP nhưng cũng làm mất detection yếu |
| `a1`, `a2` | 10, 10 | 40, 40 | Nới ngưỡng cost ghép high/low-score; đây là cost ground-space, không phải IoU |
| `wx`, `wy` | 0,1; 0,1 | 10; 10 | Tăng process noise để bộ lọc bớt quá tự tin vào chuyển động hiện tại |
| `vmax` | 0,5 | 15 | Tăng phương sai vận tốc khởi tạo; phù hợp hơn với khả năng xe di chuyển nhanh trong hệ tọa độ mặt đường |
| HP | Tắt | Bật | Khôi phục các detection đầu track sau khi track được xác nhận; giảm đoạn đầu quỹ đạo bị thiếu |
| CMC | Tắt | Bật | Ước lượng affine nền previous→current để bù chuyển động camera khi dự đoán |
| Boundary covariance | 0 | sigma 10 pixel | Tăng uncertainty trên trục bị cắt ở biên, giảm sự tự tin sai vào điểm đáy bbox không quan sát đầy đủ |
| Coasting correction | Tắt | Bật | Cho unmatched Confirmed track chuyển Coasted và hết hạn theo `max_age` kể cả khi không có cặp low-score association |
| `high_score`, `max_age`, FPS | 0,60; 30; 25 | Giữ nguyên | Không phải nguồn khác biệt của hai run |
| Interpolation, stabilization, horizon shift | Tắt | Vẫn tắt | Không thêm box nội suy hoặc dịch điểm chân theo horizon vào cấu hình cuối |
| Association/class | Một tracker chung, vote class output | Giữ nguyên | Chấm một vehicle class; thay đổi nhãn class đơn thuần không trực tiếp làm tăng metric này |

Trong [KalmanTracker.__init__](../../UCMC/UCMCTrack/tracker/kalman.py), `vmax` đi vào `P_velocity = vmax²/3`, **không phải giới hạn tốc độ cứng**. Từ 0,5 lên 15 làm phương sai vận tốc khởi tạo tăng 900 lần; `wx/wy` điều khiển Q qua mô hình gia tốc. Những thay đổi này cho phép bộ lọc thích nghi với xe di chuyển thay vì liên tục mất ghép và sinh ID mới. Đây là giải thích theo code, không phải ước lượng riêng đóng góp từng tham số trên test.

Các việc hoàn thiện XML/metadata, giữ raw immutable, phân biệt frame chưa annotation và review homography giúp pipeline có dữ liệu nhất quán, có thể audit và phân tích lỗi theo điều kiện cảnh. Chúng là nền tảng của thực nghiệm; do hai run dùng cùng dataset/calibration cuối, bảng này không đo riêng lợi ích trước/sau của từng bản vá data hoặc homography. Chuyển evaluator sang một vehicle class giúp thống nhất mục tiêu so sánh, không tự cải thiện tracker; cả Before và After đều được chấm lại cùng chế độ nên mức tăng trong bảng không xuất phát từ việc đổi class policy giữa hai run.

Các vị trí code quan trọng:

| File/hàm | Trách nhiệm |
|---|---|
| [detections.py — GroundMapper.mapto](../../src/tracking/detections.py) | Điểm đáy giữa bbox, noise upstream, Jacobian covariance và tùy chọn boundary uncertainty |
| [gmc.py — estimate_affine/load_or_estimate_gmc](../../src/tracking/gmc.py) | Sparse optical flow + RANSAC trên nền; mask vùng xe; cache và identity fallback khi ước lượng thất bại |
| [lifecycle.py — update_tracker](../../src/tracking/lifecycle.py) | Sửa vòng đời unmatched Confirmed track khi bật `fix_coasting` |
| [runner.py — run_tracking](../../src/tracking/runner.py) | Chạy đủ timeline, gọi upstream tracker, HP, vote class, ghi CSV/MOT và provenance |
| [tuning.py — tune/confirm_validation](../../src/tracking/tuning.py) | Search validation, chọn theo mean HOTA Tune-8, xác nhận Holdout-4 và khóa cấu hình |
| [evaluation.py — evaluate_run](../../src/tracking/evaluation.py) | Một vehicle class, frame/ignore policy, metric internals và TrackEval combination |
| [common.py — write_json](../../src/tracking/common.py) | Atomic JSON với file tạm riêng và retry PermissionError; giúp resume ổn định, không trực tiếp thay thuật toán |
| [tracking_cases.py — diagnose](../../src/analysis/tracking_cases.py) | Bổ sung class-agnostic reconstruction để phân tích lỗi đúng với evaluator cuối |
| [ucmc_comparison.py](../../src/analysis/ucmc_comparison.py) | Kiểm tra đối chứng, nhóm độ khó/thời tiết/camera và evidence có denominator |

## 4. Tuning validation và phân tích độ nhạy siêu tham số

### 4.1. Nguồn dữ liệu, baseline và cách tính

Phân tích sử dụng đúng bộ **E10 single-class `val_E10_singleclass_v2`**, không trộn kết quả từ `val_E10_tune8_v1`. Nguồn chính: [trials.csv](../../outputs/tracking/val_E10_singleclass_v2/trials.csv), [leaderboard.csv](../../outputs/tracking/val_E10_singleclass_v2/leaderboard.csv), [experiment.json](../../outputs/tracking/val_E10_singleclass_v2/experiment.json), `runs/<config_id>/{run_manifest.json,evaluation/summary.json,evaluation/per_sequence.csv}` và [selection đã khóa](../../outputs/tracking/val_E10_singleclass_v2/frozen_for_test/selection.json). Lịch OFAT lấy từ `experiment.context.variants`; cấu hình từng lượt được đối chiếu bằng `config_id`, vì `trials.csv` không chứa config và role của cấu hình dùng lại có thể khác trong leaderboard.

Đã có **25 slots / 24 cấu hình duy nhất**: 1 baseline, **19 OFAT**, 1 Combination, 3 ablation từng công tắc và 1 slot `ablation_combined_improvements` dùng lại Combination. Mỗi OFAT thay đúng một **nhóm** so với baseline; `a1/a2` và `wx/wy` thay theo cặp, không phải thí nghiệm tách từng trục hoặc từng bước association.

Mốc B (`1c26cd2e11e238e3`) là **project baseline đã cải tiến**, không phải Before A trong bảng test:

```text
conf=0.10, high_score=0.60, a1=a2=40, wx=wy=10,
vmax=15, max_age=30, fps=25,
HP=on, CMC=on, interpolation=off,
boundary_sigma=10, fix_coasting=True, class_mode=shared_vote.
```

Các tùy chọn stabilization/horizon shift vẫn tắt. Mọi ứng viên dùng chung detector E10, calibration, protocol và 8 sequence Tune-8. Metric chấm một class `vehicle`; HOTA/IDF1/MOTA/AssA/DetA trong phần độ nhạy là **trung bình số học điểm từng video**, thang 0–100; FP/FN/IDS/Frag là **tổng count** trên 8 video. CLEAR/Identity dùng IoU 0,7, HOTA/AssA/DetA dùng dải alpha chuẩn 0,05–0,95. Không lấy `combined_HOTA` hoặc điểm full val/test làm mốc trừ cho các lượt OFAT.

| Mốc Tune-8 B | HOTA | IDF1 | AssA | DetA | FP | FN | IDS | Frag |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline | 74,581435 | 83,937615 | 77,668591 | 72,048615 | 12.487 | 5.479 | 114 | 624 |

Với nhóm g, đặt **Sg = {baseline B} ∪ {các OFAT của g}**. Tính trên số lưu đủ chính xác, chỉ làm tròn khi trình bày:

- `ΔHOTA(trial) = HOTA(trial) − HOTA(B)`.
- **Biên độ ảnh hưởng** `R(g) = max HOTA(Sg) − min HOTA(Sg)`.
- **Cải thiện tối đa** `G(g) = max HOTA(Sg) − HOTA(B)`. Giá trị 0 nghĩa là giữ baseline tốt hơn các biến thể đã thử, không phải nhóm không nhạy.

Baseline được đưa vào từng nhóm để định nghĩa cả trường hợp chỉ có một OFAT như `vmax`; nếu chỉ lấy max−min của riêng biến thể đó thì biên độ bằng 0 và bỏ mất đối chứng. CSV vẫn lưu thêm `range_ofat_only` để audit. Chênh lệch score là **điểm**, không phải phần trăm tương đối hay đạo hàm trên mỗi đơn vị tham số.

### 4.2. Xếp hạng độ nhạy của sáu nhóm

Mức **in đậm** là baseline. “Mức tốt nhất” chỉ xét các mức đã chạy, kể cả baseline.

| Hạng | Nhóm | Số OFAT | Các mức khảo sát, gồm baseline | Min HOTA | Max HOTA | Biên độ R | Tăng tối đa G | Mức tốt nhất |
|---|---|---:|---|---:|---:|---:|---:|---|
| 1 | `vmax` | 1 | 0,5; **15** | 66,417 | 74,581 | **8,165** | 0,000 | Giữ 15 |
| 2 | `conf` | 6 | 0,05; **0,10**; 0,15; 0,20; 0,25; 0,30; 0,40 | 73,700 | 76,361 | **2,660** | **+1,779** | 0,40 |
| 3 | `max_age` | 4 | 15; 20; **30**; 45; 60 | 73,362 | 74,948 | **1,586** | **+0,367** | 15 |
| 4 | `high_score` | 3 | 0,40; **0,60**; 0,70; 0,80 | 73,585 | 74,581 | **0,996** | 0,000 | Giữ 0,60 |
| 5 | `a1=a2` | 3 | 20; **40**; 60; 80 | 74,195 | 74,581 | **0,387** | 0,000 | Giữ 40 |
| 6 | `wx=wy` | 2 | 1; 3; **10** | 74,506 | 74,786 | **0,279** | **+0,204** | 3 |

**Nhạy nhất với lựa chọn sai là `vmax`; khả năng tăng thêm lớn nhất từ baseline hiện tại thuộc về `conf`.** Đây là hai nhận xét khác nhau. Không kết luận `wx/wy` ít quan trọng trong mọi cấu hình: chỉ các mức 1/3/10 được thử quanh một baseline đã có `wx=wy=10`, trong khi khoảng thay đổi `vmax` rộng tới 30 lần.

![Xếp hạng độ nhạy và cải thiện tối đa](../../outputs/tracking/final_E10_comparison/sensitivity_analysis/01_sensitivity_ranking.png)

![Điểm OFAT tại các mức đã đo](../../outputs/tracking/final_E10_comparison/sensitivity_analysis/02_ofat_observed_levels.png)

### 4.3. Vì sao `vmax` ảnh hưởng lớn nhất trong khảo sát này?

Đổi **15 → 0,5**, giữ các nhóm khác như B, làm HOTA **74,581 → 66,417** (−8,165), IDF1 **83,938 → 72,660** (−11,277), AssA **77,669 → 66,433** (−11,235), còn DetA chỉ giảm **72,049 → 71,158** (−0,891). IDS tăng **114 → 2.516** (+2.402), FP tăng 150 và FN tăng 652. Vì vậy dấu hiệu nổi bật là mất chất lượng liên kết ID, không đơn thuần thay đổi số detection được giữ.

Theo [KalmanTracker.__init__/distance](../../UCMC/UCMCTrack/tracker/kalman.py), `vmax` khởi tạo `P_velocity = vmax²/3`; hai mức tương ứng **75 và 0,083333**, chênh 900 lần về phương sai. Vận tốc ban đầu bằng 0. Prior quá hẹp có thể khiến Mahalanobis cost lớn khi detection lệch khỏi dự đoán chuyển động, dẫn đến bỏ ghép hoặc sinh ID mới. Cost thực tế còn có `log(det(S))`, nên không suy ra tăng uncertainty luôn làm cost giảm. Số liệu phù hợp với cơ chế này; chưa có association trace của từng OFAT để chứng minh nguyên nhân từng lỗi.

Ảnh hưởng **rất không đồng đều theo sequence**: MVI_63554 giảm **56,136 điểm HOTA**, chiếm **85,94% tổng mức giảm HOTA của 8 video**; MVI_39781 giảm 5,301; MVI_63521 giảm 3,146. MVI_20012 và MVI_20061 không đổi. Độ lệch chuẩn HOTA giữa video tăng **2,780 → 17,126**. MVI_63554 có nhãn rainy/unstable, nhưng một trường hợp này không đủ để quy nguyên nhân cho mưa hay camera rung. Không xem độ lệch chuẩn giữa cảnh là độ bất định của phép chạy lặp.

![vmax: metric liên kết và khác biệt theo sequence](../../outputs/tracking/final_E10_comparison/sensitivity_analysis/03_vmax_identity_and_sequences.png)

### 4.4. Các nhóm còn lại và đánh đổi giữa metric

**`conf`: lợi ích chính từ giảm FP, có chi phí recall.** Điểm HOTA tại các mức 0,05/0,10/0,15/0,20/0,25/0,30/0,40 lần lượt **73,700 / 74,581 / 75,245 / 75,713 / 75,886 / 76,037 / 76,361**. Tăng 0,10 → 0,40 cho ΔHOTA **+1,779**, ΔIDF1 **+2,381**, ΔAssA **+1,445**, ΔDetA **+2,059**; FP **12.487 → 9.695** (−2.792), FN **5.479 → 5.695** (+216), IDS **114 → 109**. HOTA tăng ở **8/8** video, nhưng IDS vẫn tăng ở MVI_63521 (+2) và MVI_63554 (+6). Hạ xuống 0,05 tăng thêm 1.444 FP mà tổng FN không giảm, làm HOTA giảm 0,881 điểm. [runner.py](../../src/tracking/runner.py) lọc detection bằng `conf` trước khi đưa vào tracker, nên số detection nguồn được giữ thay đổi dù YOLO không được train/infer lại. Không có kết quả cho `conf>0,40`; 0,40 là tốt nhất **trong các mức đã thử**, không phải tối ưu toàn cục.

![Đánh đổi confidence và lỗi FP/FN](../../outputs/tracking/final_E10_comparison/sensitivity_analysis/04_confidence_tradeoff.png)

**`max_age`: giữ track lâu hơn không luôn tốt hơn.** Các mức 15/20/30/45/60 cho HOTA **74,948 / 74,885 / 74,581 / 73,933 / 73,362**. 15 tốt hơn B **0,367 điểm**, IDF1 +0,614, AssA +0,596, DetA +0,144, FP −240, FN +6 và IDS −21. Ngược lại, 60 giảm HOTA 1,219, AssA giảm 1,855, FP +703, FN −9 và IDS +68. Tại 25 FPS, 15/30/60 frame tương ứng danh nghĩa 0,6/1,2/2,4 giây. [delete_old_trackers](../../UCMC/UCMCTrack/tracker/ucmc.py) và [coasting correction](../../src/tracking/lifecycle.py) quyết định hết hạn Coasted track; kéo dài cửa sổ giữ thêm ứng viên association, có thể tăng cạnh tranh ghép. Runner không tự xuất bbox dự đoán cho mọi frame chưa ghép, nên không quy FP tăng thành “xuất ghost box ở tất cả frame trống” khi chưa có trace.

**`high_score`: ngưỡng chia high/low khác ngưỡng lọc `conf`.** Giữ `conf=0,10`; 0,40/0,60/0,70/0,80 cho HOTA **74,046 / 74,581 / 74,355 / 73,585**. Theo [data_association/initial_tentative](../../UCMC/UCMCTrack/tracker/ucmc.py), detection high-score được ghép trước và có thể khởi tạo tentative track; low-score phục vụ bước ghép tiếp theo, không khởi tạo mới theo cùng cách. Tăng lên 0,80 giảm FP **5.202** và IDS **48**, nhưng tăng FN **3.560**, giảm AssA **1,268**, DetA **0,786** và HOTA **0,996**. IDF1 lại tăng **0,440**; giảm IDS/FP đơn lẻ không đảm bảo HOTA tốt hơn khi mất nhiều observation. Hạ xuống 0,40 tăng FP **2.149**, giảm FN **379**, nhưng DetA giảm **1,148** và HOTA giảm **0,536**. 0,60 là mức tốt nhất đã khảo sát trên mốc này.

**`a1=a2`: nới cost limit không đồng nghĩa liên kết đúng hơn.** 20/40/60/80 cho HOTA **74,558 / 74,581 / 74,195 / 74,215**. Các ngưỡng đi vào `lapjv(cost_limit=...)` trên cost ground-space, không phải ngưỡng IoU; `a1` còn dùng cho tentative association. Tại 20, HOTA gần B (−0,023) nhưng IDS **+62**. Tại 60, IDS **−60** nhưng AssA **−0,848**, IDF1 **−0,261** và HOTA **−0,387**. Một track giữ cùng ID nhưng nối sai hoặc có observation thiếu cũng có thể làm association metric xấu; vì vậy không suy chất lượng toàn bộ quỹ đạo từ số IDS. Không tách được tác động riêng của `a1` và `a2` trong các lượt thay theo cặp này.

**`wx=wy`: tác động nhỏ và không đơn điệu trong ba mức đã thử.** 1/3/10 cho HOTA **74,506 / 74,786 / 74,581**. [KalmanTracker.__init__](../../UCMC/UCMCTrack/tracker/kalman.py) dùng `Q = G diag(wx, wy) Gᵀ`; đây là process noise, khác measurement covariance R của mapper. Mức 3 tăng HOTA **0,204**, IDF1 **0,347**, AssA **0,296**, DetA **0,119**, FP giảm 114, FN tăng 6, nhưng IDS **tăng 40**. Mức 1 giảm HOTA 0,075 và tăng IDS 81. Không có cơ sở nói noise càng lớn/càng nhỏ luôn càng tốt, hay `wx` quan trọng hơn `wy`; cả hai luôn được thay đồng thời.

### 4.5. Combination: các lợi ích OFAT không cộng cơ học

Combination (`1ad0dc8c5f2afc26`) ghép các mức có HOTA OFAT tốt hơn B: **`conf=0,40`, `wx=wy=3`, `max_age=15`**; giữ `a1=a2=40`, `vmax=15`, `high_score=0,60`, HP/CMC bật và interpolation tắt.

| Mốc Tune-8 | HOTA | IDF1 | AssA | DetA | FP | FN | IDS | Frag |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| B: baseline | 74,581 | 83,938 | 77,669 | 72,049 | 12.487 | 5.479 | 114 | 624 |
| Winner: chỉ đổi `conf=0,40` | **76,361** | **86,318** | **79,114** | 74,108 | 9.695 | **5.695** | **109** | **646** |
| Combination | 76,247 | 86,160 | 78,771 | **74,225** | **9.574** | 5.699 | 144 | 647 |

Combination tăng HOTA **1,666 điểm** so với B nhưng **thấp hơn winner 0,113 điểm**. So với winner, FP giảm thêm 121 và DetA tăng 0,117, nhưng AssA giảm 0,343, IDF1 giảm 0,159, IDS tăng 35, FN tăng 4. Điều này cho thấy một tổ hợp tốt riêng lẻ không bảo đảm tốt khi ghép với các thay đổi khác. Không gán riêng phần giảm của Combination cho noise hoặc tuổi track: hai nhóm đó đổi đồng thời so với winner, và không có lưới factorial để tách tương tác. Cấu hình đã khóa vẫn là winner `a7e561399cb53469`, **`wx=wy=10`, `max_age=30`**, không phải Combination.

### 4.6. Ablation HP, CMC và Interpolation

**Mọi chênh lệch trong bảng sau lấy Combination làm mốc**, không lấy B hay winner. HOTA và các delta score là trung bình Tune-8; count là tổng. Combination có HOTA 76,247360, IDF1 86,159608, AssA 78,770642, DetA 74,224799, FP 9.574, FN 5.699, IDS 144 và Frag 647.

| Lượt so với Combination | HOTA | ΔHOTA | ΔIDF1 | ΔAssA | ΔDetA | ΔFP | ΔFN | ΔIDS | ΔFrag |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| HP tắt | 76,075531 | **−0,171830** | +0,158019 | +0,075276 | −0,411631 | −515 | +601 | −14 | +86 |
| CMC tắt | 76,224385 | **−0,022975** | −0,038625 | −0,035271 | −0,009976 | +6 | −1 | +2 | 0 |
| Interpolation bật | 76,131129 | **−0,116232** | −0,289077 | +0,056485 | −0,271751 | +565 | −129 | −2 | −63 |
| `ablation_combined_improvements` | 76,247360 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

**HP:** bật thay vì tắt giúp HOTA **+0,171830**, chủ yếu đi cùng DetA **+0,411631** và bớt 601 FN/86 Frag. Theo phần `histories/activated` trong [runner.py](../../src/tracking/runner.py), HP khôi phục các observation đầu track khi track đã được kích hoạt. Chi phí là thêm **515 FP, 14 IDS**; IDF1 và AssA của HP bật lại thấp hơn lần lượt **0,158019 và 0,075276 điểm**. Không mô tả HP là cải thiện mọi metric liên kết. Trên từng video, tắt HP làm HOTA tăng ở 3/8 và giảm ở 5/8; lợi ích trung bình có tính đánh đổi theo cảnh.

**CMC:** bật thay vì tắt giúp HOTA **+0,022975**, IDF1 +0,038625, AssA +0,035271, DetA +0,009976; giảm 6 FP và 2 IDS nhưng tăng 1 FN. CMC điều chỉnh vị trí ground-space dự đoán bằng affine nền previous→current. Trong cặp này, tắt CMC làm HOTA MVI_63554 giảm 0,152723, còn MVI_39781 lại tăng 0,011945; ba video không đổi. Đây là mức tác động nhỏ, không đồng đều trên đúng Combination/Tune-8. Không gọi là có ý nghĩa thống kê, không kết luận CMC luôn hữu ích hoặc vô dụng, và không gán mức tăng test A→C cho CMC.

**Interpolation:** bật làm HOTA **−0,116232** dù FN **−129**, IDS **−2**, Frag **−63**; FP lại **+565**, IDF1 −0,289077 và DetA −0,271751. AssA tăng nhẹ 0,056485 không bù được đánh đổi ở DetA. [interpolate_tracks](../../src/tracking/runner.py) nội suy tuyến tính bbox theo track/class có hơn 3 observation, với khoảng cách hai frame đầu mút `1 < gap < max_age`; ở đây `max_age=15`. Việc lấp khoảng trống có thể thêm box không khớp GT theo protocol đã khóa. Trong bộ đã lưu, bật interpolation giảm HOTA ở 6/8 video, tăng ở 2/8. Đây không phải bằng chứng mọi phương pháp nội suy đều kém.

Không công tắc nào tăng HOTA so với Combination, nên slot `ablation_combined_improvements` giữ nguyên config ID **`1ad0dc8c5f2afc26`** và tái sử dụng kết quả. Nó **không phải phép lặp độc lập**, cũng không phải một cấu hình mới tốt hơn. Đây là lý do 25 slots chỉ có 24 cấu hình duy nhất. Không có ablation riêng boundary/coasting hoặc ablation HP/CMC trên chính winner/test trong bộ này.

![Combination và ablation theo đúng mốc đối chiếu](../../outputs/tracking/final_E10_comparison/sensitivity_analysis/05_combination_ablation.png)

### 4.7. Winner đã khóa và xác nhận validation

Tiêu chí chọn giữ nguyên: mean HOTA Tune-8 làm tròn 0,01, rồi mean IDF1/MOTA, ít IDS, độ lệch chuẩn HOTA thấp hơn và các tie-break đã lưu trong code/artifacts. Winner **`a7e561399cb53469` (`conf_040`)** vẫn là cấu hình đã khóa; Holdout không thay đổi lựa chọn. Mỗi cấu hình dùng chung cho mọi sequence và loại xe, chấm một class vehicle.

| Nhóm | Baseline B HOTA | Selected C HOTA | B IDF1 | C IDF1 | Cách tổng hợp |
|---|---:|---:|---:|---:|---|
| Tune-8 | 74,581 | 76,361 | 83,938 | 86,318 | Trung bình video |
| Holdout-4 | 81,001 | 82,018 | 92,144 | 93,126 | Trung bình video |
| Full val 12 | 78,929 | 80,439 | 88,020 | 89,942 | TrackEval combined |

Giữa B và C, **chỉ `conf` đổi 0,10 → 0,40**. Trên full val đã lưu, FP giảm **17.014 → 12.733** (−4.281), FN tăng **8.951 → 9.295** (+344), IDS giảm **115 → 110**, nhưng Frag tăng **860 → 897**. HOTA tăng **1,510 điểm**; MOTA tăng **77,598 → 80,984**. Đây là đối chiếu xác nhận đã có, không phải chạy lại toàn bộ 19 OFAT trên full val. Không có bảng độ nhạy cho mọi ứng viên trên Holdout-4 hoặc test trong phân tích này.

### 4.8. Bảng đủ 19 OFAT và artifacts để làm slide

Mọi delta trong bảng này so với **B**, không so với các ablation. Số score làm tròn 3 chữ số; count giữ nguyên. Các mức tham số khác baseline được ghi trong cột “Thay đổi”.

| Role | Thay đổi | HOTA | ΔHOTA | ΔIDF1 | ΔAssA | ΔDetA | ΔFP | ΔFN | ΔIDS |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| conf_005 | conf=0,05 | 73,700 | −0,881 | −0,729 | −0,607 | −1,120 | +1.444 | 0 | +8 |
| conf_015 | conf=0,15 | 75,245 | +0,664 | +1,012 | +0,779 | +0,540 | −695 | +6 | −5 |
| conf_020 | conf=0,20 | 75,713 | +1,132 | +1,436 | +0,974 | +1,263 | −1.572 | +30 | −6 |
| conf_025 | conf=0,25 | 75,886 | +1,304 | +1,618 | +1,047 | +1,531 | −1.910 | +53 | −7 |
| conf_030 | conf=0,30 | 76,037 | +1,456 | +1,892 | +1,116 | +1,752 | −2.255 | +98 | −9 |
| conf_040 | conf=0,40 | 76,361 | +1,779 | +2,381 | +1,445 | +2,059 | −2.792 | +216 | −5 |
| high_040 | high_score=0,40 | 74,046 | −0,536 | −0,806 | +0,112 | −1,148 | +2.149 | −379 | +12 |
| high_070 | high_score=0,70 | 74,355 | −0,227 | +0,279 | −0,255 | −0,187 | −1.171 | +697 | −20 |
| high_080 | high_score=0,80 | 73,585 | −0,996 | +0,440 | −1,268 | −0,786 | −5.202 | +3.560 | −48 |
| a_020 | a1=a2=20 | 74,558 | −0,023 | +0,014 | +0,032 | −0,053 | −4 | +8 | +62 |
| a_060 | a1=a2=60 | 74,195 | −0,387 | −0,261 | −0,848 | +0,067 | −112 | −45 | −60 |
| a_080 | a1=a2=80 | 74,215 | −0,367 | −0,291 | −0,738 | −0,011 | −82 | −45 | −64 |
| w_001 | wx=wy=1 | 74,506 | −0,075 | −0,126 | −0,316 | +0,194 | −241 | +5 | +81 |
| w_003 | wx=wy=3 | 74,786 | +0,204 | +0,347 | +0,296 | +0,119 | −114 | +6 | +40 |
| vmax_005 | vmax=0,5 | 66,417 | −8,165 | −11,277 | −11,235 | −0,891 | +150 | +652 | +2.402 |
| age_015 | max_age=15 | 74,948 | +0,367 | +0,614 | +0,596 | +0,144 | −240 | +6 | −21 |
| age_020 | max_age=20 | 74,885 | +0,304 | +0,407 | +0,481 | +0,135 | −179 | +1 | −18 |
| age_045 | max_age=45 | 73,933 | −0,648 | −0,813 | −0,945 | −0,361 | +505 | −14 | +43 |
| age_060 | max_age=60 | 73,362 | −1,219 | −1,595 | −1,855 | −0,608 | +703 | −9 | +68 |

Thư mục [sensitivity_analysis](../../outputs/tracking/final_E10_comparison/sensitivity_analysis) chứa [bảng OFAT đủ chính xác](../../outputs/tracking/final_E10_comparison/sensitivity_analysis/ofat_trials.csv), [xếp hạng nhóm](../../outputs/tracking/final_E10_comparison/sensitivity_analysis/group_sensitivity.csv), [Combination/ablation](../../outputs/tracking/final_E10_comparison/sensitivity_analysis/combination_ablation.csv), [delta từng video](../../outputs/tracking/final_E10_comparison/sensitivity_analysis/per_sequence_deltas.csv) và [audit nguồn](../../outputs/tracking/final_E10_comparison/sensitivity_analysis/audit.json).

Có **5 chart 16:9, PNG 2880×1620 và SVG vector**, font tiêu đề Faustina, nội dung Be Vietnam Pro; ký hiệu dùng font fallback khi cần. [PDF năm chart](../../outputs/tracking/final_E10_comparison/sensitivity_analysis/sensitivity_slide_charts.pdf) thuận tiện xem/chọn ảnh. Chart 01/03/05 phù hợp trình bày kết luận chính; 02/04 để giải thích mức tham số và precision/recall. Không thêm script hoặc notebook vào repo để tạo phần bổ sung này.

### 4.9. Hạn chế và cách phát biểu khi bảo vệ

- **Đây là độ nhạy hữu hạn quanh B trên Tune-8**, không phải thứ hạng quan trọng nội tại của siêu tham số. Các nhóm có số mức, đơn vị và độ rộng khảo sát khác nhau; `vmax` chỉ có hai mức cách xa nhau. Không chuẩn hóa thành đạo hàm, không suy ra giá trị chưa đo hoặc tối ưu toàn cục.
- OFAT cố định các nhóm khác và không đo đầy đủ tương tác; Combination chỉ là một tổ hợp đã chạy. Các cặp `a1/a2`, `wx/wy` không cho phép suy tác động riêng từng biến. Không có ablation độc lập boundary/coasting trong bộ này.
- HOTA của `vmax` bị chi phối mạnh bởi một sequence; HP/CMC/interpolation cũng có video tăng, video giảm. Không quy tác động cho weather/camera hoặc mọi tình huống che khuất chỉ từ số tổng hợp.
- Không có lặp nhiều seed hoặc nhiều lần chạy độc lập để ước lượng sai số và ý nghĩa thống kê. Slot dùng lại cache không tăng cỡ mẫu. Khác biệt nhỏ như CMC **0,023 điểm** là chênh lệch quan sát trong cặp đã lưu, không phải bảo đảm tổng quát.
- Score trung bình video khác TrackEval combined; số IDS ở IoU 0,7 không đồng nhất AssA/HOTA trên dải alpha. Giảm IDS/FP hoặc tăng IDF1 đơn lẻ không đủ kết luận HOTA tăng. DetA tracking thay đổi không đồng nghĩa detector E10 được cải thiện.
- Không dùng runtime đã cache để xếp hạng tốc độ; thời gian lưu gồm trạng thái cache/điều kiện chạy khác nhau. Tuning/holdout/test đã từng được xem trong lịch sử đồ án; không trình bày như bộ kiểm chứng hoàn toàn chưa sử dụng.
- Đã đối chiếu 24 cấu hình với summary/per-sequence metrics lưu sẵn, cùng evaluation fingerprint và 8 video; kiểm tra checksum các artifacts nguồn và file cấu hình/selection đã khóa trước/sau. **Không gọi lại evaluator, tracker hoặc tuner**, không dùng bảng độ nhạy để thay winner sau khi xem test.

Cách nói ngắn trên slide: **“Trong các mức đã khảo sát trên Tune-8, `vmax` nhạy nhất khi đặt prior vận tốc quá hẹp; tăng `conf` lên 0,40 đem lại cải thiện thêm lớn nhất. Combination không vượt OFAT winner. HP và CMC có lợi HOTA trong đúng cặp ablation, còn interpolation tạo đánh đổi FP/FN bất lợi cho HOTA; các kết luận đều phụ thuộc baseline và phạm vi thử.”**

## 5. Kết quả test cuối: TrackEval combined

| Metric | Before A | After C | Chênh lệch |
|---|---:|---:|---:|
| HOTA | 67,519 | 79,022 | +11,503 điểm |
| IDF1 | 70,987 | 87,744 | +16,757 điểm |
| MOTA | 73,985 | 82,437 | +8,453 điểm |
| AssA | 63,443 | 81,430 | +17,987 điểm |
| DetA | 72,312 | 77,131 | +4,819 điểm |
| FP | 52.964 | 45.413 | −7.551 (−14,26%) |
| FN | 94.822 | 64.249 | −30.573 (−32,24%) |
| IDS | 15.092 | 296 | −14.796 (−98,04%) |
| Frag | 17.790 | 4.443 | −13.347 (−75,03%) |

AssA/IDF1 tăng mạnh đồng thời IDS/Frag giảm cho thấy quỹ đạo giữ ID liên tục hơn. DetA cũng tăng dù detector giữ nguyên: tracking quyết định detection nào được xuất thành track, HP phục hồi các observation đầu track và cấu hình association thay đổi số observation được giữ. Vì thế DetA của tracking thay đổi không đồng nghĩa đã cải thiện model YOLO.

MOTA giảm sai số tổng hợp từ FP, FN, IDS. Confidence cao hơn một mình có thể tăng FN như đã thấy trên validation; tuy nhiên A → C còn thay đổi vận tốc/noise/association/HP/lifecycle, nên FN toàn pipeline trên test vẫn giảm. Hai nhận xét này không mâu thuẫn.

Mean HOTA video: **64,369 → 79,703**; độ lệch chuẩn HOTA: **15,486 → 8,133**. Đây là thống kê phụ, không thay thế combined HOTA 67,519/79,022. Các cửa sổ cục bộ vẫn có thể xấu đi dù HOTA của cả 40 video tăng.

### 5.1. Độ khó tracking từ toolkit

| Nhóm | Sequences | Before HOTA | After HOTA | Tăng | Before IDF1 | After IDF1 |
|---|---:|---:|---:|---:|---:|---:|
| Easy | 10 | 69,791 | 85,258 | +15,467 | 72,198 | 94,574 |
| Medium | 19 | 68,673 | 78,978 | +10,305 | 73,828 | 88,297 |
| Hard | 10 | 64,039 | 73,968 | +9,929 | 64,960 | 80,818 |
| Chưa phân nhóm: MVI_40711 | 1 | 43,851 | 72,500 | +28,649 | 38,051 | 80,771 |

Danh sách difficulty tracking có một sequence chưa phân nhóm; không tự gán vào medium. Hệ nhóm detection khác hệ tracking. Bảng này dùng tracking, membership và source hashes ở [group_membership.json](../../outputs/tracking/final_E10_comparison/group_membership.json).

### 5.2. Thời tiết và camera

| Nhóm | Sequences | Before HOTA | After HOTA | Tăng |
|---|---:|---:|---:|---:|
| Cloudy | 11 | 70,200 | 80,723 | +10,523 |
| Night | 12 | 65,614 | 79,736 | +14,122 |
| Rainy | 9 | 68,058 | 76,479 | +8,421 |
| Sunny | 8 | 62,243 | 79,761 | +17,518 |
| Camera stable | 31 | 69,803 | 80,407 | +10,604 |
| Camera unstable | 9 | 57,685 | 73,372 | +15,687 |

Sau cải tiến, camera unstable vẫn thấp hơn stable khoảng **7,035 điểm HOTA**; rainy là nhóm thời tiết có combined HOTA thấp nhất. Nhóm unstable cải thiện nhiều hơn stable phù hợp với mục đích bù camera/chuyển động, nhưng các nhóm khác nhau về cảnh và các tùy chọn cùng thay đổi, nên đây chưa phải bằng chứng nhân quả riêng cho CMC. Val thiếu cloudy nhưng cấu hình vẫn được chọn chỉ bằng val; điểm cloudy trên test không được dùng để điều chỉnh lại.

### 5.3. Runtime

Tổng `runtime_seconds` đã lưu: Before **2.305,731 giây** (~38,43 phút), After **2.126,271 giây** (~35,44 phút). Không kết luận After nhanh hơn 7,8% từ hai số này: After sử dụng cache CMC có phần được tính trước song song, và các lượt chạy không phải benchmark end-to-end được kiểm soát đồng nhất. Không đưa FPS từ cache vào bảng so tốc độ với DeepSORT/OC-SORT.

## 6. Phân tích lỗi từ notebook đã chạy

Notebook tái dựng matching một vehicle class và đối chiếu **80 cặp run–sequence**. Cả FP/FN/IDS/Frag đều khớp TrackEval; frame không annotation được giữ để xem nhưng không chấm. [metric_count_checks.csv](../../outputs/tracking/final_E10_comparison/case_analysis/metric_count_checks.csv) là bằng chứng kiểm tra. Hình dưới và GIF dùng cùng frame/scale: Before bên trái, After bên phải.

### 6.1. Lỗi tập trung ở đâu?

Các video còn yếu nhất theo HOTA After: `MVI_40761` **54,471**, `MVI_39501` **64,761**, `MVI_40864` **66,380**, `MVI_39511` **67,441**, `MVI_40763` **67,958**. `MVI_40761` có 69/296 IDS (~23,31%); `MVI_40864` có 9.793/64.249 FN (~15,24%). Đây là nơi ưu tiên đọc frame, không phải căn cứ để đặt tham số riêng cho test.

| Chiều phân tích | Nhóm | Scored GT observations | Before FN rate | After FN rate |
|---|---|---:|---:|---:|
| Chiều cao bbox | <25 pixel | 22.912 | 30,26% | 27,64% |
| Chiều cao bbox | 25–49 pixel | 274.500 | 20,19% | 14,89% |
| Chiều cao bbox | 50–99 pixel | 222.743 | 11,43% | 6,11% |
| Chiều cao bbox | ≥100 pixel | 105.930 | 6,60% | 3,25% |
| XML overlap region | Có khai báo | 214.109 | 17,07% | 14,09% |
| XML overlap region | Không khai báo | 411.976 | 14,15% | 8,27% |
| Biên ảnh | Chạm biên trong 2 pixel | 106.230 | 10,03% | 6,81% |
| Biên ảnh | Trong ảnh | 519.855 | 16,19% | 10,97% |

FN rate = FN/scored GT observations sau policy ignore, không phải tỷ lệ trên số track. Các bin kích thước chỉ dùng phân tích, không loại GT. Nhóm 25–49 pixel tạo **40.861 FN (~63,60% tổng FN)**; xe <25 pixel có miss rate cao nhất. Nhóm có XML overlap có miss rate cao hơn nhóm không khai báo overlap; chưa suy ra quan hệ đơn điệu theo mức occlusion vì chưa chia theo diện tích union overlap.

Không ép dữ liệu theo giả thuyết “biên ảnh luôn khó nhất”: trong bảng này, nhóm chạm biên có FN rate thấp hơn interior. Kích thước xe và nội dung cảnh là biến gây nhiễu. Tương tự, truncation nonzero có FN rate 7,97%, thấp hơn zero/missing 10,63%; không có bằng chứng từ bảng này để gọi truncation là nguyên nhân chính hoặc tự lọc nhóm đó.

![Bối cảnh lỗi](../../outputs/tracking/final_E10_comparison/case_analysis/error_context.png)

### 6.2. FN đến từ detection, confidence hay output tracking?

Với mỗi FN, kiểm tra **có bbox detection nào** cùng frame đạt IoU ≥0,7 với GT không, rồi kiểm tra confidence của bbox đó. Không chạy lại detector, không NMS lại và không sửa nhãn.

| Bối cảnh FN | Before | After | Tỷ trọng trong FN After |
|---|---:|---:|---:|
| Không có bbox trong CSV export đạt IoU 0,7 | 48.545 | 48.545 | 75,56% |
| Có bbox đạt IoU nhưng chỉ ở dưới ngưỡng confidence của run | 2.046 | 10.618 | 16,53% |
| Có bbox đạt cả IoU và confidence, nhưng GT vẫn là FN trong matching cuối | 44.231 | 5.086 | 7,92% |

Diễn giải:

- Phần FN có bbox đủ IoU/confidence giảm mạnh **44.231 → 5.086**, phù hợp với việc pipeline xuất/giữ quỹ đạo hiệu quả hơn. Nhóm này không đồng nghĩa hoàn toàn với lỗi association: một bbox có thể cạnh tranh với GT khác, bị ignore policy, chưa đủ điều kiện confirmation hoặc được ghép theo continuity ưu tiên.
- Confidence 0,40 để lại nhiều trường hợp chỉ có bbox yếu hơn, nên nhóm “below confidence” tăng. Đó là chi phí recall đã thấy từ validation, không phải lý do hạ confidence theo điểm test.
- **48.545 FN** không có bbox export đạt ngưỡng vị trí cần thiết. Khi hai run đều xuất lại bbox detector và không interpolation, chỉ tuning association sẽ không tự tạo ra bbox đạt IoU đó. CSV đã có export floor; không kết luận detector chưa export hoàn toàn không có prediction trước ngưỡng export.

Đây là kiểm tra **availability theo từng GT**, không phải detector recall ghép một-một, không đo trực tiếp chất lượng YOLO toàn tập. “Không có bbox đủ IoU” gồm cả bỏ sót và localization chưa đủ chính xác.

### 6.3. Trường hợp cải thiện rõ: MVI_39271, frame 26–150

126 GT observations trong cửa sổ; coverage annotation 96,8%. Before: **19 FP, 68 FN, 31 IDS**, local F1 **0,571**. After: **23 FP, 0 FN, 0 IDS**, local F1 **0,916**. Error/GT giảm **0,937 → 0,183**.

Ảnh frame 69 cho thấy xe xanh ở Before đổi ID `21→22`, trong khi After còn `P1` cho xe đó. Frame 150, xe bạc bị FN ở Before nhưng có bbox matched ở After. Cảnh xe chạy ngang có thay đổi vị trí rõ giữa các frame; kết quả phù hợp với việc mô hình chuyển động/association bớt quá chặt và HP giữ thêm observation. Không quy toàn bộ 68 FN/31 IDS được giảm cho một tham số duy nhất; FP trong cửa sổ này còn tăng 4.

![Cải thiện rõ](../../outputs/tracking/final_E10_comparison/case_analysis/largest_gain.png)

[GIF so sánh cửa sổ cải thiện](../../outputs/tracking/final_E10_comparison/case_analysis/largest_gain.gif).

### 6.4. Thành công ổn định: MVI_40742, frame 851–975

1.625 GT observations; **cả hai run** đều 0 FP/FN/IDS và local F1=1,0. Hình có nhiều bus/car gần nhau nhưng các bbox được ghép ổn định. Đây là trường hợp hệ thống hoạt động tốt, **không phải bằng chứng riêng về mức tăng do tuning**, và F1 cửa sổ không phải HOTA=100 của cả video.

[Hình cửa sổ tốt](../../outputs/tracking/final_E10_comparison/case_analysis/best_window.png).

### 6.5. Cửa sổ vẫn xấu nhất: MVI_40711, frame 826–950

297 GT observations. Before: **492 FP, 36 FN, 0 IDS**. After: **369 FP, 73 FN, 0 IDS**. Local F1 chỉ tăng **0,497 → 0,503**, error/GT vẫn cao **1,488**. Tỷ số có thể lớn hơn 1 vì số FP không bị giới hạn bởi số GT.

Ảnh cho thấy box đỏ phía dưới phải bao phần mặt đường không ghép được GT, lặp lại ở nhiều frame; đồng thời GT xe tải `G3` gần mép dưới bị bỏ sót ở After (ví dụ frame 857) dù Before có match ở frame đó. Như vậy lỗi chính ở cửa sổ này là **FP kéo dài và recall cục bộ**, không phải đổi ID. Nhiều bbox xám vùng xa đã được loại khỏi scoring; không nên đánh giá bằng số box nhìn thấy trên overlay mà bỏ qua policy.

![Cửa sổ xấu nhất](../../outputs/tracking/final_E10_comparison/case_analysis/worst_window.png)

[GIF cửa sổ xấu](../../outputs/tracking/final_E10_comparison/case_analysis/worst_window.gif), [timeline lỗi](../../outputs/tracking/final_E10_comparison/case_analysis/error_timeline.png).

### 6.6. Một đoạn giảm chất lượng: MVI_39361, frame 1176–1300

256 GT observations. FN=0 và IDS=0 ở cả hai, nhưng FP tăng **13 → 27**; local F1 giảm **0,975 → 0,950**. Ảnh có bbox đỏ ở xe đang rời mép trái dưới. Giữ nhiều observation hơn có thể kéo dài các output không được GT nhận tại ngưỡng/policy này. Không thể gọi mọi observation được khôi phục là có lợi chỉ vì mean HOTA tăng.

[Hình cửa sổ giảm chất lượng](../../outputs/tracking/final_E10_comparison/case_analysis/largest_regression.png).

Kiểm tra nguồn gốc output HP trên toàn test: **3.195 scored observations** có trong final tracks nhưng không có trong raw tracks trước HP. Trong matching cuối, **1.707 là TP thường, 139 là observation có IDS, 1.349 là FP**. Như vậy HP thực sự khôi phục các observation được ghép GT, đồng thời có chi phí FP. Đây là audit nguồn gốc observation, không phải phép ablation metric: xóa các hàng này có thể thay đổi matching/continuity về sau, nên không suy ra FN sẽ tăng đúng 1.846 hoặc IDS sẽ giảm đúng 139 khi tắt HP.

Trong riêng cửa sổ `MVI_39361` ở trên, **không có scored observation nào được HP khôi phục**. Vì vậy không quy 14 FP tăng thêm ở cửa sổ đó cho HP. Cần trace và ablation trên validation để phân biệt tác động của association, ngưỡng confidence và lifecycle. Dữ liệu ở [hp_observation_audit.csv](../../outputs/tracking/final_E10_comparison/case_analysis/hp_observation_audit.csv).

### 6.7. FP và FN cùng một xe: localization sát ngưỡng

`MVI_40761`, frame 17: prediction `P8` có confidence **0,823242**, nhưng IoU với `G1` chỉ **0,695793**, dưới 0,7. Theo metric, prediction là FP và GT là FN dù nhìn bằng mắt thấy bbox gần đúng chiếc xe đỏ. Bbox export tốt nhất cho GT đó cũng chỉ đạt IoU 0,695793, nên đây không phải tình huống chỉ cần ghép ID là sửa được. Giữ ngưỡng 0,7 đã khóa; không hạ ngưỡng trên test để “sửa” điểm.

![FP/FN sát ngưỡng](../../outputs/tracking/final_E10_comparison/case_analysis/closeup_fp.png)

### 6.8. IDS vẫn còn sau che khuất/mất match ngắn

`MVI_40761`, GT5: `P6` được ghép đến frame 189, có **7 FN liên tiếp frame 190–196**, rồi ghép `P27` ở frame 197 (IoU 0,754482), tạo một IDS và fragmentation. Ảnh close-up có hai xe sáng màu chồng lấn nhau; đó là bằng chứng trực quan phù hợp với một tình huống che khuất/cạnh tranh box. Chưa có association trace để kết luận chính xác nhánh cost nào đã loại track cũ.

![IDS còn lại](../../outputs/tracking/final_E10_comparison/case_analysis/closeup_ids.png)

[Ba frame bằng chứng IDS](../../outputs/tracking/final_E10_comparison/case_analysis/identity_switch_evidence.png). Track ID trước/sau là ID nội bộ của từng run, không so giá trị số ID giữa hai run như một metric.

## 7. Hướng phát triển

Các hướng dưới đây dành cho vòng phát triển tiếp theo. Giữ test hiện tại làm kết quả cuối đã báo cáo; chỉ chọn tham số/mô hình trên train/validation hoặc một development split mới xác định trước.

| Ưu tiên | Hướng làm | Bằng chứng dẫn tới đề xuất | Cách đánh giá |
|---|---|---|---|
| 1 | Cải thiện recall và localization của detector trên xe nhỏ, mưa/đêm; cân nhắc độ phân giải hoặc crop/tiling và fine-tune phù hợp | 75,56% FN After không có bbox export đạt IoU 0,7; xe <25 pixel miss rate 27,64%; 25–49 pixel tạo 63,60% FN | Train/val cố định, đo recall theo size và IoU 0,7, sau đó chấm tracking với cùng protocol |
| 2 | Thử chính sách sử dụng detection yếu có kiểm soát, phân biệt ngưỡng khởi tạo track với ngưỡng duy trì track | 16,53% FN chỉ có bbox dưới confidence 0,40; confidence cao giảm FP nhưng làm tăng một phần FN | Ablation trên val, so HOTA/IDF1 cùng FP/FN/Frag; không sweep dưới export floor của CSV hiện tại |
| 3 | Kiểm tra association trace qua các khoảng mất match, thêm appearance hoặc mô hình chuyển động phù hợp hơn nếu cần | 296 IDS còn lại, ví dụ GT5 mất 7 frame rồi nhận ID mới; camera unstable còn thấp hơn stable | Phân tích cost/gating trên val, ablation giữ detector/calibration cố định; appearance có thể cần trích feature ảnh nhưng không nhất thiết chạy detector lại |
| 4 | QC projection/uncertainty và độ tin cậy CMC theo frame | Camera unstable HOTA 73,372; homography vẫn dựa trên prior/điểm chọn tay | Kiểm tra conditioning, footpoint, grid/scale ở val; thêm quality gate CMC trên val; báo rõ fail/fallback rate |
| 5 | Kiểm soát HP, confirmation và các FP kéo dài | Cửa sổ MVI_40711 còn 369 FP; MVI_39361 tăng FP cục bộ; HP có thể phục hồi cả match lẫn FP | So HP on/off trên val cùng một cấu hình; audit observation origin và thời điểm xuất track; không thêm ROI theo GT test |
| 6 | Chạy ablation riêng từng cải tiến và benchmark runtime có kiểm soát | A→C thay nhiều yếu tố; CMC/HP ablation hiện chỉ trên numeric combo, chưa có boundary/coasting riêng trong lượt cuối | Các cặp val chỉ khác một thành phần, cùng cold/warm cache, số thread, images và thời gian gồm cả CMC |
| 7 | Đưa predictions ba tracker qua một evaluator chung đã đối chiếu parity | Notebook 04 còn dùng luồng preparation/frozen policy bên ngoài | So GT sau lọc, frame map, ignore output, TrackEval version/patch và từng metric trên cùng predictions; không cần chạy detector/tracker lại |

Những hướng có thể bắt đầu **không chạy lại detection**: audit cost/gating, ablation lifecycle/HP/boundary/CMC, chính sách detection yếu trong phạm vi export hiện có, QC homography và đối chiếu evaluator chung. Hướng tăng recall/localization nguồn cần thay đổi hoặc chạy lại detector ở vòng sau. Bảng đề xuất không phải tuyên bố các thay đổi đó chắc chắn tăng điểm; phải kiểm chứng trên validation.

## 8. Chạy lại trước/sau và notebook

Không cần chạy lại detection hoặc tuning để tái tạo đối chứng này. Cần code hiện tại, Python environment trong `requirements-tracking.txt`, dataset canonical/images, detection E10, clone `UCMC/UCMCTrack`, `frozen_for_test` và test `selection_lock.json` đã bàn giao. Calibration phải khớp checksum của selection.

PowerShell tại thư mục gốc repo:

```powershell
# Chỉ chạy reference Before; resume nếu provenance/checksum vẫn khớp.
.\.venv-tracking\Scripts\python.exe -u -X utf8 scripts/tracking/run_ucmc_comparison.py --stage run --variant before

# Chỉ chạy After bằng cấu hình frozen; tự bật fix_coasting theo phiên bản này.
.\.venv-tracking\Scripts\python.exe -u -X utf8 scripts/tracking/run_ucmc_comparison.py --stage run --variant after

# Chấm cả hai predictions đã lưu, kiểm tra input parity và tạo bảng so sánh.
.\.venv-tracking\Scripts\python.exe -u -X utf8 scripts/tracking/run_ucmc_comparison.py --stage evaluate

# Tái dựng evidence lỗi; có cache từng sequence và tqdm.
.\.venv-tracking\Scripts\python.exe -u -X utf8 scripts/tracking/run_ucmc_comparison.py --stage analyze
```

Muốn chạy sạch sang thư mục mới mà giữ kết quả hiện tại:

```powershell
.\.venv-tracking\Scripts\python.exe -u -X utf8 scripts/tracking/run_ucmc_comparison.py --stage all --before outputs/tracking/reproduce_before --after outputs/tracking/reproduce_after/run --output outputs/tracking/reproduce_comparison
```

CLI này không chọn tham số, không đọc điểm test để thay cấu hình. `upstream_test.yaml` lưu cấu hình Before; After đọc `selection.json` trong frozen validation. Không dùng `--fix-coasting` thủ công cho Before. File selection/calibration/handoff được kiểm tra trước khi chạy. Khi chuyển máy/hệ điều hành, dùng thư mục output mới để tránh tái sử dụng manifest có absolute paths của máy cũ.

Notebook:

1. [04_ucmc_before_after_test.ipynb](../../notebooks/tracking/04_ucmc_before_after_test.ipynb): khai báo đường dẫn, hai cờ `RUN_BEFORE`/`RUN_AFTER`, đánh giá và so sánh. Mặc định hai cờ False để không vô tình chạy tracking lại.
2. [03_tracking_case_analysis.ipynb](../../notebooks/tracking/03_tracking_case_analysis.ipynb): chạy reconstruction, bảng lỗi, static figures, widget xem đồng bộ và GIF. Dùng một vehicle class khớp evaluator cuối.
3. Bản đã chạy và có outputs: [04 executed](../../outputs/tracking/final_E10_comparison/notebooks/04_ucmc_before_after_test.ipynb), [03 executed](../../outputs/tracking/final_E10_comparison/notebooks/03_tracking_case_analysis.ipynb).

Trên Colab: mount Drive, giải nén project/data/detections và đặt `UA_DETRAC_PROJECT` trước cell setup. Có thể override `UA_DETRAC_DATASET`, `UA_DETRAC_DETECTIONS`, `UCMC_BEFORE`, `UCMC_AFTER`, `UCMC_COMPARISON`. Ảnh phải truy cập được từ dataset; absolute image links cũ của Windows cần được tạo lại hoặc thay bằng thư mục ảnh hợp lệ. Notebook dùng code/comment/Markdown tiếng Anh. Lượt này được thực thi trên local Windows; chưa thực thi trực tiếp trên Colab.

## 9. Artifacts và giới hạn kết luận

- Before: `outputs/tracking/test_E10_upstream_v1/{tracks,mot,evaluation,run_manifest.json}`.
- After: `outputs/tracking/test_E10_singleclass_v2/run/{tracks,mot,evaluation,run_manifest.json}`.
- So sánh: `outputs/tracking/final_E10_comparison/{overall.csv,groups.csv,per_sequence_comparison.csv,parity_checks.json}`.
- Phân tích: `case_analysis` dưới thư mục so sánh, gồm events/frames/tracks theo sequence, window diagnostics, GT attribute strata và FN detection context.
- Cấu hình/tuning: `configs/tracking/upstream_test.yaml`, `outputs/tracking/val_E10_singleclass_v2/{leaderboard.csv,frozen_for_test}`.

Kiểm thử lượt cuối: **5 tests phân tích đạt**, gồm frame gaps/empty frames, class zero, ignore union, class mismatch trong chế độ aware, class-agnostic continuity và phân biệt detection export/eligible. Hai notebook được thực thi bằng interpreter `.venv-tracking`; FP/FN/IDS/Frag của 80 cặp run–sequence khớp, các source/output checksums và liên kết artifact được kiểm tra. Bản kiểm thử tracking trước đó có 81 tests đạt; source tracker/evaluator không đổi trong lượt viết báo cáo này.

Thư mục bàn giao Drive: [UCMCTrack E10](https://drive.google.com/drive/folders/11i-VSQWqPrC2Jq2jJXzDGGiju7JMmliy). Gói Before, gói report/code/analysis, gói notebook đã thực thi và gói After được giữ riêng để mỗi file dưới giới hạn upload 100 MiB; giải nén theo đường dẫn trong ZIP vào cùng project để mở các liên kết ảnh/notebook. Không kèm raw images hoặc detection CSV nguồn trong các gói kết quả này.

Không có test-time tuning hoặc chạy lại detector trong lượt này. Test/holdout đã từng được xem trong lịch sử đồ án; không mô tả chúng là dữ liệu hoàn toàn chưa từng sử dụng. Các camera priors vẫn có sai số vật lý dù đã reviewed. Ablation HP/CMC/interpolation hiện có trên Combination đã được lượng hóa tại mục 4.6; chưa có ablation độc lập boundary/coasting hoặc HP/CMC trên winner. Các kiểm chứng bổ sung và đối chiếu evaluator chung là hướng cho vòng nghiên cứu tiếp theo, không được thực hiện trong lần phân tích độ nhạy này. Không dùng kết quả test này để tiếp tục chọn cấu hình rồi báo cáo cùng nó như một test độc lập.
