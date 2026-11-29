# Sơ đồ chi tiết Tracking Pipeline

Đối chiếu code ngày **29/11/2026**, sau khi tách script theo domain. Tài liệu
này bao phủ **mọi file Python hiện có** trong `src/tracking/`, `src/analysis/`,
`scripts/tracking/`, đồng thời chỉ ra phần dùng chung từ `src/data/`.
[Data pipeline riêng](../DATA_PIPELINE_DIAGRAM.md).

- [Bản đồ file tương tác: chọn tab Tracking](../diagrams/pipeline_explorer.html).
- [SVG đầy đủ các file Tracking](../diagrams/tracking_file_map.svg).
- [Inventory file/import trích xuất từ AST](../diagrams/pipeline_file_inventory.json).
- [Cách mở HTML và xử lý khi JavaScript không chạy](../diagrams/README.md).

Mermaid bên dưới mô tả workflow đã đọc từ code; nhãn trên mũi tên cho biết lời
gọi hoặc artifact được truyền. Nét đứt là nhánh tùy chọn/hỗ trợ. SVG/HTML mô tả
import trực tiếp **caller → dependency**, không phải thứ tự thực thi.
`UCMC/UCMCTrack` và TrackEval được import động, được vẽ riêng ở mục 5 và 6.

## 1. Toàn cảnh: camera → detections → tracking → evaluation

```mermaid
flowchart TD
    ds["dataset_v1.1<br/>metadata + canonical + full-frame images"]
    det["outputs/detections_full_yolo26l_E17 hoặc E18<br/>CSV + detection_handoff_config.json"]
    camera["Calibration / review<br/>calibration.py + review.py<br/>physical.py + các script proposal"]
    registry["registry.json / snapshot đã khóa<br/>A_ground_to_image + H_image_to_ground<br/>image_size, units, source, review hash"]
    qc["inspect_tracking_geometry.py → geometry.py<br/>horizon / R / click sensitivity trên detections"]
    qcout["geometry_summary.csv + geometry_report.json<br/>registry_snapshot.json + risky_detections.csv"]
    cli["scripts/tracking/tracking_pipeline.py<br/>run, smoke, tune, evaluate; CLI aliases"]
    preflight["common.py + calibration.py<br/>config / sequence / camera / confidence / provenance"]
    adapt["detections.py<br/>normalize + cache + index by frame"]
    cmc["gmc.py, nếu cmc=true<br/>previous → current affine cache"]
    mapper["detections.py: GroundMapper<br/>bbox footpoint → ground y, covariance R"]
    runner["runner.py + lifecycle.py<br/>upstream UCMCTrack / Kalman<br/>mọi frame 1..N, 25 FPS"]
    post["runner.py<br/>HP / offline class vote / interpolation tùy config"]
    tracks["raw_tracks/*.csv / tracks/*.csv / mot/*.txt<br/>sequence_reports + run_manifest.json"]
    eval["evaluation.py + src/data/ignore_regions.py<br/>canonical GT → TrackEval class-aware"]
    result["evaluation/<br/>summary / per_sequence / per_class<br/>metrics / frame_map / protocol"]
    analysis["src/analysis/* + audit/analyze scripts<br/>FN / FP / IDS / best-worst cases"]
    delivery["export / verify / package scripts<br/>gói TrackEval và bàn giao"]
    ds --> camera
    camera --> registry
    registry --> qc
    det --> qc
    ds -->|metadata| qc
    qc --> qcout
    registry --> preflight
    ds --> preflight
    cli --> preflight
    preflight --> adapt
    det --> adapt
    adapt --> mapper
    adapt -->|mask vehicle boxes| cmc
    ds -->|ảnh full timeline| cmc
    registry --> mapper
    mapper --> runner
    cmc -.->|nếu bật CMC| runner
    runner --> post
    post --> tracks
    tracks --> eval
    ds -->|GT + annotation timeline + ignore regions| eval
    eval --> result
    result --> analysis
    tracks --> analysis
    det --> analysis
    tracks --> delivery
    result --> delivery
```

QC sinh cảnh báo để người review đọc; `runner.py` **không tự gọi `geometry.py`**
trước mỗi run. `physical.py` cũng không chạy trong vòng lặp tracker: nó tạo ma
trận camera đầu vào. Không có bước chạy lại YOLO trong các script tracking này.

