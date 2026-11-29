"""Propose physically constrained homographies, then approve them explicitly.

propose: read a locked registry snapshot, fit the cameras listed in a spec and
write a NEW proposal folder (needs_review records, overlays, lock). Selection
uses reviewer marks, paint centroids and detector boxes, never tracking scores.
approve: copy chosen proposal records into a registry as reviewed, through the
same save_calibration() check the review widget uses.
"""

import argparse
import copy
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.tracking.calibration import read_registry, save_calibration
from src.tracking.common import sha256_file, write_json
from src.tracking.physical import (
    car_boxes,
    click_sensitivity,
    pose_from_matrix,
    scan_focal,
    select_focal,
    size_cells,
    size_quality,
)

SIZE = (960, 540)
POINT_FOCALS = np.geomspace(300, 6000, 90)
JOINT_FOCALS = np.geomspace(300, 4000, 40)


def _far_ratios(boxes, matrices, reference):
    feet = np.c_[(boxes.x1 + boxes.x2) / 2, boxes.y2, np.ones(len(boxes))]
    far = feet[feet[:, 1] <= np.percentile(feet[:, 1], 10)].T

    def distance(a):
        h = np.linalg.inv(a)
        p, o = h @ far, h @ [SIZE[0] / 2, SIZE[1] - 1, 1]
        return np.median(
            np.linalg.norm((p[:2] / p[2]).T - o[:2] / o[2], axis=1)
        )

    return [float(distance(a) / distance(reference)) for a in matrices]


def _fit(camera, old, boxes_window):
    """Return (pick, table, points, lines, frame, boxes used for selection)."""
    kind = camera["kind"]
    if kind == "lane_lines":
        frame = camera["reference_frame"]
        points = [(*camera["origin"], 0.0, 0.0)]
        lines = [
            (u, v, "x", line["x_m"])
            for line in camera["lines"]
            for u, v in line["points"]
        ]
        init = (camera["init_image"], camera["init_ground"])
    else:
        frame = old.get("source_frame") or 1
        points = [
            (*p, *g) for p, g in zip(old["image_points"], old["ground_points"])
        ]
        lines, init = [], (old["image_points"], old["ground_points"])
    boxes = boxes_window(frame)
    if kind == "reviewer_points":
        table = scan_focal(points, lines, init, boxes, POINT_FOCALS, SIZE)
        pick, table = select_focal(table, boxes, SIZE, tolerance=0.5)
    elif kind in ("lane_lines", "reviewer_points_soft"):
        boxes, cells = size_cells(boxes)
        table = scan_focal(
            points,
            lines,
            init,
            boxes,
            JOINT_FOCALS,
            SIZE,
            size_weight=20.0,
            cells=cells,
        )
        pick, table = select_focal(
            table, boxes, SIZE, tolerance=0.05, relative=True
        )
    else:
        raise ValueError(f"Unknown proposal kind: {kind}")
    if pick is None:
        raise ValueError(
            "No physical camera keeps every car below the horizon"
        )
    return pick, table, points, lines, int(frame), boxes


