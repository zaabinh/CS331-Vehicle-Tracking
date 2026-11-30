"""Bounded validation tuning and smoke comparison of camera methods."""

import json
from pathlib import Path

import pandas as pd

from .calibration import resolve_calibration
from .common import (
    BASELINE,
    ROOT,
    UPSTREAM,
    environment_versions,
    fingerprint,
    read_sequences,
    resolve_config,
    sha256_file,
    write_json,
)
from .evaluation import evaluate_run, evaluation_fingerprint
from .runner import run_tracking

SMOKE_SEQUENCES = ["MVI_20012", "MVI_39811", "MVI_63521"]
# Same development partition as the DeepSORT and OC-SORT notebooks.
TUNE_SEQUENCES = [
    "MVI_20012",
    "MVI_20051",
    "MVI_20061",
    "MVI_39771",
    "MVI_39781",
    "MVI_40991",
    "MVI_63521",
    "MVI_63554",
]
HOLDOUT_SEQUENCES = ["MVI_20052", "MVI_39811", "MVI_40732", "MVI_40871"]
OFAT_VARIANTS = [
    ("conf_005", "conf", {"conf": 0.05}),
    ("conf_020", "conf", {"conf": 0.2}),
    ("conf_030", "conf", {"conf": 0.3}),
    ("high_070", "high_score", {"high_score": 0.7}),
    ("a_020", "association", {"a1": 20.0, "a2": 20.0}),
    ("a_060", "association", {"a1": 60.0, "a2": 60.0}),
    ("w_001", "noise", {"wx": 1.0, "wy": 1.0}),
    ("vmax_005", "vmax", {"vmax": 0.5}),
    ("age_015", "max_age", {"max_age": 15}),
    ("conf_015", "conf", {"conf": 0.15}),
    ("conf_025", "conf", {"conf": 0.25}),
    ("conf_040", "conf", {"conf": 0.4}),
    ("high_040", "high_score", {"high_score": 0.4}),
    ("high_080", "high_score", {"high_score": 0.8}),
    ("a_080", "association", {"a1": 80.0, "a2": 80.0}),
    ("w_003", "noise", {"wx": 3.0, "wy": 3.0}),
    ("age_020", "max_age", {"max_age": 20}),
    ("age_045", "max_age", {"max_age": 45}),
    ("age_060", "max_age", {"max_age": 60}),
]
TRIAL_SLOTS = len(OFAT_VARIANTS) + 6
SELECTION_POLICY = (
    "Class-agnostic Tune-8 sequence-mean HOTA rounded to 0.01, "
    "mean IDF1, mean MOTA, fewer IDS, lower HOTA standard deviation"
)


def _val(dataset):
    metadata = read_sequences(dataset)
    selected = sorted(
        s for s, info in metadata.items() if info["split"] == "val"
    )
    if len(selected) != 12:
        raise ValueError(
            "Full validation requires the fixed 12-sequence val split"
        )
    manifest = json.loads(
        (Path(dataset) / "metadata/manifest.json").read_text()
    )
    if set(selected) != set(manifest["splits"]["val"]):
        raise ValueError(
            "Validation metadata differs from the dataset manifest"
        )
    return selected


def validation_groups(dataset):
    """Reject a changed split before selecting any tracking parameters."""
    if set(_val(dataset)) != set(TUNE_SEQUENCES + HOLDOUT_SEQUENCES):
        raise ValueError(
            "Expected the shared Tune-8 / Hold-out-4 validation split"
        )
    return sorted(TUNE_SEQUENCES), sorted(HOLDOUT_SEQUENCES)


def _inputs(detections, selected):
    """Bind an experiment to source CSV bytes rather than its folder name."""
    folder = Path(detections)
    return {
        name: sha256_file(folder / name)
        for name in [
            "detection_handoff_config.json",
            *[f"{s}.csv" for s in selected],
        ]
    }


def _code(upstream):
    """Fingerprint the mapper, lifecycle and upstream tracker code."""
    files = [
        *Path(__file__).parent.glob("*.py"),
        *Path(upstream, "tracker").glob("*.py"),
    ]
    return {str(p.resolve()): sha256_file(p) for p in sorted(files)}


def _preflight(calibration, selected, methods):
    records, errors = {}, []
    for method in methods:
        records[method] = {}
        for sequence in selected:
            try:
                records[method][sequence] = resolve_calibration(
                    calibration, sequence, method
                )
            except (ValueError, KeyError, FileNotFoundError) as exc:
                errors.append(f"{method}/{sequence}: {exc}")
    if errors:
        raise ValueError(
            "Camera review is pending; no experiment started:\n"
            + "\n".join(errors)
        )
    return records