`tracking_pipeline.py calibrate` là alias của `prepare-camera`: tạo registry,
contact sheet và đề xuất nhóm camera. Chọn điểm/fit/review thực hiện qua widget
hoặc script proposal, không phải tự động hoàn tất bởi command này.

## 2. Calibration: H tự do, KRT và physical proposal

```mermaid
flowchart TD
    frames["Ảnh đầu / giữa / cuối<br/>metadata/sequences.csv"]
    init["tracking_pipeline.py prepare-camera<br/>calibration.py: prepare_registry"]
    sheet["Contact sheets + similarity suggestions<br/>sequence → candidate camera group"]
    widget["src/tracking/review.py<br/>calibration_widget; chọn điểm và review"]
    h["calibration.py: fit_homography<br/>4 image points + width/length prior"]
    krt["calibration.py: fit_krt / adjust_krt<br/>vanishing lines hoặc focal giả định<br/>K, R, T; kiểm tra marked-point depth"]
    proposal["propose_camera_homographies.py<br/>camera_proposals_24.json → H proposals"]
    testdraft["prepare_test_cameras.py<br/>test_camera_drafts.json → draft registry"]
    physical["propose_physical_homographies.py<br/>physical.py: constrained KRT fit"]
    draft["draft / needs_review<br/>preview grid, rectified image, bbox feet"]
    human["Người dùng review<br/>mốc và prior mét + hình học + ghi chú"]
    save["calibration.py: save_calibration<br/>reviewer + evidence + calibration hash"]
    group["save_group_calibration / confirm_camera_group<br/>chỉ chia sẻ khi đã xác nhận"]
    resolve["calibration.py: resolve_calibration<br/>sequence override → confirmed group fallback"]
    snapshot["Reviewed registry snapshot<br/>A, H, image size, units=m, provenance"]
    txt["export_krt<br/>TXT upstream, T xuất bằng mm"]
    frames --> init
    init --> sheet
    sheet --> widget
    widget --> h
    widget --> krt
    frames --> proposal
    frames --> testdraft
    frames --> physical
    h --> draft
    krt --> draft
    proposal --> draft
    testdraft --> draft
    physical --> draft
    draft --> human
    human --> save
    human --> group
    save --> resolve
    group --> resolve
    resolve --> snapshot
    krt -.->|record có method=krt| txt
```

Không mặc định 24 địa điểm là đúng 24 hình học camera. Registry hỗ trợ override
từng sequence; group fallback cần xác nhận, cùng độ phân giải và review hash.
Sửa ma trận/mốc sau review làm binding cũ mất hiệu lực. Nhánh physical tạo
record `method="homography"` có thêm K/R/T; sự tồn tại của K/R/T trong record
không tự làm nó thành nhánh `method="krt"` của registry hay file TXT upstream.

## 3. Physical: fit camera có ràng buộc trước khi review

```mermaid
flowchart TD
    spec["configs/tracking/physical_homography_v1.json<br/>base registry + detections + cameras"]
    marks["Mốc reviewer hoặc lane lines<br/>kích thước mặt đất là prior có nguồn"]
    csv["Detection CSV, không dùng GT / tracking metrics"]
    script["scripts/tracking/propose_physical_homographies.py<br/>propose → _fit → _record → _overlay"]
    cars["physical.py: car_boxes<br/>car, conf >= 0.6, unclipped<br/>reference-frame window hoặc toàn sequence"]
    cells["physical.py: size_cells<br/>8 row × 3 column cells; min_count=15"]
    fit["physical.py: scan_focal<br/>K centered, square pixels; IPPE init<br/>least_squares pose; reject invalid marked-point depth"]
    objective["physical.py: residuals / _size_residuals<br/>point/line reprojection<br/>optional car-size constancy penalty"]
    pick["physical.py: select_focal + size_quality<br/>horizon feasibility → tie band → size spread"]
    sensitive["physical.py: click_sensitivity<br/>fixed focal; Gaussian click perturbations<br/>chỉ reviewer_points ở script hiện tại"]
    record["A = K[r1 r2 t], H = inverse A<br/>camera / ground_to_image / pose_from_matrix"]
    files["proposals.json / registry_proposal.json<br/>summary.csv / lock.json / *_compare.jpg<br/>status=needs_review"]
    approve["propose_physical_homographies.py approve<br/>calibration.py: save_calibration(reviewed=True)"]
    spec --> script
    marks --> script
    csv --> cars
    cars --> cells
    script --> fit
    cells -->|soft / lane branch| fit
    cars -->|reviewer_points branch| fit
    marks --> objective
    objective --> fit
    fit --> pick
    pick --> record
    record --> sensitive
    record --> files
    sensitive --> files
    files -->|review bởi người dùng| approve
```