def _record(
    sequence, camera, old, pick, table, points, frame, boxes, all_boxes
):
    a = np.asarray(pick["A"], float)
    focal = float(pick["focal"])
    rvec, tvec = pose_from_matrix(focal, a, SIZE)
    rotation = cv2.Rodrigues(rvec)[0]
    k = np.array(
        [[focal, 0, SIZE[0] / 2], [0, focal, SIZE[1] / 2], [0, 0, 1.0]]
    )
    if camera["kind"] == "lane_lines":
        # A metre rectangle between the first two lanes, for previews/review.
        h = np.linalg.inv(a)
        far_end = h @ [*camera["lines"][0]["points"][-1], 1.0]
        length = float(far_end[1] / far_end[2])
        width = camera["lines"][1]["x_m"]
        ground = [[0, 0], [width, 0], [width, length], [0, length]]
        projected = a @ np.c_[np.array(ground), np.ones(4)].T
        image = (projected[:2] / projected[2]).T.tolist()
        dimensions = dict(width=float(width), length=abs(length))
        evidence = camera["note"]
    else:
        image, ground = old["image_points"], old["ground_points"]
        dimensions = old["dimensions_m"]
        evidence = (
            f"Reviewer corners/dimensions kept ({old.get('evidence')!r}); "
            "pose and focal regularised to a physical camera. "
            + camera.get("note", "")
        ).strip()
    projected = a @ np.c_[np.asarray(ground, float), np.ones(4)].T
    fitted = (projected[:2] / projected[2]).T
    shift = np.linalg.norm(fitted - np.asarray(image, float), axis=1)
    band = table[
        (table.focal >= pick["focal_band_px"][0])
        & (table.focal <= pick["focal_band_px"][1])
    ]
    fit = dict(
        kind=camera["kind"],
        reference_frame=frame,
        focal_band_px=pick["focal_band_px"],
        point_rmse_px=float(pick["rmse"]),
        far_ratio_across_focal_band=_far_ratios(
            boxes, [band.iloc[0].A, band.iloc[-1].A], a
        ),
        qa_window=size_quality(a, boxes, SIZE),
        qa_all_frames=size_quality(a, all_boxes, SIZE),
    )
    if camera["kind"] == "reviewer_points":
        fit["click_noise_far_ratio_p5_p95"] = click_sensitivity(
            points, focal, a, boxes, SIZE
        )
    if camera["kind"] == "lane_lines":
        fit["observations"] = dict(
            origin=camera["origin"], lines=camera["lines"]
        )
    h = np.linalg.inv(a)
    return dict(
        method="homography",
        status="needs_review",
        units="m",
        image_size=list(SIZE),
        image_points=np.asarray(image, float).tolist(),
        ground_points=np.asarray(ground, float).tolist(),
        fitted_image_points=fitted.tolist(),
        max_point_shift_px=float(shift.max()),
        rms_point_shift_px=float(np.sqrt(np.mean(shift**2))),
        dimensions_m=dimensions,
        A_ground_to_image=(a / a[2, 2]).tolist(),
        H_image_to_ground=(h / h[2, 2]).tolist(),
        K=k.tolist(),
        R=rotation.tolist(),
        T=np.asarray(tvec, float).tolist(),
        focal_px=focal,
        assumptions=[
            "Planar road patch",
            "Centred principal point, square pixels, zero skew, no distortion",
            "Rectangle or lane dimensions are supplied priors",
        ],
        geometry_confidence="physical_fit_unmeasured_priors",
        evidence=evidence,
        source_frame=frame,
        fit=fit,
        replaces=dict(
            A_ground_to_image=old["A_ground_to_image"],
            review=old.get("review"),
        ),
    )


def _overlay(dataset, sequence, old, record, path):
    image = cv2.imread(
        str(
            dataset
            / "tracking"
            / sequence
            / "img1"
            / f"{int(record['source_frame']):06d}.jpg"
        )
    )
    tiles = []
    for name, a, colour in (
        ("current", old["A_ground_to_image"], (0, 0, 255)),
        ("proposal", record["A_ground_to_image"], (0, 255, 0)),
    ):
        tile = image.copy()
        a = np.asarray(a, float)
        h = np.linalg.inv(a)
        line = h[2]
        ends = [-(line[0] * u + line[2]) / line[1] for u in (0, SIZE[0] - 1)]
        ends = [int(np.clip(v, -1e4, 1e4)) for v in ends]
        cv2.line(tile, (0, ends[0]), (SIZE[0] - 1, ends[1]), colour, 2)
        origin = h @ [SIZE[0] / 2, SIZE[1] - 1, 1]
        origin = origin[:2] / origin[2]
        side = np.sign((a @ [*origin, 1])[2])
        for x in np.arange(-35, 35.1, 3.5):
            for y in np.arange(-150, 150.1, 5):
                p = a @ [origin[0] + x, origin[1] + y, 1]
                u, v = p[:2] / p[2]
                if p[2] * side > 0 and 0 <= u < SIZE[0] and 0 <= v < SIZE[1]:
                    cv2.circle(tile, (int(u), int(v)), 2, (0, 255, 255), -1)
        cv2.polylines(
            tile,
            [np.array(old["image_points"], np.int32)],
            True,
            (255, 0, 255),
            2,
        )
        if name == "proposal":
            cv2.polylines(
                tile,
                [np.array(record["fitted_image_points"], np.int32)],
                True,
                (0, 255, 0),
                2,
            )
        cv2.putText(
            tile,
            f"{sequence} {name}: line=horizon, dots=3.5x5 m grid",
            (8, 22),
            0,
            0.6,
            (255, 255, 255),
            2,
        )
        tiles.append(tile)
    cv2.imwrite(str(path), np.vstack(tiles), [cv2.IMWRITE_JPEG_QUALITY, 88])


