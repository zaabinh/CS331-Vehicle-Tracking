"""Package the frozen E10 validation experiment before any test execution."""

import argparse
import copy
import csv
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.tracking.package_tracking_delivery import archive
from src.tracking.common import fingerprint, sha256_file, write_json
from src.tracking.evaluation import evaluate_run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--experiment",
        type=Path,
        default=ROOT / "outputs/tracking/val_E10_singleclass_v2",
    )
    parser.add_argument(
        "--dataset", type=Path, default=ROOT / "outputs/ua_detrac/dataset_v1.1"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "outputs/tracking/delivery_E10_singleclass_v2",
    )
    args = parser.parse_args()
    frozen = args.experiment / "frozen_for_test"
    confirmation = json.loads((frozen / "confirmation.json").read_text())
    experiment = json.loads((args.experiment / "experiment.json").read_text())
    if confirmation["status"] != "complete" or confirmation["selection_changed"]:
        raise ValueError("Complete frozen validation confirmation first")
    winner = experiment["best"]
    holdout = next(r for r in confirmation["results"] if r["role"] == "selected")
    merged = args.experiment / "val_selected"
    manifests = []
    for result in (winner, holdout):
        run = Path(result["run_dir"])
        manifest = json.loads((run / "run_manifest.json").read_text())
        if manifest["status"] != "complete" or manifest["config"] != winner["config"]:
            raise ValueError("Winner outputs are incomplete or configurations differ")
        for sequence, outputs in manifest["outputs"].items():
            for relative, digest in outputs.items():
                source = run / relative
                if sha256_file(source) != digest:
                    raise ValueError(f"Prediction changed: {source}")
                target = merged / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
        manifests.append(manifest)
    value = copy.deepcopy(manifests[0])
    value["sequences"] = sorted(s for m in manifests for s in m["sequences"])
    if len(value["sequences"]) != 12 or len(set(value["sequences"])) != 12:
        raise ValueError("Expected 12 distinct val sequences")
    for key in ("outputs", "sequence_reports"):
        value[key] = {s: r for m in manifests for s, r in m[key].items()}
    value["provenance"]["sequences"] = value["sequences"]
    for key in ("cameras", "detections", "images"):
        if key in value["provenance"]:
            value["provenance"][key] = {
                s: r for m in manifests for s, r in m["provenance"][key].items()
            }
    value["fingerprint"] = fingerprint(value["provenance"])
    value["runtime_seconds"] = sum(m["runtime_seconds"] for m in manifests)
    value["merged_from_validation_partitions"] = [winner["run_dir"], holdout["run_dir"]]
    value.pop("imported_predictions", None)
    write_json(merged / "run_manifest.json", value)
    summary = evaluate_run(args.dataset, merged, class_mode="class_agnostic")
    with (args.experiment / "trials.csv").open() as stream:
        baseline = next(csv.DictReader(stream))
    records = [("Tune-8 baseline", baseline), ("Tune-8 selected", winner)]
    records += [("Holdout-4 " + r["role"], r) for r in confirmation["results"]]
    columns = ["HOTA", "IDF1", "MOTA", "DetA", "AssA", "IDS", "FP", "FN"]
    table = ["| Group | " + " | ".join(columns) + " |", "|---|" + "---|" * len(columns)]
    for name, row in records:
        cells = [
            (
                f"{float(row[k]):.3f}"
                if k not in ("IDS", "FP", "FN")
                else str(int(float(row[k])))
            )
            for k in columns
        ]
        table.append("| " + name + " | " + " | ".join(cells) + " |")
    report = "\n".join(
        [
            "# Báo cáo UCMCTrack E10: thống nhất tuning một class",
            "",
            "Test status: pending. Validation hoàn tất; test chỉ bắt đầu sau khi upload và xác minh gói frozen trên Drive.",
            "",
            "## Các thay đổi và động cơ",
            "",
            "- `src/tracking/evaluation.py`: thêm `class_mode=class_agnostic`, gộp nhãn thành vehicle khi chấm; giữ nguyên CSV tracking. Mục đích: đo khả năng duy trì quỹ đạo theo cùng hướng chấm một class của notebook test chung.",
            "- `src/tracking/tuning.py`: chọn bằng HOTA trung bình Tune-8 làm tròn 0,01, sau đó IDF1, MOTA, ít IDS và độ lệch chuẩn HOTA thấp hơn. HOTA tổng hợp TrackEval lưu riêng. Mục đích: khớp tiêu chí chính của DeepSORT/OC-SORT.",
            "- Mở rộng lên 25 slots định trước (19 OFAT, baseline, kết hợp và ablation). Giá trị thêm: conf 0.15/0.25/0.40, high score 0.40/0.80, a1=a2=80, wx=wy=3, max_age=20/45/60. Không chọn grid bằng điểm test.",
            "- `scripts/tracking/run_tracking_test.py`: yêu cầu confirmation và biên nhận upload; kiểm tra config/code/calibration/handoff, bắt buộc camera reviewed, chấm một class và tổng hợp độ khó từ metric internals.",
            "- `scripts/tracking/package_validation.py`: ghép predictions winner của Tune-8 và Holdout-4 thành đủ 12 val sequences, kiểm tra checksum và đóng gói code/frozen/results trước test.",
            "- `notebooks/tracking/02_ucmc_validation_and_tuning.ipynb`: output mới, 25 slots, tiến trình tqdm và giải thích tiêu chí mới. Không sửa hoặc chạy tuning DeepSORT/OC-SORT.",
            "- `src/tracking/common.py`: bản sửa lỗi ghi JSON trước đó dùng file tạm riêng và retry PermissionError có giới hạn; không thay thuật toán tracking.",
            "",
            "## Kết quả validation",
            "",
            f"Đã hoàn thành {experiment['trial_slots']} slots / {experiment['unique_configurations']} cấu hình khác nhau. Winner `{winner['config_id']}`. Holdout không thay đổi lựa chọn.",
            "",
            "Bảng dưới dùng trung bình metric từng sequence; IDS/FP/FN là tổng. Thang điểm 0–100.",
            "",
            *table,
            "",
            f"Full val 12 sequences (TrackEval combined): HOTA={summary['HOTA']:.3f}, IDF1={summary['IDF1']:.3f}, MOTA={summary['MOTA']:.3f}. HOTA trung bình video={summary['sequence_mean']['HOTA']:.3f}.",
            "",
            "Cấu hình được khóa:",
            "",
            "```json",
            json.dumps(winner["config"], indent=2),
            "```",
            "",
            "## Phạm vi và giới hạn",
            "",
            "Kiểm thử: 81 tests tracking pass, gồm class mismatch, giữ nguyên nhãn CSV, phân biệt sequence-mean/combined HOTA và tổng hợp lại metric internals. Log: `outputs/tracking/verification/singleclass_v2_tests_final.log`. Notebook được kiểm tra syntax và các cell môi trường local; chưa chạy trực tiếp trên Colab trong lượt này.",
            "",
            "Detector E10, fixed splits, calibration reviewed, timeline 25 FPS và thuật toán tracking giữ nguyên. Predictions cũ được tái sử dụng khi source/output hashes khớp; metric được tính lại. Runtime trong run manifest là thời gian xử lý từng sequence đã lưu, có thể gồm cache từ các lượt trước; không coi đó là phép benchmark tốc độ đồng nhất.",
            "",
            "Chỉ chấm frame XML khai báo; giữ ID qua khoảng thiếu annotation. Ignore áp dụng đối xứng GT/prediction với visible union overlap >= 0.5. Không lọc thêm GT theo size/occlusion/truncation. CLEAR/Identity IoU=0.7; HOTA=0.05–0.95. Không gọi kết quả là benchmark PR-MOTA nguyên bản UA-DETRAC.",
            "",
            "Đã thống nhất dữ liệu, partition, một class và tiêu chí chọn chính theo notebook của hai tracker còn lại. Evaluator DeepSORT/OC-SORT nằm ở code Drive bên ngoài repo, chưa truy cập được để xác minh toàn bộ implementation ignore/frame policy. Search space/ngân sách khác nhau; OC-SORT còn có BYTE preference riêng. Không tuyên bố cả ba quy trình hoàn toàn giống nhau.",
            "",
            "Holdout/test đã từng được xem trong lịch sử đồ án, không mô tả là dữ liệu hoàn toàn chưa từng sử dụng. Không sửa tham số sau khi xem test.",
            "",
            "Artifacts: `outputs/tracking/val_E10_singleclass_v2`, `val_selected`, `frozen_for_test`, `leaderboard.csv`; bundle tại `outputs/tracking/delivery_E10_singleclass_v2`.",
            "",
        ]
    )
    (ROOT / "docs/ucmc/TRACKING_E10_SINGLECLASS_REPORT.md").write_text(
        report, encoding="utf-8"
    )
    checksums = {
        p.name: sha256_file(p)
        for p in frozen.iterdir()
        if p.is_file() and p.name != "SHA256SUMS.txt"
    }
    (frozen / "SHA256SUMS.txt").write_text(
        "".join(f"{v}  {k}\n" for k, v in sorted(checksums.items()))
    )
    args.output.mkdir(parents=True, exist_ok=True)
    sources = [
        p
        for p in args.experiment.rglob("*")
        if p.is_file() and "cache" not in p.parts and p.suffix != ".tmp"
    ]
    # Keep every trial's CSV predictions; duplicate formats only for key runs.
    key_runs = {
        Path(r["run_dir"]).resolve()
        for r in [winner, *confirmation["results"], baseline]
    } | {merged.resolve()}
    sources = [
        p
        for p in sources
        if p.parent.name not in ("mot", "raw_tracks")
        or p.parent.parent.resolve() in key_runs
    ]
    # Whitelist project sources; never package environment files or credentials.
    for folder in ("src", "scripts/tracking", "configs/tracking", "tests/tracking"):
        sources += [
            p
            for p in (ROOT / folder).rglob("*")
            if p.is_file() and p.suffix in (".py", ".yaml", ".json")
        ]
    sources += list((ROOT / "docs/ucmc").glob("*.md"))
    sources += [
        ROOT / "notebooks/tracking/02_ucmc_validation_and_tuning.ipynb",
        ROOT / "requirements-tracking.txt",
    ]
    sources += list((ROOT / "UCMC/UCMCTrack/tracker").glob("*.py"))
    sources += list((ROOT / "UCMC/UCMCTrack/eval/TrackEval/trackeval").rglob("*.py"))
    sources += [ROOT / "patches/ucmc_compat.patch"]
    sources += list((ROOT / "UCMC/UCMCTrack").glob("LICENSE*"))
    sources += list((ROOT / "UCMC/UCMCTrack/eval/TrackEval").glob("LICENSE*"))
    sources += [ROOT / "docs/UCMC_LOCAL_PATCHES.md"]
    target = args.output / "ucmc_E10_validation_frozen.zip"
    record = archive(
        target,
        sources,
        {
            "test_executed": False,
            "selection_sha256": sha256_file(frozen / "selection.json"),
        },
    )
    record["md5"] = hashlib.md5(target.read_bytes()).hexdigest()
    record["archive_path"] = str(target.resolve())
    record["frozen_selection_sha256"] = sha256_file(frozen / "selection.json")
    write_json(args.output / "validation_bundle.json", record)
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