Ba nhánh hiện có: `reviewer_points`, `reviewer_points_soft`, `lane_lines`.
Nhánh đầu fit từ điểm; hai nhánh sau có car-size constancy với weight riêng.
Độ ổn định kích thước bbox là heuristic chọn proposal, không phải số đo chiều
rộng xe thực. Mét vẫn phụ thuộc prior người nhập.

## 4. Geometry QC và runtime mapping là hai luồng khác nhau

```mermaid
flowchart TD
    cli["scripts/tracking/inspect_tracking_geometry.py<br/>đóng băng registry_snapshot.json"]
    source["Normalized detections + conf filter<br/>metadata/image_size + A/H"]
    qc["src/tracking/geometry.py: inspect_geometry"]
    signed["horizon_distance<br/>signed distance theo phía tâm road quad<br/>không đổi khi nhân H với hằng số âm"]
    noise["detections.py: GroundMapper.mapto<br/>upstream pixel noise + optional boundary_sigma"]
    mc["geometry.py: sensitivity<br/>uniform click jitter ±1.5 px; mặc định 32 lượt<br/>tối đa 128 điểm thuộc 25% gần horizon nhất"]
    warnings["Quad area/height; horizon side/margin<br/>sigma R; projection failure; MC ratios"]
    reports["geometry_summary.csv / geometry_report.json<br/>risky_detections.csv + source/code hashes"]
    runtime["runner.py trong từng frame"]
    foot["GroundMapper.mapto<br/>u=x+w/2, v=y+h"]
    boundary["boundary_sigma > 0<br/>tăng variance trục bị cắt ở biên ảnh"]
    guard["horizon_margin_px > 0, mặc định 0<br/>dịch foot theo pháp tuyến tới margin<br/>cộng covariance theo bình phương độ dịch"]
    project["GroundMapper.uv2xy<br/>y = H × homogeneous foot, chia mẫu số<br/>R = J × pixel_covariance × Jᵀ"]
    track["Ground measurement + R<br/>upstream Kalman / association"]
    cli --> qc
    source --> qc
    qc --> signed
    qc --> noise
    qc --> mc
    signed --> warnings
    noise --> warnings
    mc --> warnings
    warnings --> reports
    runtime --> foot
    foot --> boundary
    boundary --> guard
    guard --> project
    project --> track
```

QC hiện dùng mapping gốc cộng `boundary_sigma`, không truyền runtime
`horizon_margin_px` vào phép đo QC. Như vậy báo cáo QC vẫn thấy vấn đề của H
gốc, không che chúng bằng việc dịch footpoint. Ngưỡng quad 5%/150 px, margin
30 px, sigma 10 m và sensitivity 1,3× đều là cảnh báo heuristic.

`geometry.sensitivity` và `physical.click_sensitivity` khác phép thử, không
so trực tiếp tỷ số hai báo cáo: một bên refit H từ bốn điểm bị perturb uniform;
một bên refit pose với focal cố định và nhiễu Gaussian. Mẫu điểm và điểm gốc
dùng để đo khoảng cách cũng khác.

Tùy chọn horizon guard chỉ sửa measurement dùng cho association; output bbox
vẫn là bbox detector. Hiện không có cap R trong mapper. Tùy chọn này được mô
tả vì đã có trong code, không hàm ý nó đang bật trong mọi cấu hình tốt nhất.

## 5. Tracking runtime: một sequence, mọi frame

