# Báo cáo cuối: UCMCTrack trên UA-DETRAC với detections E10

Ngày thực hiện: 30/11/2026. Báo cáo này là bản tổng hợp cuối của lượt thực nghiệm E10, bổ sung đối chứng trước cải tiến cho [báo cáo bàn giao validation/test trước đó](TRACKING_E10_SINGLECLASS_REPORT.md).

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

Các metric/ngưỡng chính khớp ý định của `notebooks/04_multi_tracker_test.ipynb`; lượt này chấm qua evaluator UCMC riêng. Chưa xác minh tương đương đầy đủ với `prepare_evaluation.py`, frozen policies và phiên bản TrackEval bên ngoài của DeepSORT/OC-SORT. Bảng cuối này là đối chứng nội bộ UCMC, không thay thế bảng so sánh ba tracker qua cùng evaluator chung.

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

## 4. Phần tăng do tuning cuối: bằng chứng trên validation

Hoàn thành **25 slots, 24 cấu hình khác nhau**. Cấu hình được chọn là `a7e561399cb53469` (`conf_040`); Holdout không thay đổi lựa chọn. Các ứng viên dùng chung cấu hình trên mọi sequence và mọi loại xe. Tiêu chí chọn là mean HOTA Tune-8 làm tròn 0,01, rồi mean IDF1/MOTA, ít IDS, độ lệch chuẩn HOTA và runtime.

| Nhóm | Baseline B HOTA | Selected C HOTA | B IDF1 | C IDF1 | Cách tổng hợp |
|---|---:|---:|---:|---:|---|
| Tune-8 | 74,581 | 76,361 | 83,938 | 86,318 | Trung bình video |
| Holdout-4 | 81,001 | 82,018 | 92,144 | 93,126 | Trung bình video |
| Full val 12 | 78,929 | 80,439 | 88,020 | 89,942 | TrackEval combined |

Giữa B và C, **chỉ `conf` thay đổi từ 0,10 lên 0,40**. Trên full val, FP giảm **17.014 → 12.733** (−4.281), FN tăng **8.951 → 9.295** (+344), IDS giảm **115 → 110**, nhưng Frag tăng **860 → 897**. HOTA vẫn tăng **1,510 điểm** và MOTA tăng **77,598 → 80,984**. Vì vậy ngưỡng cao hơn tạo đánh đổi precision/recall có lợi cho mục tiêu đã chọn; không phải mọi dạng lỗi đều giảm.

OFAT `vmax=0,5` trên project baseline, giữ các tùy chọn khác, cho mean HOTA Tune-8 **66,417** thay vì **74,581** ở `vmax=15`. Đây là bằng chứng validation rõ cho việc prior vận tốc khởi tạo quá hẹp gây hại trong cấu hình này.

Các ablation HP/CMC/interpolation dùng **cấu hình kết hợp** (`conf=0,40`, `wx=wy=3`, `max_age=15`), không phải đúng winner (`wx=wy=10`, `max_age=30`):

| Cấu hình trên Tune-8 | Mean HOTA |
|---|---:|
| Kết hợp, HP bật, CMC bật, interpolation tắt | 76,247 |
| Như trên nhưng CMC tắt | 76,224 |
| Như trên nhưng HP tắt | 76,076 |
| Như trên nhưng interpolation bật | 76,131 |

CMC chỉ tăng khoảng **0,023 điểm** trong cặp ablation đó; HP khoảng **0,172 điểm**. Không lấy các số này làm tác động trên test hoặc gán toàn bộ mức tăng test cho CMC. Không có ablation riêng boundary/coasting trên test trong lượt cuối. Winner 76,361 vẫn tốt hơn cấu hình kết hợp, nên không ghép mọi thay đổi “có vẻ tốt” một cách máy móc.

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

Không có test-time tuning hoặc chạy lại detector trong lượt này. Test/holdout đã từng được xem trong lịch sử đồ án; không mô tả chúng là dữ liệu hoàn toàn chưa từng sử dụng. Các camera priors vẫn có sai số vật lý dù đã reviewed. Cần ablation có kiểm soát trên validation để lượng hóa riêng boundary/coasting/CMC/HP, và chạy chung evaluator trước khi so với thuật toán khác. Không dùng kết quả test này để tiếp tục chọn cấu hình rồi báo cáo cùng nó như một test độc lập.
