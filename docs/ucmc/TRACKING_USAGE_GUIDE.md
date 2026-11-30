> Chạy lại UCMC Before/After và xem kết quả cuối tại [TRACKING_FINAL_REPORT.md](TRACKING_FINAL_REPORT.md). Notebook mới: `notebooks/tracking/04_ucmc_before_after_test.ipynb`; notebook phân tích lỗi `03_tracking_case_analysis.ipynb` đã chuyển sang test E10, một vehicle class.

# H??ng d?n UCMCTrack tr?n UA-DETRAC v?i detections E10

Pipeline hi?n t?i d?ng dataset canonical `dataset_v1.1`, detections
`detections_E10-yolo26l-full-masked-rfs_best_nmsTrue` v? calibration ?? reviewed.
Kh?ng ch?y l?i YOLO, kh?ng thay raw/canonical/fixed splits, kh?ng tune tr?n train.
C?c b?o c?o ?i?m v? g?i b?n giao E17/E18 c? ?? ???c d?n; kh?ng d?ng ch?ng l?m
k?t qu? c?a E10.

## Ch?n notebook theo c?ng vi?c

| Notebook | M?c ??ch |
| --- | --- |
| [00_camera_calibration](../../notebooks/tracking/00_camera_calibration.ipynb) | Ch?n m?t ph?ng, preview v? review camera khi c?n s?a geometry |
| [01_ucmc_smoke_and_evaluation](../../notebooks/tracking/01_ucmc_smoke_and_evaluation.ipynb) | So s?nh H/KRT tr?n ba video; ch? ch?y n?u ?? camera reviewed cho c? hai ph??ng ph?p |
| [02_ucmc_validation_and_tuning](../../notebooks/tracking/02_ucmc_validation_and_tuning.ipynb) | Workflow ch?nh: E10, Tune-8, kh?a c?u h?nh, x?c nh?n Hold-out-4 |
| [03_tracking_case_analysis](../../notebooks/tracking/03_tracking_case_analysis.ipynb) | So baseline/winner, ph?n t?ch v? visualize l?i sau khi c? output |
| [04_multi_tracker_test](../../notebooks/04_multi_tracker_test.ipynb) | Notebook b?n giao so ba tracker; ph?n UCMC c?n ph?i v? contract frozen, adapter v? evaluator tr??c khi ch?y |

H??ng d?n t?ng b??c v? ??i chi?u DeepSORT/OC-SORT n?m ?
[TRACKING_VAL_TUNING_PROTOCOL.md](TRACKING_VAL_TUNING_PROTOCOL.md).
[S? ?? tracking](TRACKING_PIPELINE_DIAGRAM.md) v?
[b?n ?? file t??ng t?c](../diagrams/pipeline_explorer.html) gi?i th?ch ??y ??
module/script. Xem [geometry guide](TRACKING_GEOMETRY_GUIDE.md) khi s?a camera.

## M?i tr??ng v? input

Local: ch?n kernel `.venv-tracking`; Colab: mount Drive, c?i
`requirements-tracking.txt`, ?u ti?n ??t dataset/?nh tr?n `/content` ?? gi?m I/O.
Notebook t? t?m project ? c?c th? m?c cha ho?c d?ng `UA_DETRAC_PROJECT`.
C?c bi?n `UA_DETRAC_DATASET`, `UA_DETRAC_DETECTIONS`, `UA_DETRAC_CALIBRATION`,
`UA_DETRAC_TUNING_OUTPUT` cho ph?p ??i ???ng d?n r? r?ng.

Calibration ?ang d?ng l?
`outputs/tracking/calibration/registry_reviewed_physical_v1_4f0dde18.json`.
Gi? snapshot n?y v? hash review; kh?ng s?a n? trong l?c m?t experiment ?ang ch?y.
Ch? d?ng registry live khi ch? ??ng t?o experiment m?i.

E17 ???c gi? c?c b? l?m input d?ng l?i camera v?t l? theo
`configs/tracking/physical_homography_v1.json`; n? kh?ng ph?i ngu?n detection
cho tracking E10. CMC cache ph? thu?c checksum CSV: kh?ng ??i t?n ho?c d?ng l?i
cache E17/E18 nh? th? n? thu?c E10.

## Quy tr?nh validation hi?n t?i

1. Ch?y c?c cell m?i tr??ng, settings v? preflight trong notebook 02. Ki?m tra
   ??ng E10 handoff, 12 camera reviewed v? timeline 25 FPS.
2. Ch?y 25 slot tr?n Tune-8. Baseline ? `configs/tracking/val_e10.yaml`, xu?t ph?t
   t? setup E17 tr??c ??y, ch?a ph?i c?u h?nh t?t nh?t E10. Kh?ng n?p winner t?
   th? nghi?m train c?.
3. Selection now uses one vehicle class: sequence-mean HOTA rounded to 0.01,
   then mean IDF1, mean MOTA, fewer IDS and lower HOTA standard deviation.
   Combined TrackEval scores are reported separately.
4. Ch?y cell freeze/confirm: l?u winner tr??c khi ch?m baseline/winner tr?n
   Hold-out-4. Kh?ng ch?n l?i tham s? b?ng ?i?m hold-out.
5. Ki?m tra `frozen_for_test/confirmation.json` c? `status=complete`; sau ?? m?i
   ch?y test v?i c?u h?nh ?? kh?a. T?p hold-out ch? gi? ngo?i v?ng tuning m?i:
   c?c video n?y ?? ???c d?ng trong th? nghi?m l?ch s? c?a ?? ?n.

