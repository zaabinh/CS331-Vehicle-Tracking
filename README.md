# CS331 Vehicle Tracking

UA-DETRAC preparation for Detection (YOLO) and Tracking (MOT-style).

Detailed architecture: [data pipeline diagrams](docs/DATA_PIPELINE_DIAGRAM.md),
[tracking pipeline diagrams](docs/ucmc/TRACKING_PIPELINE_DIAGRAM.md), and the
[offline interactive file map](docs/diagrams/pipeline_explorer.html).

Start with [Colab pipeline notebook](notebooks/data/00b_run_pipeline.ipynb), using the raw paths from [download notebook](notebooks/data/00_data_preparation.ipynb).

See [data description](docs/DATA_DESCRIPTION.md) and the [team usage guide](docs/TEAM_USAGE_GUIDE.md) for fixed splits, validation, packaging, Colab setup, and reproducible small-data experiments.

For practical handoff instructions, see the [team usage guide](docs/TEAM_USAGE_GUIDE.md), including separate workflows and data contracts for Detection and Tracking members.

For camera calibration, UCMCTrack smoke runs, class-aware evaluation and bounded
validation tuning, see the [tracking usage guide](docs/ucmc/TRACKING_USAGE_GUIDE.md)
and [tracking notebooks](notebooks/tracking).

Initialize the pinned UCMCTrack dependency and its documented evaluation fixes:

```bash
git submodule update --init --recursive
python scripts/tracking/setup_ucmc.py
pip install -r requirements-tracking.txt
```

Compatibility changes are stored in `patches/ucmc_compat.patch`; see
[patch details](docs/UCMC_LOCAL_PATCHES.md). Applying the patch intentionally
leaves the submodule working tree modified relative to the upstream commit.

The current tracking workflow uses E10 detections: select parameters on Tune-8,
freeze the configuration, then confirm on Hold-out-4. See the
[validation protocol](docs/ucmc/TRACKING_VAL_TUNING_PROTOCOL.md) and the
[frozen-run guide](docs/TRACKING_RERUN_GUIDE.md). The shared three-tracker test
notebook still needs its UCMC adapter/frozen schema and evaluation protocol
aligned before use. Superseded E17/E18 scores and expired Drive deliveries are
not presented as current E10 results.