```mermaid
flowchart TD
    cli["tracking_pipeline.py run / track<br/>hoặc script experiment gọi run_tracking"]
    pre["common.py + calibration.py<br/>resolve_config, read_sequences, resolve_calibration<br/>handoff/class/conf checks + fingerprints"]
    resume["runner.py: run_manifest.json<br/>resume chỉ khi provenance và outputs khớp"]
    adapter["detections.py: load_cached_detections<br/>normalize xyxy → xywh; stable det_id<br/>không NMS / clip / deduplicate"]
    index["detections_by_frame<br/>frame không detection → []"]
    mapper["GroundMapper(A)<br/>reviewed road marks + bbox → y,R"]
    gmc["gmc.py: load_or_estimate_gmc<br/>ảnh + mask toàn bộ detection boxes<br/>LK optical flow + partial affine RANSAC"]
    provider["runner.py: _Provider.cmc<br/>ground → image bbox → affine → ground<br/>previous → current; fallback identity có log"]
    mode{"class_mode?"}
    separate["separate<br/>4 UCMCTrack instances, cùng config"]
    shared["shared_vote<br/>1 instance; tích lũy confidence vote theo track"]
    loop["runner.py: frame=1..num_frames<br/>reset theo sequence; 25 FPS"]
    lifecycle["lifecycle.py: update_tracker<br/>gọi upstream; optional --fix-coasting"]
    ucmc["UCMC/UCMCTrack/tracker/ucmc.py<br/>predict → high/low/tentative assignment<br/>birth / expire / status"]
    kalman["UCMC/UCMCTrack/tracker/kalman.py<br/>Kalman x,P,Q; measurement y,R<br/>cost = Mahalanobis + logdet(S)"]
    trace["trace.py: capture_costs, optional window<br/>observer cost thật; không thay cost trả về"]
    raw["raw_tracks/SEQUENCE.csv<br/>confirmed + matched observations"]
    hp["runner.py: HP nếu bật<br/>khôi phục đầu track sau khi được confirmed"]
    vote["shared_vote: chốt class offline<br/>argmax tổng confidence từng class"]
    interp["interpolate_tracks nếu bật<br/>>3 observations; 1 < gap < max_age"]
    out["tracks/*.csv + mot/*.txt<br/>sequence_reports + previews tùy config<br/>run_manifest + trace CSV tùy window"]
    cli --> pre --> resume --> adapter --> index
    resume -->|chưa hoàn tất sequence| loop
    index --> mapper
    index -->|vehicle masks| gmc
    gmc -.-> provider
    mapper --> mode
    mode --> separate
    mode --> shared
    separate --> loop
    shared --> loop
    loop --> lifecycle
    lifecycle --> ucmc
    ucmc --> kalman
    provider -.->|CMC bật| ucmc
    trace -.->|quan sát track.distance| kalman
    lifecycle --> raw
    raw --> hp --> vote --> interp --> out
    trace -.-> out
```

Các hộp hậu xử lý là bước có điều kiện: HP off dùng `raw_table`; class mode
`separate` bỏ voting; interpolation off giữ observation thật. ID không trùng
giữa class trong cùng sequence nhờ bộ đếm Kalman chung; reset ở sequence kế.
Prediction-only/coasted state vẫn phục vụ association, nhưng runner chỉ xuất
bbox khi track có observation được gán, trừ dòng thêm bởi interpolation.

Pixel noise nền:
`diag(clip(0.05h,2,13)^2, clip(0.05h,2,10)^2)`. `wx/wy` đi vào Q;
`vmax` khởi tạo phương sai vận tốc, không phải speed cap; `a1/a2` là ngưỡng
cost có logdet, không phải ngưỡng khoảng cách mét.

Cache detection dùng checksum CSV + adapter code. Cache CMC còn dùng checksum
ảnh, detection, code và OpenCV. `warm_tracking_cache.py` prewarm tổng quát theo
split/run root; `prepare_tracking_cmc_cache.py` là helper thí nghiệm cũ, chỉ
chuẩn bị 40 test sequences sau khi CMC thắng trên val. Cả hai gọi cùng loader.

## 6. Evaluation và error analysis

