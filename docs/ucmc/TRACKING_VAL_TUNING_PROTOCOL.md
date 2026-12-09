# UCMC E10 validation protocol, aligned with DeepSORT and OC-SORT

## Selection and evaluation

Only UCMC is rerun. Detection E10, fixed train/val/test splits and reviewed camera matrices remain unchanged. Evaluation collapses all vehicle labels into one class; tracking retains `shared_vote` and original class labels in CSV outputs.

Tune-8: MVI_20012, MVI_20051, MVI_20061, MVI_39771, MVI_39781, MVI_40991, MVI_63521, MVI_63554.

Hold-out-4: MVI_20052, MVI_39811, MVI_40732, MVI_40871. Freeze selection before confirmation; never reselect from holdout or test.

Rank complete Tune-8 configurations by mean sequence HOTA rounded to 0.01 points, mean IDF1, mean MOTA, fewer summed IDS, then lower HOTA standard deviation. Runtime and configuration ID provide deterministic final ties. This follows the primary ranking in the other tuning notebooks. OC-SORT additionally has an algorithm-specific BYTE preference policy; the search spaces and budgets are not identical.

Report combined TrackEval HOTA/IDF1 separately from sequence means. CLEAR/Identity IoU is 0.7; HOTA uses its standard 0.05-0.95 thresholds. Score scale is 0-100; counts are integers. XML-declared frames only, IDs kept across annotation gaps, symmetric GT/prediction visible-union ignore overlap >=0.5, no extra size/truncation/occlusion GT filtering. The other notebooks load their evaluator from Drive: complete implementation equivalence requires verifying that external code and its frozen policy, not just matching metric names.

## Search budget

Baseline: `configs/tracking/val_e10.yaml`, with lifecycle fix enabled.

Up to 25 slots: baseline, 19 one-factor variants, one combined numeric configuration, HP/interpolation/CMC ablations, then a combined improved configuration. Duplicate configurations reuse cached results. Added values: confidence 0.15/0.25/0.40, high score 0.40/0.80, association gate 80, process noise 3, max age 20/45/60. The original values remain. The budget and candidates are fixed before inspecting new validation scores.

The prior class-aware experiment stays intact. Predictions may be imported into the new experiment only after all source/output checksums and unchanged tracking code/configuration are verified. Import records must retain original provenance. Metrics are recomputed under the new evaluation policy.

## Running

Use `.venv-tracking` locally or the tracking dependencies on Colab. Notebook: `notebooks/tracking/02_ucmc_validation_and_tuning.ipynb`. New output: `outputs/tracking/val_E10_singleclass_v2`.

```powershell
python scripts/tracking/tracking_pipeline.py tune --split val --config configs/tracking/val_e10.yaml --calibration outputs/tracking/calibration/registry_reviewed_physical_v1_4f0dde18.json --output outputs/tracking/val_E10_singleclass_v2 --max-trials 25 --fix-coasting --resume
python scripts/tracking/tracking_pipeline.py confirm-val --split val --calibration outputs/tracking/calibration/registry_reviewed_physical_v1_4f0dde18.json --output outputs/tracking/val_E10_singleclass_v2
```

Freeze files: `frozen_for_test/selection.json`, `ucmc_frozen_for_test.yaml`, `calibration.json`, `detection_handoff.json`, and `confirmation.json`. Publish the validated bundle to Drive before starting local test. Use these exact files on all 40 test sequences, then evaluate with `--evaluation-class-mode class_agnostic`. Do not tune after viewing test scores. Holdout/test were inspected historically; do not describe them as never-seen data across the entire project.


## Code layout after synchronization (2026-12-09)

DeepSORT/OC-SORT adapters and evaluators are now included in this repository; their notebooks live under notebooks/tracking. Frozen E10 test inputs are under configs/frozen. Historical paths in the comparison above describe the original tuning sessions; use docs/tracking/USAGE.md for current execution paths. The tuning policy and reported measurements are unchanged.
