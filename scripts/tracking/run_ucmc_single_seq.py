"""Isolated single-sequence runner for UCMCTrack using zaabinh/CS331-Vehicle-Tracking modules."""

import argparse
import configparser
import json
import logging
import math
import re
import sys
import time
import types
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.tracking.common import CLASS_NAMES, sha256_file, write_json
from src.tracking.detections import (
    SOURCE_COLUMNS,
    GroundMapper,
    detections_by_frame,
    normalize_detections,
)
from src.tracking.gmc import load_or_estimate_gmc
from src.tracking.lifecycle import update_tracker
from src.tracking.runner import TRACK_COLUMNS, _Provider, _upstream, interpolate_tracks


def _parse_seqinfo(seq_dir: Path) -> dict:
    ini_path = seq_dir / "seqinfo.ini"
    if not ini_path.is_file():
        raise FileNotFoundError(f"Missing seqinfo.ini: {ini_path}")
    cp = configparser.ConfigParser()
    cp.read(ini_path, encoding="utf-8-sig")
    sec = cp["Sequence"]
    return {
        "name": sec.get("name", seq_dir.name),
        "imDir": sec.get("imDir", "img1"),
        "frameRate": float(sec.get("frameRate", 25.0)),
        "seqLength": int(sec["seqLength"]),
        "imWidth": int(sec["imWidth"]),
        "imHeight": int(sec["imHeight"]),
        "imExt": sec.get("imExt", ".jpg"),
    }


def _load_frozen_params(frozen_yaml: Path) -> dict:
    raw = yaml.safe_load(frozen_yaml.read_text(encoding="utf-8-sig")) or {}
    if isinstance(raw.get("tracking"), dict) and isinstance(raw["tracking"].get("parameters"), dict):
        params = dict(raw["tracking"]["parameters"])
    else:
        params = dict(raw)

    defaults = {
        "conf": 0.4,
        "high_score": 0.6,
        "a1": 40.0,
        "a2": 40.0,
        "wx": 10.0,
        "wy": 10.0,
        "vmax": 15.0,
        "max_age": 30,
        "fps": 25,
        "hp": True,
        "interpolation": False,
        "cmc": True,
        "stabilize": False,
        "preview_frames": 0,
        "boundary_sigma": 10.0,
        "horizon_margin_px": 0.0,
        "class_mode": "shared_vote",
        "fix_coasting": True,
    }
    resolved = {**defaults, **params}
    for k in ("conf", "high_score", "a1", "a2", "wx", "wy", "vmax", "boundary_sigma", "horizon_margin_px"):
        resolved[k] = float(resolved[k])
        if not math.isfinite(resolved[k]):
            raise ValueError(f"Nonfinite parameter {k}")
    if resolved["boundary_sigma"] < 0 or resolved["horizon_margin_px"] < 0:
        raise ValueError("boundary_sigma and horizon_margin_px must be nonnegative")
    resolved["max_age"] = int(resolved["max_age"])
    resolved["fps"] = float(resolved["fps"])
    resolved["preview_frames"] = int(resolved["preview_frames"])
    if resolved["preview_frames"] < 0:
        raise ValueError("preview_frames must be nonnegative")
    for k in ("hp", "interpolation", "cmc", "stabilize", "fix_coasting"):
        if isinstance(resolved[k], str):
            resolved[k] = resolved[k].strip().lower() in ("1", "true", "yes")
        else:
            resolved[k] = bool(resolved[k])
    if resolved["stabilize"]:
        raise NotImplementedError("stabilize=True is not supported in isolated single-seq runner yet")
    if resolved["class_mode"] not in ("separate", "shared_vote"):
        raise ValueError(f"Unsupported class_mode: {resolved['class_mode']}")
    return resolved


def _load_calibration_record(calib_json: Path, sequence: str, im_w: int, im_h: int) -> dict:
    raw = json.loads(calib_json.read_text(encoding="utf-8-sig"))
    if raw.get("schema_version") == 1 and isinstance(raw.get("sequences"), dict):
        entry = raw["sequences"][sequence]
        record = dict(entry.get("methods", {}).get("homography", {}))
    else:
        record = dict(raw)
    if "A_ground_to_image" not in record:
        raise ValueError(f"{sequence}: calibration JSON lacks A_ground_to_image")
    img_sz = record.get("image_size")
    if img_sz is not None and [int(img_sz[0]), int(img_sz[1])] != [int(im_w), int(im_h)]:
        raise ValueError(f"{sequence}: calibration image_size {img_sz} != [{im_w}, {im_h}]")
    return record