```mermaid
flowchart TD
    pred["tracks/*.csv<br/>frame / track / class / xywh / confidence"]
    gt["canonical/annotations.csv"]
    timeline["metadata/annotated_frames.csv<br/>bao gồm entry XML rỗng"]
    regions["canonical/ignored_regions.csv"]
    eval["src/tracking/evaluation.py: evaluate_run<br/>validate boxes / IDs / timeline"]
    select["Chỉ giữ XML-declared frames<br/>compact frame index, giữ track IDs xuyên gap"]
    ignore["src/data/ignore_regions.py<br/>union mask + visible bbox area<br/>loại GT và pred nếu overlap >= 0.5"]
    classes["class 0 car / 1 bus / 2 van / 3 others<br/>IoU similarity + remap ID nội bộ"]
    metrics["Bundled TrackEval metrics<br/>HOTA: 0.05..0.95<br/>CLEAR + Identity: IoU 0.7"]
    combine["combine_sequences → combine_classes_det_averaged<br/>thêm class report + macro-average"]
    reports["summary.json / metrics.json / protocol.json<br/>per_sequence / per_class / per_sequence_class.csv<br/>frame_map.csv"]
    subsets["src/tracking/subsets.py<br/>difficulty_lists + aggregate_saved<br/>gộp metric internals, không mean HOTA video"]
    difficulty["Toolkit testlist-easy/medium/hard.txt<br/>kiểm tra trùng/overlap/missing membership"]
    da["src/analysis/detection_audit.py<br/>candidate / conf / class / localisation audit"]
    cases["src/analysis/tracking_cases.py<br/>diagnose / window_scores / draw_frame<br/>comparison_frame / export_clip"]
    scripts["audit_tracking_detections.py<br/>audit_tracking_errors.py<br/>analyze_tracking_test.py"]
    pred --> eval
    gt --> eval
    timeline --> select
    eval --> select --> ignore --> classes --> metrics --> combine --> reports
    regions --> ignore
    reports --> subsets
    difficulty --> subsets
    scripts --> da
    scripts --> cases
    da -->|dùng chung IoU / ignore policy| eval
    cases -->|dùng chung IoU / ignore policy| eval
    reports -->|đối chiếu counts| scripts
```

Đây là **protocol version 2 hiện trong code**: ignore áp dụng cho cả GT và
prediction, không chỉ prediction như bản kế hoạch đầu. Không tự lọc GT theo
truncation/occlusion/size. Score thang 0–100, count số nguyên. Đây là đánh giá
class-aware của đồ án, không gọi là benchmark PR-MOTA UA-DETRAC nguyên bản.

## 7. Smoke, tuning, các harness cũ và bàn giao

```mermaid
flowchart TD
    main["tracking_pipeline.py smoke / tune / confirm-val"]
    tuning["src/tracking/tuning.py<br/>run_smoke / Tune-8 / confirm_validation Hold-out-4"]
    smoke["3 complete val sequences<br/>MVI_20012 / MVI_39811 / MVI_63521<br/>so H với KRT, HOTA rồi IDF1"]
    tune["Tune-8 trong fixed val<br/>tối đa 15 slots trên E10<br/>baseline + OFAT + combination + ablations"]
    runner["runner.run_tracking + evaluation.evaluate_run"]
    board["leaderboard / trials / best_config<br/>config + protocol + source fingerprints"]
    confirm["confirm_validation: khóa winner<br/>baseline/winner trên Hold-out-4<br/>không chọn lại bằng hold-out"]
    old["Harness thực nghiệm riêng<br/>revalidate_tracking.py / refine_tracking.py<br/>compare_tracking_cmc.py"]
    final["finalize_reviewed_tracking.py<br/>100 reviewed cameras; val-select<br/>V3 no CMC / V3 CMC / upstream+HP+CMC"]
    test["run_tracking_test.py<br/>hoặc phần test trong finalize/compare<br/>đóng băng lựa chọn từ val trước test"]
    subset["subsets.py<br/>easy / medium / hard summary"]
    export["export_tracking_bundle.py<br/>source tracks + evaluation_input<br/>per-class MOT + frame map + ignore policy"]
    verify["verify_tracking_bundle.py<br/>đánh giá lại bundle / MOT loader<br/>so metrics với kết quả tham chiếu"]
    package["package_tracking_delivery.py<br/>ZIP outputs / analysis / calibration / tracked code<br/>CRC + SHA256; harness delivery_v3 lịch sử"]
    main --> tuning
    tuning --> smoke
    tuning --> tune
    smoke --> runner
    tune --> runner
    runner --> board
    old --> runner
    final --> runner
    board --> confirm
    confirm -->|frozen config| test
    final -->|val-selected config| test
    test --> subset
    test --> export
    export --> verify
    verify --> package
```

Các harness cũ là entry point độc lập, không phải mọi file đều nằm trên một
chuỗi phải chạy hết. Output/report V2/V3 và E18 đã được dọn; mặc định lịch sử
của các harness này không đại diện cho pipeline E10 hiện tại. `tuning.py` giới
hạn 15 slot trên Tune-8, sau đó xác nhận Hold-out-4. `package_tracking_delivery.py` chứa
default path/artifact của delivery V3 cũ, không phải packager tổng quát cho mọi
run mới. `export_tracking_bundle.py` nhận `--val-run` và `--test-run` phù hợp
khi tạo gói đánh giá chung.