def _start(output, context, resume):
    output = Path(output)
    path = output / "experiment.json"
    identity = fingerprint(context)
    if path.is_file():
        previous = json.loads(path.read_text())
        if not resume or previous["fingerprint"] != identity:
            raise ValueError(
                "Experiment inputs/calibration/protocol changed or resume "
                "disabled; use new output"
            )
    elif output.exists() and any(output.iterdir()):
        raise FileExistsError("Experiment directory is not empty")
    output.mkdir(parents=True, exist_ok=True)
    manifest = dict(status="running", fingerprint=identity, context=context)
    write_json(path, manifest)
    return output, manifest


def _rank(result):
    return (
        -round(result["HOTA"], 2),
        -result["IDF1"],
        -result["MOTA"],
        result["IDS"],
        result.get("HOTA_std", 0),
        result["runtime_seconds"],
        result["config_id"],
    )


def _trial(
    dataset,
    detections,
    calibration,
    output,
    config,
    method,
    selected,
    upstream,
    resume,
    role,
    fix_coasting=False,
    evaluation_mode="class_aware",
    sequence_mean=False,
):
    key = fingerprint(
        dict(method=method, config=config, fix_coasting=fix_coasting)
    )[:16]
    run = Path(output) / "runs" / key
    # Verify runner provenance even when a result already exists.
    manifest = run_tracking(
        dataset,
        detections,
        calibration,
        run,
        config,
        method,
        selected,
        resume,
        upstream,
        fix_coasting=fix_coasting,
    )
    metrics = evaluate_run(
        dataset, run, upstream, selected, class_mode=evaluation_mode
    )
    scores = {**metrics, **metrics.get("sequence_mean", {})} if sequence_mean else metrics
    return dict(
        config_id=key,
        role=role,
        config=config,
        run_dir=str(run.resolve()),
        **{
            name: scores[name]
            for name in [
                "HOTA",
                "IDF1",
                "MOTA",
                "AssA",
                "DetA",
                "IDS",
                "FP",
                "FN",
                "Frag",
            ]
        },
        HOTA_std=metrics.get("sequence_hota_std", 0),
        combined_HOTA=metrics["HOTA"],
        combined_IDF1=metrics["IDF1"],
        evaluation_class_mode=evaluation_mode,
        runtime_seconds=manifest["runtime_seconds"],
    )


def run_smoke(
    dataset,
    detections,
    calibration,
    output,
    upstream=None,
    resume=True,
    config=None,
):
    """Compare both reviewed camera methods on three complete videos."""
    upstream = Path(upstream or UPSTREAM)
    if set(SMOKE_SEQUENCES) - set(_val(dataset)):
        raise ValueError("Smoke sequences differ from the fixed val split")
    cameras = _preflight(calibration, SMOKE_SEQUENCES, ["homography", "krt"])
    config = {**BASELINE, "preview_frames": 150, **(config or {})}
    context = dict(
        cameras=cameras,
        config=config,
        sequences=SMOKE_SEQUENCES,
        evaluation=evaluation_fingerprint(dataset, upstream, SMOKE_SEQUENCES),
    )
    output, manifest = _start(output, context, resume)
    results = []
    for method in ["homography", "krt"]:
        result = _trial(
            dataset,
            detections,
            calibration,
            output,
            config,
            method,
            SMOKE_SEQUENCES,
            upstream,
            resume,
            method,
        )
        result["method"] = method
        results.append(result)
        pd.DataFrame(
            [{k: v for k, v in r.items() if k != "config"} for r in results]
        ).to_csv(output / "camera_comparison.csv", index=False)
    best = min(results, key=lambda r: (-r["HOTA"], -r["IDF1"]))
    recommendation = dict(
        recommended_method=best["method"],
        comparisons=results,
        selection="HOTA then IDF1; exact tie selects homography",
        next_step="Review and freeze selected method on all 12 val sequences",
    )
    write_json(output / "selected_method_recommendation.json", recommendation)
    metadata = read_sequences(dataset)
    smoke_frames = sum(int(metadata[s]["num_frames"]) for s in SMOKE_SEQUENCES)
    val_frames = sum(int(metadata[s]["num_frames"]) for s in _val(dataset))
    write_json(
        output / "runtime_estimate.json",
        dict(
            smoke_frames=smoke_frames,
            validation_frames=val_frames,
            full_val_seconds={
                r["method"]: r["runtime_seconds"] * val_frames / smoke_frames
                for r in results
            },
            limitations=(
                "Linear estimate from measured smoke tracking+I/O; "
                "excludes evaluation and cold CMC cache."
            ),
        ),
    )
    manifest.update(status="complete", recommended_method=best["method"])
    write_json(output / "experiment.json", manifest)
    return recommendation