def _load_normalized_detections(det_csv: Path, sequence: str, num_frames: int) -> np.ndarray:
    df = pd.read_csv(det_csv)
    if set(SOURCE_COLUMNS).issubset(df.columns):
        return normalize_detections(det_csv, sequence, num_frames)

    cols = {c.lower().strip(): c for c in df.columns}
    f_col = cols.get("frame_id")
    c_col = next((cols[k] for k in ("class_id", "cls", "class", "category_id") if k in cols), None)
    s_col = next((cols[k] for k in ("confidence", "conf", "score", "det_conf") if k in cols), None)
    if f_col is None or c_col is None or s_col is None:
        raise ValueError(f"{sequence}: missing required columns in {list(df.columns)}")

    if all(k in cols for k in ("x1", "y1", "x2", "y2")):
        x1 = pd.to_numeric(df[cols["x1"]], errors="coerce").to_numpy(float)
        y1 = pd.to_numeric(df[cols["y1"]], errors="coerce").to_numpy(float)
        x2 = pd.to_numeric(df[cols["x2"]], errors="coerce").to_numpy(float)
        y2 = pd.to_numeric(df[cols["y2"]], errors="coerce").to_numpy(float)
    elif all(k in cols for k in ("left", "top", "width", "height")):
        x1 = pd.to_numeric(df[cols["left"]], errors="coerce").to_numpy(float)
        y1 = pd.to_numeric(df[cols["top"]], errors="coerce").to_numpy(float)
        x2 = x1 + pd.to_numeric(df[cols["width"]], errors="coerce").to_numpy(float)
        y2 = y1 + pd.to_numeric(df[cols["height"]], errors="coerce").to_numpy(float)
    else:
        raise ValueError(f"{sequence}: missing bbox columns in {list(df.columns)}")

    frame = pd.to_numeric(df[f_col], errors="coerce").to_numpy(float)
    category = pd.to_numeric(df[c_col], errors="coerce").to_numpy(float)
    score = pd.to_numeric(df[s_col], errors="coerce").to_numpy(float)
    values = np.column_stack([frame, category, score, x1, y1, x2, y2])
    if not np.isfinite(values).all():
        raise ValueError(f"{sequence}: nonfinite detection values")
    if (frame != np.floor(frame)).any() or ((frame < 1) | (frame > num_frames)).any():
        raise ValueError(f"{sequence}: invalid frame_id range")
    if (category != np.floor(category)).any() or (~np.isin(category, list(CLASS_NAMES))).any():
        raise ValueError(f"{sequence}: invalid class_id")
    if ((x2 <= x1) | (y2 <= y1)).any():
        raise ValueError(f"{sequence}: bbox width/height must be positive")

    rows = np.column_stack([
        frame,
        np.arange(1, len(values) + 1),
        x1,
        y1,
        x2 - x1,
        y2 - y1,
        score,
        category,
        np.full(len(values), -1),
        np.full(len(values), -1),
    ])
    return rows[np.argsort(frame, kind="stable")]


def _find_images(seq_dir: Path, im_dir: str, im_ext: str, num_frames: int) -> dict:
    folder = seq_dir / im_dir
    if not folder.is_dir():
        raise FileNotFoundError(f"Missing image directory: {folder}")
    files = sorted(folder.glob(f"*{im_ext}"))
    if not files:
        files = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png", ".bmp"))
    images = {}
    for idx, p in enumerate(files, 1):
        m = re.search(r"(\d+)$", p.stem)
        fnum = int(m.group(1)) if m else idx
        images[fnum] = p
    missing = set(range(1, num_frames + 1)) - set(images.keys())
    if missing:
        raise ValueError(f"Missing {len(missing)} image frames under {folder}")
    return images