`tqdm.auto` hi?n th? ti?n tr?nh trial, sequence v? frame. Runner ghi ti?n tr?nh
frame m?i 250 frame. Run ???c cache c? th? kh?ng xu?t hi?n thanh frame.

## Artifact v? resume

| File | N?i dung |
| --- | --- |
| `experiment.json` | Input/code/calibration/protocol fingerprint v? tr?ng th?i |
| `trials.csv`, `leaderboard.csv` | C?c slot ?? th? v? x?p h?ng Tune-8 |
| `best_config.json`, `best_config.yaml` | Winner trong ph?m vi ?? th? tr?n Tune-8 |
| `leaderboard_with_sequence_means.csv` | Th?m ?i?m trung b?nh video ?? ??i chi?u c?ch b?o c?o |
| `runs/<id>/tracks/*.csv` | Track class-aware, bbox v? confidence |
| `runs/<id>/mot/*.txt` | MOT TXT m??i c?t cho c?ng c? t??ng th?ch |
| `runs/<id>/evaluation/` | Summary, per-sequence/class, metric internals v? frame map |
| `holdout/comparison.csv` | Baseline/winner tr?n Hold-out-4, kh?ng c?p nh?t l?a ch?n |
| `frozen_for_test/` | YAML, selection JSON, calibration, detector handoff v? confirmation |

Resume ch? t?i s? d?ng khi fingerprint v? checksum output kh?p. Thay code,
CSV, camera ho?c protocol th? d?ng experiment m?i; kh?ng x?a cache c?a run ?ang
ch?y. Kh?ng s?a ngu?n d??i `src/tracking` ho?c upstream trong l?c tuning n?u
c?n mu?n resume b?ng c?ng code fingerprint.

## Code quan tr?ng trong src

| Module/h?m | Ch?c n?ng v? ??ng c? |
| --- | --- |
| `common.py` | Class map 0=car, 1=bus, 2=van, 3=others; resolve/validate config, t?m ?nh, timeline metadata v? hash/provenance |
| `calibration.py` | Fit H ho?c KRT, mapping group/override, l?u review g?n v?i hash ma tr?n; t? ch?i d?ng draft trong run b?nh th??ng |
| `review.py` | Giao di?n ch?n b?n g?c, nh?p k?ch th??c, preview v? x?c nh?n; kh?ng ch?a logic association |
| `physical.py` | Fit camera v?t l? t? m?c/prior v? ki?m tra ?? nh?t qu?n theo kho?ng c?ch; k?t qu? v?n c?n review |
| `geometry.py` | QC horizon, ?? nh?y ph?p chi?u v? covariance t? detection; kh?ng d?ng GT ?? c?p review |
| `detections.py` | Ki?m tra schema/frame/class/bbox, t?o ID detection x?c ??nh ???c, map ??y gi?a bbox xu?ng ground v? truy?n covariance |
| `runner.py` | Ch?y ?? timeline, reset tracker theo video, g?i tracker/Kalman upstream, HP/interpolation/voting v? ghi output/timing |
| `lifecycle.py` | C? `fix_coasting` s?a expiry khi Confirmed track kh?ng ???c match; notebook E10 b?t c? n?y |
| `gmc.py`, `_Provider` | ??c l??ng affine previous?current tr?n n?n v? b? d? ?o?n chuy?n ??ng; cache theo input |
| `stabilize.py` | T?y ch?n homography theo frame tham chi?u; kh?ng b?t ??ng th?i v?i CMC; baseline E10 ?? t?t |
| `trace.py` | Quan s?t cost th?t t?i high/low/tentative association tr?n c?a s? val; kh?ng s?a cost |
| `evaluation.py` | Class-aware or single-vehicle TrackEval; shared frame/ignore policy, combined scores and sequence means. New E10 tuning uses single vehicle. |
| `tuning.py` | `validation_groups` ki?m tra Tune-8/Hold-out-4; `tune` ch?n b?ng Tune-8; `confirm_validation` kh?a tr??c khi ch?m hold-out |
| `src/analysis/tracking_cases.py` | D?ng b?ng ch?ng FN/FP/IDS, best/worst window v? visualize theo c?ng policy evaluator |

`class_mode=shared_vote` d?ng m?t tracker association chung r?i g?n class theo
confidence vote c?a track. `separate` d?ng b?n tracker ??c l?p. Kh?ng tr?n ID gi?a
video; HP kh?i ph?c observation ??u track sau khi ???c x?c nh?n; interpolation
l? b??c offline t?y ch?n. Ph?i ghi r? c?c b??c n?y khi so v?i upstream g?c.

## Protocol ??nh gi?

Tracker ch?y ?? 25 FPS, k? c? frame kh?ng detection/ch?a annotation. Ch? ch?m
frame c? entry trong `annotated_frames.csv`; thi?u XML kh?ng c? ngh?a frame ?m.
Gi? ID qua kho?ng thi?u nh?n. GT v? prediction ???c l?c theo union ignore tr?n
ph?n bbox nh?n th?y v?i ng??ng 0,5; kh?ng t? l?c GT theo size/occlusion/truncation.
CLEAR v? Identity d?ng IoU 0,7; HOTA d?ng d?i 0,05?0,95. Score l? 0?100,
count l? s? nguy?n. ??y l? protocol c?a ?? ?n, kh?ng ph?i PR-MOTA g?c UA-DETRAC.

Patch TrackEval v? gi?i h?n t?i l?p ?
[UCMC_LOCAL_PATCHES.md](../UCMC_LOCAL_PATCHES.md). ?? ch?y ri?ng UCMC test sau
khi c? winner, xem [TRACKING_RERUN_GUIDE.md](../TRACKING_RERUN_GUIDE.md).