## 8. Bảng tra cứu đủ các file trong src

### `src/tracking/`

| File | Vai trò / consumer |
| --- | --- |
| [`calibration.py`](../../src/tracking/calibration.py) | Fit H/KRT, registry/groups/review, resolve A/H, preview, export KRT; dùng bởi CLI, widget, proposal, QC, runner, tuning |
| [`review.py`](../../src/tracking/review.py) | UI `calibration_widget`: chọn điểm, fit, chỉnh pose, preview, save/review; chủ yếu dùng từ notebook |
| [`physical.py`](../../src/tracking/physical.py) | Ràng buộc camera vật lý, focal scan, pose fit, car-size heuristic, sensitivity; dùng bởi physical proposal script |
| [`geometry.py`](../../src/tracking/geometry.py) | QC horizon, exact mapped R và perturb bốn điểm; dùng bởi geometry inspector |
| [`detections.py`](../../src/tracking/detections.py) | Adapter CSV, det ID, frame index, cache, `GroundMapper`; dùng bởi runner/cache/QC |
| [`gmc.py`](../../src/tracking/gmc.py) | Background optical flow/RANSAC, affine previous→current, identity fallback, cache |
| [`runner.py`](../../src/tracking/runner.py) | Preflight/provenance, dynamic upstream loader, full timeline, modes/HP/interpolation/output |
| [`lifecycle.py`](../../src/tracking/lifecycle.py) | Wrapper `update_tracker`, optional coasting expiry correction |
| [`trace.py`](../../src/tracking/trace.py) | Observer association cost, stage/gate/innovation/covariance/assigned; phục hồi method sau trace |
| [`evaluation.py`](../../src/tracking/evaluation.py) | Protocol v2, frame/ignore/class adapter, dynamic TrackEval loading, combination và report |
| [`subsets.py`](../../src/tracking/subsets.py) | Difficulty membership và combine metric internals của subset |
| [`tuning.py`](../../src/tracking/tuning.py) | Smoke H/KRT, 15 slot Tune-8 E10, khóa winner rồi xác nhận Hold-out-4; ranking/cache và estimate runtime |
| [`common.py`](../../src/tracking/common.py) | `BASELINE`, class map, path lookup, config/timeline validation, hashing, environment, atomic JSON; hỗ trợ xuyên pipeline |
| [`__init__.py`](../../src/tracking/__init__.py) | Package initializer; không có bước runtime riêng |

### `src/analysis/` và module dùng chung

| File | Vai trò |
| --- | --- |
| [`detection_audit.py`](../../src/analysis/detection_audit.py) | `assigned_rows`, `audit_sequence`; phân rã detector opportunity / missed candidates |
| [`tracking_cases.py`](../../src/analysis/tracking_cases.py) | `diagnose`, `window_scores`, `draw_frame`, `comparison_frame`, `export_clip`; chẩn đoán và visualize |
| [`__init__.py`](../../src/analysis/__init__.py) | Package initializer |
| [`src/data/ignore_regions.py`](../../src/data/ignore_regions.py) | Union visible-area mask dùng chung evaluation và analysis |
| [`src/README.md`](../../src/README.md) | File tài liệu hiện rỗng; không có xử lý |

Các file `src/data/` còn lại được liệt kê đủ trong [sơ đồ data](../DATA_PIPELINE_DIAGRAM.md).

## 9. Bảng tra cứu đủ các script Tracking

Mọi đường dẫn trong bảng nằm dưới `scripts/tracking/`.