def run_single_sequence(args) -> dict:
    begin = time.perf_counter()
    seq_info = _parse_seqinfo(args.seq_dir)
    sequence = args.sequence
    num_frames = int(seq_info["seqLength"])
    im_w, im_h = int(seq_info["imWidth"]), int(seq_info["imHeight"])

    params = _load_frozen_params(args.frozen_yaml)
    calib = _load_calibration_record(args.calib_json, sequence, im_w, im_h)

    det_sha256 = sha256_file(args.det_csv)
    rows = _load_normalized_detections(args.det_csv, sequence, num_frames)
    by_frame = detections_by_frame(rows)
    adapt_seconds = time.perf_counter() - begin

    mapper = GroundMapper(calib["A_ground_to_image"], calib.get("image_points"))
    transforms = None
    gmc_manifest = None
    cmc_cache_hit = False
    cmc_started = time.perf_counter()
    if params["cmc"]:
        images = _find_images(args.seq_dir, seq_info["imDir"], seq_info["imExt"], num_frames)
        args.gmc_cache_dir.mkdir(parents=True, exist_ok=True)
        before_cache = {p.name: p.stat().st_mtime_ns for p in args.gmc_cache_dir.glob(f"{sequence}_*.npz")}
        transforms, gmc_manifest = load_or_estimate_gmc(
            sequence, images, by_frame, num_frames, args.gmc_cache_dir, det_sha256
        )
        after_cache = {p.name: p.stat().st_mtime_ns for p in args.gmc_cache_dir.glob(f"{sequence}_*.npz")}
        cmc_cache_hit = bool(before_cache) and (before_cache == after_cache)
    cmc_seconds = time.perf_counter() - cmc_started if params["cmc"] else 0.0

    tracker_cls, kalman_cls = _upstream(ROOT / "UCMC/UCMCTrack")
    provider = _Provider(mapper, transforms)
    kalman_cls.count = 1
    categories = [None] if params["class_mode"] == "shared_vote" else list(CLASS_NAMES.keys())
    trackers = {
        c: tracker_cls(
            params["a1"],
            params["a2"],
            params["wx"],
            params["wy"],
            params["vmax"],
            params["max_age"],
            params["fps"],
            "UA-DETRAC",
            params["high_score"],
            params["cmc"],
            provider,
        )
        for c in categories
    }

    raw, histories, activated = [], {}, set()
    class_votes = {}
    mapped_seconds, update_seconds = 0.0, 0.0

    for frame in range(1, num_frames + 1):
        clock = time.perf_counter()
        class_dets = {c: [] for c in categories}
        for row in by_frame.get(frame, []):
            if float(row[6]) < params["conf"]:
                continue
            detection = types.SimpleNamespace(
                id=int(row[1]),
                conf=float(row[6]),
                bb_left=float(row[2]),
                bb_top=float(row[3]),
                bb_width=float(row[4]),
                bb_height=float(row[5]),
                track_id=0,
                class_id=int(row[7]),
            )
            detection.y, detection.R = mapper.mapto(
                row[2:6], [im_w, im_h], params["boundary_sigma"], params["horizon_margin_px"]
            )
            cat_key = None if params["class_mode"] == "shared_vote" else int(row[7])
            class_dets[cat_key].append(detection)
        mapped_seconds += time.perf_counter() - clock

        clock = time.perf_counter()
        for cat_key, tracker in trackers.items():
            dets = class_dets[cat_key]
            update_tracker(tracker, dets, frame, params["fix_coasting"])

            if params["class_mode"] == "shared_vote":
                for track in tracker.trackers:
                    if 0 <= track.detidx < len(dets):
                        d = dets[track.detidx]
                        votes = class_votes.setdefault(track.id, np.zeros(len(CLASS_NAMES)))
                        votes[d.class_id] += d.conf

            for tidx in tracker.confirmed_idx:
                track = tracker.trackers[tidx]
                if not 0 <= track.detidx < len(dets):
                    continue
                d = dets[track.detidx]
                raw.append([frame, track.id, d.class_id, d.bb_left, d.bb_top, d.bb_width, d.bb_height, d.conf])
                activated.add(track.id)

            if params["hp"]:
                for tidx in tracker.tentative_idx + tracker.confirmed_idx:
                    track = tracker.trackers[tidx]
                    if 0 <= track.detidx < len(dets):
                        d = dets[track.detidx]
                        histories.setdefault(track.id, {})[frame] = [
                            frame, track.id, d.class_id, d.bb_left, d.bb_top, d.bb_width, d.bb_height, d.conf
                        ]
        update_seconds += time.perf_counter() - clock

    post_started = time.perf_counter()
    if params["hp"]:
        padded = [r for tid in sorted(activated) for r in histories.get(tid, {}).values()]
        table = pd.DataFrame(padded, columns=TRACK_COLUMNS)
    else:
        table = pd.DataFrame(raw, columns=TRACK_COLUMNS)

    if not table.empty:
        if params["class_mode"] == "shared_vote":
            labels = {tid: int(np.argmax(v)) for tid, v in class_votes.items()}
            table["class_id"] = table["track_id"].map(labels).astype(int)
        if params["interpolation"]:
            table = interpolate_tracks(table, params["max_age"])
        table = table.sort_values(["frame_id", "track_id"]).reset_index(drop=True)
    post_seconds = time.perf_counter() - post_started

    args.output_dir.mkdir(parents=True, exist_ok=True)
    pred_dir = args.output_dir / "predictions"
    pred_dir.mkdir(parents=True, exist_ok=True)
    pred_txt = pred_dir / f"{sequence}.txt"
    pred_csv = pred_dir / f"{sequence}_class_aware.csv"
    table.to_csv(pred_csv, index=False)

    if table.empty:
        pred_txt.write_text("", encoding="utf-8")
        frames_with_tracks = 0
        unique_ids = 0
    else:
        mot = table[["frame_id", "track_id", "x", "y", "w", "h", "confidence"]].copy()
        mot["frame_id"] = mot["frame_id"].astype(int)
        mot["track_id"] = mot["track_id"].astype(int)
        mot["u1"], mot["u2"], mot["u3"] = -1, -1, -1
        mot.to_csv(pred_txt, header=False, index=False)
        frames_with_tracks = int(table["frame_id"].nunique())
        unique_ids = int(table["track_id"].nunique())

    if gmc_manifest is not None:
        write_json(args.output_dir / "gmc_manifest.json", gmc_manifest)

    tracking_seconds = cmc_seconds + mapped_seconds + update_seconds + post_seconds
    no_cmc_seconds = mapped_seconds + update_seconds + post_seconds
    total_seconds = time.perf_counter() - begin

    report = {
        "status": "passed",
        "tracker": {
            "algorithm": "UCMCTrack",
            "variant": "e10_singleclass_v2_cmc" if params["cmc"] else "e10_singleclass_v2_nocmc",
            "runner": "scripts/tracking/run_ucmc_single_seq.py",
        },
        "tracker_config": params,
        "calibration_summary": {
            "method": calib.get("method", "homography"),
            "review_status": calib.get("status", "unknown"),
        },
        "sequence": {
            "name": sequence,
            "width": im_w,
            "height": im_h,
            "fps": seq_info["frameRate"],
            "num_frames": num_frames,
        },
        "counts": {
            "frames": num_frames,
            "detections": int(len(rows)),
            "track_rows": int(len(table)),
            "frames_without_tracks": int(num_frames - frames_with_tracks),
            "unique_track_ids": unique_ids,
        },
        "timing": {
            "adapter_seconds": round(adapt_seconds, 6),
            "cmc_seconds": round(cmc_seconds, 6),
            "mapping_seconds": round(mapped_seconds, 6),
            "tracker_seconds": round(update_seconds, 6),
            "postprocess_seconds": round(post_seconds, 6),
            "tracking_seconds": round(tracking_seconds, 6),
            "total_seconds": round(total_seconds, 6),
            "cmc_cache_hit": cmc_cache_hit,
            "fps": round(num_frames / max(tracking_seconds, 1e-6), 4),
            "pure_tracker_fps": round(num_frames / max(update_seconds, 1e-6), 4),
            "no_cmc_fps": round(num_frames / max(no_cmc_seconds, 1e-6), 4),
        },
    }
    write_json(args.output_dir / "run_report.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sequence", required=True)
    parser.add_argument("--seq-dir", type=Path, required=True)
    parser.add_argument("--det-csv", type=Path, required=True)
    parser.add_argument("--calib-json", type=Path, required=True)
    parser.add_argument("--frozen-yaml", type=Path, required=True)
    parser.add_argument("--gmc-cache-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    report = run_single_sequence(args)
    print(
        f"[UCMCTrack] {args.sequence}: frames={report['counts']['frames']} "
        f"tracks={report['counts']['unique_track_ids']} rows={report['counts']['track_rows']} "
        f"fps={report['timing']['fps']:.2f} pure_fps={report['timing']['pure_tracker_fps']:.2f}"
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    main()
