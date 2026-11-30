"""Compare frozen UCMC runs and explain saved errors without retuning."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
from tqdm.auto import tqdm

from scripts.tracking.run_tracking_test import aggregate_saved
from src.analysis.tracking_cases import BOX, diagnose, window_scores
from src.tracking.common import fingerprint, sha256_file, write_json
from src.tracking.evaluation import _iou

SCORES = ["HOTA", "IDF1", "MOTA", "AssA", "DetA"]
COUNTS = ["FP", "FN", "IDS", "Frag"]
GT_ATTRIBUTES = ["sequence", "frame_id", "track_id", "class_id", *BOX,
                 "occlusion_region_count", "truncation"]


def compare_runs(dataset, runs, output):
    """Reject mismatched inputs and write combined and per-sequence comparisons."""
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    manifests, summaries, tables = {}, {}, {}
    for name, run in runs.items():
        run = Path(run)
        manifests[name] = json.loads((run / "run_manifest.json").read_text())
        summaries[name] = json.loads((run / "evaluation/summary.json").read_text())
        tables[name] = pd.read_csv(run / "evaluation/per_sequence.csv").set_index("sequence")
        assert manifests[name]["status"] == "complete", name
        assert summaries[name]["class_mode"] == "class_agnostic", name
        for sequence, digest in summaries[name]["prediction_checksums"].items():
            assert sha256_file(run / "tracks" / f"{sequence}.csv") == digest
        for files in manifests[name]["outputs"].values():
            assert all(sha256_file(run / p) == digest for p, digest in files.items())
    before, after = manifests["Before"], manifests["After"]
    checks = {
        key: before["provenance"].get(key) == after["provenance"].get(key)
        for key in ["sequences", "cameras", "detections", "metadata", "code", "handoff"]
    }
    checks["evaluation_fingerprint"] = (
        summaries["Before"]["evaluation_fingerprint"]
        == summaries["After"]["evaluation_fingerprint"]
    )
    checks["protocol"] = (
        json.loads((Path(runs["Before"]) / "evaluation/protocol.json").read_text())
        == json.loads((Path(runs["After"]) / "evaluation/protocol.json").read_text())
    )
    assert all(checks.values()), checks
    assert len(before["sequences"]) == 40
    checks["all_output_hashes_match"] = True
    write_json(output / "parity_checks.json", checks)
    rows = [{"run": name, **{k: s[k] for k in SCORES + COUNTS},
             "HOTA_sequence_mean": s["sequence_mean"]["HOTA"]}
            for name, s in summaries.items()]
    pd.DataFrame(rows).to_csv(output / "overall.csv", index=False)
    metadata = pd.read_csv(Path(dataset) / "metadata/sequences.csv").set_index("sequence")
    comparison = metadata.loc[before["sequences"], ["sence_weather", "camera_state"]].copy()
    for name, table in tables.items():
        for key in SCORES + COUNTS:
            comparison[f"{key}_{name.lower()}"] = table[key]
    for key in SCORES + COUNTS:
        comparison[f"{key}_delta"] = tables["After"][key] - tables["Before"][key]
    comparison.to_csv(output / "per_sequence_comparison.csv")
    groups = []
    lock_path = Path(runs["After"]).parent / "selection_lock.json"
    if not lock_path.is_file():
        # Fresh run folders reuse the reviewed test membership, never infer difficulty.
        lock_path = Path(__file__).resolve().parents[2] / "outputs/tracking/test_E10_singleclass_v2/selection_lock.json"
    lock = json.loads(lock_path.read_text())
    assert set(lock["sequences"]) == set(before["sequences"])
    write_json(output / "group_membership.json", dict(
        difficulty=lock["difficulty"], sources=lock["difficulty_sources"],
        selection_lock_sha256=sha256_file(lock_path),
    ))
    definitions = [("tracking_difficulty", level, names)
                   for level, names in lock["difficulty"]["tracking"].items()]
    for field in ["sence_weather", "camera_state"]:
        definitions += [(field, str(label), list(part.index))
                        for label, part in comparison.groupby(field)]
    for system, label, names in definitions:
        for name, run in runs.items():
            result = aggregate_saved(Path(run) / "evaluation", names)
            groups.append(dict(system=system, group=label, run=name,
                               sequences=len(names),
                               **{k: result[k] for k in SCORES + COUNTS}))
    pd.DataFrame(groups).to_csv(output / "groups.csv", index=False)
    return comparison


def load_case(dataset, runs, sequence, ground_truth=None):
    """Load one sequence on demand to keep the interactive viewer small."""
    dataset = Path(dataset)
    info = pd.read_csv(dataset / "metadata/sequences.csv").set_index("sequence").loc[sequence]
    if ground_truth is None:
        parts = []
        for chunk in pd.read_csv(dataset / "canonical/annotations.csv",
                                 usecols=GT_ATTRIBUTES, chunksize=200000):
            parts.append(chunk[chunk.sequence.eq(sequence)])
        gt = pd.concat(parts, ignore_index=True)
    else:
        gt = ground_truth[ground_truth.sequence.eq(sequence)].copy()
    annotated = pd.read_csv(dataset / "metadata/annotated_frames.csv")
    frames = annotated.loc[annotated.sequence.eq(sequence), "frame_id"]
    ignored = pd.read_csv(dataset / "canonical/ignored_regions.csv")
    regions = ignored.loc[ignored.sequence.eq(sequence), BOX].to_numpy(float)
    return {
        name: diagnose(gt, pd.read_csv(Path(run) / "tracks" / f"{sequence}.csv"),
                       frames, int(info.num_frames), regions, info.width, info.height,
                       class_mode="class_agnostic")
        for name, run in runs.items()
    }


def fn_detection_context(result, detections, confidence):
    """Separate missed GT by available exported boxes, without assigning causes.

    This is per-box IoU availability, not a one-to-one detector recall metric.
    A box may cover more than one GT; available boxes do not prove association bugs.
    """
    missed = result["events"].query("kind == 'FN'").copy()
    gt = result["gt"].set_index(["frame_id", "track_id"])
    by_frame = {int(f): t for f, t in detections.groupby("frame_id")}
    rows = []
    for frame, events in missed.groupby("frame_id"):
        boxes = gt.loc[[(int(frame), int(g)) for g in events.gt_id], BOX].to_numpy(float)
        det = by_frame.get(int(frame))
        raw = np.zeros(len(boxes))
        eligible = np.zeros(len(boxes))
        if det is not None and len(det):
            db = np.column_stack([det.x1, det.y1, det.x2 - det.x1, det.y2 - det.y1])
            ious = _iou(boxes, db)
            raw = ious.max(axis=1)
            keep = det.confidence.to_numpy() >= confidence
            if keep.any():
                eligible = ious[:, keep].max(axis=1)
        labels = np.where(eligible >= 0.7, "eligible_box_available",
                          np.where(raw >= 0.7, "only_below_confidence",
                                   "no_exported_box_iou_07"))
        rows.extend(dict(frame_id=int(frame), gt_id=int(gid), category=str(label),
                         raw_max_iou=float(a), eligible_max_iou=float(b))
                    for gid, label, a, b in zip(events.gt_id, labels, raw, eligible))
    return pd.DataFrame(rows, columns=["frame_id", "gt_id", "category",
                                       "raw_max_iou", "eligible_max_iou"])


def error_strata(result, info):
    """Describe matched/missed observations by source attributes, with denominators."""
    events = result["events"].dropna(subset=["gt_id"]).copy()
    gt = result["raw_gt"].rename(columns={"track_id": "gt_id"})
    attrs = events.merge(gt.drop(columns="class_id"), on=["frame_id", "gt_id"],
                         validate="one_to_one")
    attrs["height_px"] = pd.cut(attrs.h, [0, 25, 50, 100, np.inf], right=False,
                                 labels=["<25", "25-49", "50-99", ">=100"])
    attrs["border"] = np.where(
        (attrs.x <= 2) | (attrs.y <= 2) | (attrs.x + attrs.w >= info.width - 2)
        | (attrs.y + attrs.h >= info.height - 2), "touching_2px", "interior")
    attrs["occlusion_region"] = np.where(attrs.occlusion_region_count > 0,
                                          "declared", "none_declared")
    attrs["truncation_attribute"] = np.where(attrs.truncation.fillna(0) != 0,
                                              "nonzero", "zero_or_missing")
    attrs["matched"] = attrs.kind.isin(["TP", "IDS"]).astype(int)
    attrs["FN"] = attrs.kind.eq("FN").astype(int)
    attrs["IDS"] = attrs.kind.eq("IDS").astype(int)
    rows = []
    for field in ["height_px", "border", "occlusion_region", "truncation_attribute"]:
        for label, part in attrs.groupby(field, observed=True):
            rows.append(dict(dimension=field, group=str(label), observations=len(part),
                             matched=int(part.matched.sum()), FN=int(part.FN.sum()),
                             IDS=int(part.IDS.sum())))
    return pd.DataFrame(rows)


def analyze_errors(dataset, detections, runs, output):
    """Verify CLEAR counts for both runs and cache compact evidence per sequence."""
    dataset, output, detections = Path(dataset), Path(output), Path(detections)
    output.mkdir(parents=True, exist_ok=True)
    metadata = pd.read_csv(dataset / "metadata/sequences.csv").set_index("sequence")
    manifest = json.loads((Path(runs["After"]) / "run_manifest.json").read_text())
    metrics = {name: pd.read_csv(Path(run) / "evaluation/per_sequence.csv").set_index("sequence")
               for name, run in runs.items()}
    signature = fingerprint(dict(
        analysis_code=sha256_file(Path(__file__)),
        diagnose_code=sha256_file(Path(__file__).with_name("tracking_cases.py")),
        predictions={name: json.loads((Path(p) / "evaluation/summary.json").read_text())["prediction_checksums"]
                     for name, p in runs.items()},
        evaluation_fingerprint=json.loads((Path(runs["After"]) / "evaluation/summary.json").read_text())["evaluation_fingerprint"],
    ))
    windows, tracks, checks, strata, contexts = [], [], [], [], []
    # Read canonical attributes once, then release each sequence's event evidence.
    parts = []
    for chunk in pd.read_csv(dataset / "canonical/annotations.csv",
                             usecols=GT_ATTRIBUTES, chunksize=200000):
        parts.append(chunk[chunk.sequence.isin(manifest["sequences"])])
    ground_truth = pd.concat(parts, ignore_index=True)
    for sequence in tqdm(manifest["sequences"], desc="Verify error evidence", unit="seq"):
        folder = output / sequence
        marker = folder / "complete.json"
        cached = marker.exists() and json.loads(marker.read_text()).get("signature") == signature
        if not cached:
            folder.mkdir(exist_ok=True)
            results = load_case(dataset, runs, sequence, ground_truth)
            det = pd.read_csv(detections / f"{sequence}.csv")
            assert sha256_file(detections / f"{sequence}.csv") == manifest["provenance"]["detections"][sequence]
            for name, result in results.items():
                expected = metrics[name].loc[sequence, COUNTS].astype(int)
                actual = result["frames"][COUNTS].sum().astype(int)
                assert actual.equals(expected), f"Count mismatch: {sequence}/{name}: {actual} != {expected}"
                result["events"].to_csv(folder / f"{name}_events.csv", index=False)
                result["frames"].to_csv(folder / f"{name}_frames.csv")
                result["tracks"].to_csv(folder / f"{name}_tracks.csv", index=False)
                window_scores(result["frames"]).to_csv(folder / f"{name}_windows.csv", index=False)
                error_strata(result, metadata.loc[sequence]).to_csv(folder / f"{name}_strata.csv", index=False)
                config = json.loads((Path(runs[name]) / "run_manifest.json").read_text())["config"]
                fn_detection_context(result, det, config["conf"]).to_csv(folder / f"{name}_fn_context.csv", index=False)
            write_json(marker, dict(signature=signature, counts_match=True))
        for name in runs:
            for collection, suffix in [(windows, "windows"), (tracks, "tracks"),
                                       (strata, "strata"), (contexts, "fn_context")]:
                table = pd.read_csv(folder / f"{name}_{suffix}.csv")
                table["sequence"], table["run"] = sequence, name
                collection.append(table)
            checks.append(dict(sequence=sequence, run=name, **metrics[name].loc[sequence, COUNTS].astype(int).to_dict()))
    for name, parts in [("windows", windows), ("tracks", tracks), ("strata", strata),
                        ("fn_context", contexts)]:
        pd.concat(parts, ignore_index=True).to_csv(output / f"{name}.csv", index=False)
    pd.DataFrame(checks).to_csv(output / "metric_count_checks.csv", index=False)
    write_json(output / "completion.json", dict(signature=signature, sequences=40,
                                                count_checks=80, all_counts_match=True))