def tune(
    dataset,
    detections,
    calibration,
    output,
    method="homography",
    upstream=None,
    resume=True,
    max_trials=TRIAL_SLOTS,
    config=None,
    fix_coasting=True,
    progress=False,
):
    """Select on Tune-8 only; Hold-out-4 is reserved for confirmation."""
    if not isinstance(max_trials, int) or not 1 <= max_trials <= TRIAL_SLOTS:
        raise ValueError(f"max_trials must be an integer in 1..{TRIAL_SLOTS}")
    import yaml
    from tqdm.auto import tqdm

    upstream = Path(upstream or UPSTREAM)
    selected, holdout = validation_groups(dataset)
    if config is None:
        config = yaml.safe_load(
            (ROOT / "configs/tracking/val_e10.yaml").read_text(
                encoding="utf-8"
            )
        )
    baseline_config = resolve_config(config)
    cameras = _preflight(calibration, selected, [method])
    context = dict(
        cameras=cameras,
        method=method,
        sequences=selected,
        evaluation=evaluation_fingerprint(
            dataset, upstream, selected, class_mode="class_agnostic"
        ),
        detections=_inputs(detections, selected),
        tuning_code=sha256_file(__file__),
        tracking_code=_code(upstream),
        environment=environment_versions(),
        baseline=baseline_config,
        variants=OFAT_VARIANTS,
        fix_coasting=fix_coasting,
        holdout_sequences=holdout,
        selection=SELECTION_POLICY,
        evaluation_class_mode="class_agnostic",
        planned_slots=TRIAL_SLOTS,
    )
    previous = Path(output) / "experiment.json"
    if (Path(output) / "frozen_for_test/selection.json").is_file():
        saved = json.loads(previous.read_text())
        if not resume or saved["fingerprint"] != fingerprint(context):
            raise ValueError(
                "Frozen experiment changed; use a new output directory"
            )
        return saved
    output, manifest = _start(output, context, resume)
    history, unique = [], {}
    bar = tqdm(
        total=max_trials,
        desc="Tune-8 configurations",
        unit="trial",
        disable=not progress,
    )

    def execute(role, config):
        if len(history) >= max_trials:
            return None
        result = _trial(
            dataset,
            detections,
            calibration,
            output,
            config,
            method,
            selected,
            upstream,
            resume or bool(history),
            role,
            fix_coasting=fix_coasting,
            evaluation_mode="class_agnostic",
            sequence_mean=True,
        )
        history.append(result)
        unique[result["config_id"]] = result
        ordered = sorted(unique.values(), key=_rank)
        rows = [
            {
                **{k: v for k, v in r.items() if k != "config"},
                "config_json": json.dumps(r["config"], sort_keys=True),
            }
            for r in ordered
        ]
        pd.DataFrame(rows).to_csv(output / "leaderboard.csv", index=False)
        pd.DataFrame(
            [{k: v for k, v in r.items() if k != "config"} for r in history]
        ).to_csv(output / "trials.csv", index=False)
        write_json(
            output / "best_config.json",
            dict(
                method=method,
                **ordered[0],
                fix_coasting=fix_coasting,
                dataset_role="val_tune8",
            ),
        )
        (output / "best_config.yaml").write_text(
            yaml.safe_dump(ordered[0]["config"], sort_keys=True),
            encoding="utf-8",
        )
        bar.update(1)
        bar.set_postfix(HOTA=f"{result['HOTA']:.3f}", role=role)
        print(
            f"[TUNE] {len(history)}/{TRIAL_SLOTS} {role}: "
            f"HOTA={result['HOTA']:.3f}, IDF1={result['IDF1']:.3f}",
            flush=True,
        )
        return result

    try:
        baseline = execute("baseline", baseline_config)
        tested = []
        for role, group, change in OFAT_VARIANTS:
            trial = execute(role, {**baseline_config, **change})
            if trial is not None:
                tested.append((group, change, trial))
        combined = dict(baseline_config)
        for group in dict.fromkeys(g for g, _, _ in tested):
            improving = [
                (change, r)
                for g, change, r in tested
                if g == group and r["HOTA"] > baseline["HOTA"]
            ]
            if improving:
                change, _ = min(improving, key=lambda pair: _rank(pair[1]))
                combined.update(change)
        reference = execute("combined_parameters", combined)
        if reference:
            switches = {}
            for option in ["hp", "interpolation", "cmc"]:
                trial = execute(
                    f"ablation_{option}",
                    {**combined, option: not combined[option]},
                )
                switches[option] = (
                    not combined[option]
                    if trial and trial["HOTA"] > reference["HOTA"]
                    else combined[option]
                )
            execute("ablation_combined_improvements", {**combined, **switches})
        manifest.update(
            status="complete",
            trial_slots=len(history),
            unique_configurations=len(unique),
            full_schedule_completed=len(history) == TRIAL_SLOTS,
            best=sorted(unique.values(), key=_rank)[0],
        )
    except Exception as exc:
        manifest.update(
            status="failed", error=str(exc), trial_slots=len(history)
        )
        write_json(output / "experiment.json", manifest)
        raise
    finally:
        bar.close()
    write_json(output / "experiment.json", manifest)
    return manifest