def propose(args):
    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    calibration = args.calibration or ROOT / spec["base_calibration"]
    detections = args.detections or ROOT / spec["detections"]
    if args.output.exists() and any(args.output.iterdir()):
        raise FileExistsError(f"Choose a new proposal folder: {args.output}")
    base = read_registry(calibration)
    args.output.mkdir(parents=True)
    records, summary = {}, []
    for sequence, camera in spec["cameras"].items():
        old = base["sequences"][sequence]["methods"]["homography"]
        path = detections / f"{sequence}.csv"
        pick, table, points, _, frame, boxes = _fit(
            camera, old, lambda f: car_boxes(path, f, size=SIZE)
        )
        record = _record(
            sequence,
            camera,
            old,
            pick,
            table,
            points,
            frame,
            boxes,
            car_boxes(path, size=SIZE),
        )
        records[sequence] = record
        _overlay(
            args.dataset,
            sequence,
            old,
            record,
            args.output / f"{sequence}_compare.jpg",
        )
        current = size_quality(
            np.asarray(old["A_ground_to_image"]),
            car_boxes(path, size=SIZE),
            SIZE,
        )
        new = record["fit"]["qa_all_frames"]
        summary.append(
            dict(
                sequence=sequence,
                kind=camera["kind"],
                focal_px=round(record["focal_px"]),
                point_shift_rms_px=round(record["rms_point_shift_px"], 2),
                behind_pct_current=round(current["behind_pct"], 2),
                behind_pct_new=round(new["behind_pct"], 2),
                horizon_margin_current_px=round(
                    current["horizon_margin_px"], 1
                ),
                horizon_margin_new_px=round(new["horizon_margin_px"], 1),
                size_spread_current=round(current["size_spread"], 3),
                size_spread_new=round(new["size_spread"], 3),
            )
        )
        print(
            f"[PROPOSAL] {sequence}: focal {record['focal_px']:.0f} px",
            flush=True,
        )
    registry = copy.deepcopy(base)
    for sequence, record in records.items():
        registry["sequences"][sequence]["methods"]["homography"] = record
    write_json(args.output / "registry_proposal.json", registry)
    write_json(args.output / "proposals.json", records)
    pd.DataFrame(summary).to_csv(args.output / "summary.csv", index=False)
    write_json(
        args.output / "lock.json",
        dict(
            created_at=datetime.now(timezone.utc).isoformat(),
            spec=str(args.spec),
            spec_sha256=sha256_file(args.spec),
            base_calibration=str(calibration),
            base_calibration_sha256=sha256_file(calibration),
            detections=str(detections),
            registry_proposal_sha256=sha256_file(
                args.output / "registry_proposal.json"
            ),
            sequences=sorted(records),
            tracking_metrics_used=False,
        ),
    )
    print(pd.DataFrame(summary).to_string(index=False))


def approve(args):
    proposals = json.loads(args.proposal.read_text(encoding="utf-8"))
    missing = set(args.sequences) - set(proposals)
    if missing:
        raise ValueError(f"No proposal for {sorted(missing)}")
    for sequence in args.sequences:
        save_calibration(
            args.registry,
            sequence,
            proposals[sequence],
            reviewed=True,
            reviewer=args.reviewer,
            review_notes=args.notes,
        )
        print(f"[APPROVED] {sequence} -> {args.registry}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("propose")
    make.add_argument(
        "--spec",
        type=Path,
        default=ROOT / "configs/tracking/physical_homography_v1.json",
    )
    make.add_argument("--calibration", type=Path)
    make.add_argument("--detections", type=Path)
    make.add_argument(
        "--dataset", type=Path, default=ROOT / "outputs/ua_detrac/dataset_v1.1"
    )
    make.add_argument("--output", type=Path, required=True)
    ok = commands.add_parser("approve")
    ok.add_argument("--proposal", type=Path, required=True)
    ok.add_argument("--registry", type=Path, required=True)
    ok.add_argument("--sequences", nargs="+", required=True)
    ok.add_argument("--reviewer", required=True)
    ok.add_argument("--notes", default="")
    args = parser.parse_args()
    (propose if args.command == "propose" else approve)(args)


if __name__ == "__main__":
    main()