| File | Module / workflow chính |
| --- | --- |
| [`tracking_pipeline.py`](../../scripts/tracking/tracking_pipeline.py) | CLI `prepare-camera/status/adapt/run/evaluate/smoke/tune`; aliases `calibrate/adapt-detections/track/eval` |
| [`setup_ucmc.py`](../../scripts/tracking/setup_ucmc.py) | Init pinned submodule nếu thiếu; áp dụng `patches/ucmc_compat.patch` khi cần |
| [`propose_camera_homographies.py`](../../scripts/tracking/propose_camera_homographies.py) | Fit H từ camera-proposal spec; tạo preview/review page và proposal registry |
| [`prepare_test_cameras.py`](../../scripts/tracking/prepare_test_cameras.py) | Draft H cho test sequences còn thiếu; giữ camera đã reviewed |
| [`propose_physical_homographies.py`](../../scripts/tracking/propose_physical_homographies.py) | `propose` từ physical fit; `approve` lưu record qua calibration review API |
| [`inspect_tracking_geometry.py`](../../scripts/tracking/inspect_tracking_geometry.py) | Snapshot registry và QC trên detections; không cần GT/ảnh |
| [`warm_tracking_cache.py`](../../scripts/tracking/warm_tracking_cache.py) | Prewarm cache detection/CMC cho split tùy chọn và run root |
| [`prepare_tracking_cmc_cache.py`](../../scripts/tracking/prepare_tracking_cmc_cache.py) | Helper test-cache riêng cho thí nghiệm CMC V3 sau val selection |
| [`revalidate_tracking.py`](../../scripts/tracking/revalidate_tracking.py) | Chấm lại saved trials theo protocol hiện tại; followup/reproduction và tổng hợp lựa chọn V2 |
| [`refine_tracking.py`](../../scripts/tracking/refine_tracking.py) | Harness refinement V3 hữu hạn, reproduction/control và leaderboard |
| [`compare_tracking_cmc.py`](../../scripts/tracking/compare_tracking_cmc.py) | So V3/CMC/upstream control trên val; lock trước test, report nhóm camera/subset |
| [`finalize_reviewed_tracking.py`](../../scripts/tracking/finalize_reviewed_tracking.py) | Validate đủ 100 reviewed cameras; so candidate trên val rồi chạy test bằng config khóa; tái dùng helper compare script |
| [`run_tracking_test.py`](../../scripts/tracking/run_tracking_test.py) | Test run với selection lock và config chọn trên val; difficulty summaries |
| [`audit_tracking_detections.py`](../../scripts/tracking/audit_tracking_detections.py) | Gọi `detection_audit.audit_sequence`, xuất detector audit từng sequence |
| [`audit_tracking_errors.py`](../../scripts/tracking/audit_tracking_errors.py) | Gọi `tracking_cases.diagnose`, đối chiếu FN/FP/IDS với evaluation |
| [`analyze_tracking_test.py`](../../scripts/tracking/analyze_tracking_test.py) | Tổng hợp error cases, window ranking, border/size statistics và figure test |
| [`export_tracking_bundle.py`](../../scripts/tracking/export_tracking_bundle.py) | Export class-aware runs + evaluation inputs + per-class compact MOT |
| [`verify_tracking_bundle.py`](../../scripts/tracking/verify_tracking_bundle.py) | Đánh giá lại bundle, verify MOT representation / metric agreement |
| [`package_tracking_delivery.py`](../../scripts/tracking/package_tracking_delivery.py) | Packager của delivery V3 lịch sử, kiểm tra completion/diagnostics/verification trước ZIP |

## 10. Ranh giới quan trọng khi đọc sơ đồ

| Thành phần | Có chạy trong tracking loop? | Có tự đổi camera / metric không? |
| --- | --- | --- |
| `physical.py` | Không; fit proposal trước run | Không tự review; proposal cần duyệt |
| `geometry.py` | Không; QC CLI riêng | Chỉ cảnh báo, snapshot input |
| `GroundMapper` | Có, mỗi detection được dùng | Map theo A/H; guard chỉ bật bằng config |
| `gmc.py` | Ước lượng trước frame loop của mỗi sequence hoặc prewarm | Bù chuyển động nền, không recalibrate registry |
| `trace.py` | Chỉ trong trace window được yêu cầu | Trả nguyên cost upstream, chỉ ghi chẩn đoán |
| `evaluation.py` | Sau khi tracking xong | Lọc theo protocol cố định; không sửa source CSV |
| `tracking_cases.py` | Sau run / trong notebook phân tích | Chẩn đoán và visualize, không sửa tracker |

Bản đồ import được tạo lại bằng
`python docs/diagrams/build_file_maps.py`. Công cụ chỉ đọc code bằng AST và ghi
SVG/HTML/inventory ở `docs/diagrams/`. Không chạy tracker, không đọc dataset,
không đổi calibration/config. Layout/grouping được biên tập để dễ đọc;
import edges được trích xuất từ code. Các lời gọi động được mô tả thủ công ở
trên và không được giả làm import tĩnh.