def confirm_validation(
    dataset, detections, calibration, output, upstream=None, progress=False
):
    """Freeze the Tune-8 winner before comparing it on Hold-out-4."""
    import shutil
    import yaml
    from tqdm.auto import tqdm

    output, upstream = Path(output), Path(upstream or UPSTREAM)
    selected, holdout = validation_groups(dataset)
    experiment = json.loads((output / "experiment.json").read_text())
    context = experiment["context"]
    if (
        experiment["status"] != "complete"
        or not experiment["full_schedule_completed"]
    ):
        raise ValueError(f"Complete all {TRIAL_SLOTS} Tune-8 slots before confirmation")
    if (
        context["sequences"] != selected
        or context["detections"] != _inputs(detections, selected)
        or context["tuning_code"] != sha256_file(__file__)
        or context["tracking_code"] != _code(upstream)
        or context["environment"] != environment_versions()
        or context["evaluation"]
        != evaluation_fingerprint(
            dataset, upstream, selected, class_mode="class_agnostic"
        )
        or context["cameras"]
        != _preflight(calibration, selected, [context["method"]])
    ):
        raise ValueError(
            "Tune-8 inputs changed after selection; use a new experiment"
        )
    winner = experiment["best"]
    frozen = output / "frozen_for_test"
    selection = dict(
        experiment_fingerprint=experiment["fingerprint"],
        config_id=winner["config_id"],
        config=winner["config"],
        method=context["method"],
        fix_coasting=context["fix_coasting"],
        tuning_sequences=selected,
        confirmation_sequences=holdout,
        selection_metric=SELECTION_POLICY,
        evaluation_class_mode="class_agnostic",
        calibration_sha256=sha256_file(calibration),
        handoff_sha256=sha256_file(
            Path(detections) / "detection_handoff_config.json"
        ),
        test_executed_by_this_experiment=False,
    )
    lock = frozen / "selection.json"
    if lock.is_file() and json.loads(lock.read_text()) != selection:
        raise ValueError("Frozen selection changed; use a new experiment")
    # Persist the selection before reading any Hold-out-4 metrics.
    write_json(lock, selection)
    (frozen / "ucmc_frozen_for_test.yaml").write_text(
        yaml.safe_dump(winner["config"], sort_keys=True), encoding="utf-8"
    )
    shutil.copy2(calibration, frozen / "calibration.json")
    shutil.copy2(
        Path(detections) / "detection_handoff_config.json",
        frozen / "detection_handoff.json",
    )
    cameras = _preflight(calibration, holdout, [context["method"]])
    confirmation_context = dict(
        selection=selection,
        cameras=cameras,
        detections=_inputs(detections, holdout),
        evaluation=evaluation_fingerprint(
            dataset, upstream, holdout, class_mode="class_agnostic"
        ),
    )
    target, manifest = _start(output / "holdout", confirmation_context, True)
    jobs = [("baseline", context["baseline"]), ("selected", winner["config"])]
    results = []
    try:
        for role, config in tqdm(
            jobs, desc="Hold-out-4 confirmation", disable=not progress
        ):
            results.append(
                _trial(
                    dataset,
                    detections,
                    calibration,
                    target,
                    config,
                    context["method"],
                    holdout,
                    upstream,
                    True,
                    role,
                    fix_coasting=context["fix_coasting"],
                    evaluation_mode="class_agnostic",
                    sequence_mean=True,
                )
            )
        pd.DataFrame(
            [{k: v for k, v in r.items() if k != "config"} for r in results]
        ).to_csv(target / "comparison.csv", index=False)
        manifest.update(
            status="complete", results=results, selection_changed=False
        )
    except Exception as exc:
        manifest.update(status="failed", error=str(exc))
        write_json(target / "experiment.json", manifest)
        raise
    write_json(target / "experiment.json", manifest)
    write_json(frozen / "confirmation.json", manifest)
    return manifest
