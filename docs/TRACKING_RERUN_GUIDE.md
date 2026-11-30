> Bản đối chứng E10 cuối cùng: xem [TRACKING_FINAL_REPORT.md](ucmc/TRACKING_FINAL_REPORT.md), CLI `scripts/tracking/run_ucmc_comparison.py` và notebook `notebooks/tracking/04_ucmc_before_after_test.ipynb`.

# Ch?y UCMCTrack E10 sau khi tuning ho?n t?t

H??ng d?n n?y d?ng b? c?u h?nh m?i, kh?ng d?ng output E17/E18 ?? d?n.
??c [protocol tuning](ucmc/TRACKING_VAL_TUNING_PROTOCOL.md) v?
[h??ng d?n module](ucmc/TRACKING_USAGE_GUIDE.md) n?u c?n ch?y tuning tr??c.
Kh?ng ch?y c?c l?nh d??i ??y trong l?c Tune-8 ch?a ho?n t?t ho?c ?? tune test.

## Ki?m tra b? frozen

Trong notebook `02_ucmc_validation_and_tuning.ipynb`, ch?y m?c 8 (freeze v?
confirmation) sau khi ?? 25 slot. C?n c?:

```text
outputs/tracking/val_E10_singleclass_v2/frozen_for_test/
    selection.json
    ucmc_frozen_for_test.yaml
    calibration.json
    detection_handoff.json
    confirmation.json
```

`confirmation.json` ph?i c? `status=complete`, `selection_changed=false`.
`selection.json` ghi method v? `fix_coasting`; d?ng ??ng nh?ng gi? tr? n?y khi
ch?y test. ???ng d?n v? t?n file kh?ng theo schema c? `ucmctrack_*`.

## Ch?y ri?ng UCMC tr?n fixed test

Ch?n m?i tr??ng `.venv-tracking`, ch?y t? repo. PowerShell:

```powershell
$trackingPython = '.\.venv-tracking\Scripts\python.exe'
$trackingDataset = 'outputs/ua_detrac/dataset_v1.1'
$trackingDetections = 'outputs/detections_E10-yolo26l-full-masked-rfs_best_nmsTrue'
$trackingFrozen = 'outputs/tracking/val_E10_singleclass_v2/frozen_for_test'
$trackingOutput = 'outputs/tracking/test_E10_singleclass_v2'
$trackingSelection = Get-Content "$trackingFrozen/selection.json" -Raw | ConvertFrom-Json
$trackingConfirmation = Get-Content "$trackingFrozen/confirmation.json" -Raw | ConvertFrom-Json
if ($trackingConfirmation.status -ne 'complete') { throw 'Confirmation has not completed' }
$trackingExtra = @()
if ($trackingSelection.fix_coasting) { $trackingExtra += '--fix-coasting' }
& $trackingPython scripts/tracking/tracking_pipeline.py status --dataset $trackingDataset --split test --method $trackingSelection.method --calibration "$trackingFrozen/calibration.json"
if ($LASTEXITCODE -ne 0) { throw 'Test camera preflight failed' }
& $trackingPython scripts/tracking/tracking_pipeline.py run --dataset $trackingDataset --detections $trackingDetections --split test --method $trackingSelection.method --config "$trackingFrozen/ucmc_frozen_for_test.yaml" --calibration "$trackingFrozen/calibration.json" --output $trackingOutput --resume @trackingExtra
if ($LASTEXITCODE -ne 0) { throw 'Tracking failed' }
& $trackingPython scripts/tracking/tracking_pipeline.py evaluate --dataset $trackingDataset --split test --evaluation-class-mode class_agnostic --output $trackingOutput
if ($LASTEXITCODE -ne 0) { throw 'Evaluation failed' }
```

??y l? l?nh cho m?t th? nghi?m test m?i. Kh?ng ch?y tr?ng v?i job test ?ang
ho?t ??ng tr?n c?ng output. Colab d?ng c?ng CLI qua `subprocess.run`, ??i c?c
???ng d?n sang `/content/...`, d?ng `sys.executable` v? `check=True`.
N?u ??i code/input/protocol, ch?n output m?i thay v? ?p resume qua mismatch.
Kh?ng s?a tham s? sau khi ??c ?i?m test.

## K?t qu? v? ph?n t?ch

- `run_manifest.json`: tr?ng th?i complete, resolved config v? provenance.
- `tracks/`: CSV class-aware; `mot/`: MOT TXT 10 c?t.
- `evaluation/summary.json`: HOTA/IDF1/MOTA/AssA/DetA, counts v? per-class.
- `evaluation/per_sequence.csv`, `per_class.csv`, `per_sequence_class.csv`:
  k?t qu? chi ti?t; d?ng metric internals ?? t?ng h?p, kh?ng trung b?nh HOTA.

Notebook `03_tracking_case_analysis.ipynb` m?c ??nh ph?n t?ch Tune-8 baseline
v? winner. ??t `UA_DETRAC_EXPERIMENT` n?u mu?n ??c experiment kh?c c? c?ng
schema. Kh?ng d?ng case analysis ?? ti?p t?c ch?n tham s? theo test.

## Notebook test chung ba tracker: ch?a t??ng th?ch tr?c ti?p

`notebooks/04_multi_tracker_test.ipynb` hi?n c?n scaffold UCMC kh?c contract m?i:

1. T?n YAML/manifest v? loader frozen ch?a ??c YAML ph?ng + `selection.json`.
2. Adapter g?i `scripts/run_ucmc_single_seq.py`, file kh?ng c? trong repo n?y.
3. Calibration t? t?m snapshot c?, cho ph?p draft; c?n d?ng snapshot ?? kh?a.
4. Evaluation now uses one vehicle class, matching the new UCMC objective.
5. DeepSORT/OC-SORT ph? thu?c codebase ngo?i repo ? ???ng d?n Drive ?? khai b?o.

C?n v? c?c ?i?m tr?n tr??c khi ch?y chung. Sau khi v?, ch?y c?c m?c 1.1?3.3,
4.1?4.4, 5.1?5.5 r?i ph?n b?o c?o/export 6?8. Cell 4.1 v?n c?n ch?y ? ch? ??
`batch_only` v? ??nh ngh?a h?m batch; m?c 7.2 visualize video l? t?y ch?n.
Kh?ng coi ?i?m class-agnostic c?a notebook n?y l? c?ng protocol v?i ?i?m
class-aware c?a UCMC. H??ng d?n n?y kh?ng tuy?n b? notebook chung ?? ch?y ???c.


The new experiment selects by sequence-mean single-class HOTA; combined HOTA is reported separately. Use `scripts/tracking/run_tracking_test.py --upload-receipt outputs/tracking/delivery_E10_singleclass_v2/upload_receipt.json` after verified validation upload. This entry point checks frozen selection, source code, calibration and upload receipt before local test. The shared notebook adapter still needs its separate compatibility repair.
