# Sơ đồ chi tiết Data Pipeline

Đối chiếu code ngày **29/11/2026**, sau khi tách `scripts/data/` và
`scripts/tracking/`. Các sơ đồ mô tả code hiện tại, không phải mọi bước đều bắt
buộc chạy nối tiếp. [Sơ đồ tracking riêng](ucmc/TRACKING_PIPELINE_DIAGRAM.md).

- [Bản đồ file tương tác, mở bằng trình duyệt](diagrams/pipeline_explorer.html).
- [SVG đầy đủ các file data](diagrams/data_file_map.svg).
- [Danh sách file và import trích xuất bằng AST](diagrams/pipeline_file_inventory.json).
- [Cách mở HTML, thao tác và xử lý khi JavaScript không chạy](diagrams/README.md).

Trong Mermaid, mũi tên liền biểu diễn luồng xử lý hoặc dữ liệu có nhãn; nét đứt
biểu diễn nhánh tùy chọn hoặc phần hỗ trợ. Trong bản đồ SVG, mũi tên có nghĩa
**file gọi → module được import**, không có nghĩa thứ tự chạy. Hai loại sơ đồ
được tách ra để tránh nhầm import với data flow.

## 1. Luồng chính: raw → canonical → Detection / Tracking GT

```mermaid
flowchart TD
    raw["RAW bất biến<br/>XML + DETRAC-Images"]
    cfg["configs/data/*.yaml<br/>classes / preprocessing / official_sequences"]
    fixed["splits/*_sequences.txt<br/>48 train / 12 val / 40 test"]
    cli["scripts/data/data_pipeline.py<br/>inspect hoặc prepare"]
    inv["src/data/parse_detrac.py<br/>inspect_raw"]
    inventory["raw_inventory.json<br/>cấu trúc, ảnh/XML, frame thiếu, partial annotation"]
    prep["scripts/data/prepare_dataset.py<br/>prepare / exported_sources"]
    split["src/data/split.py<br/>load_splits + validate_splits"]
    parse["src/data/parse_detrac.py<br/>parse_detrac từng sequence"]
    canonical["src/data/canonical.py<br/>build_canonical: class ID + sắp xếp"]
    canonout["canonical/<br/>annotations.csv<br/>ignored_regions.csv<br/>occlusion_regions.csv"]
    valid["src/data/validate.py<br/>validate_canonical"]
    meta["metadata/<br/>sequences.csv / annotated_frames.csv<br/>unannotated_frames.csv / fixed split lists"]
    yolo["src/data/export_yolo.py<br/>XML-declared frames + stride + clip bbox"]
    mot["src/data/export_mot.py<br/>full timeline + bbox nguồn"]
    detout["detection/<br/>images / labels / data.yaml<br/>train.txt / val.txt / test.txt"]
    motout["tracking/SEQUENCE/<br/>img1 / gt/gt.txt / seqinfo.ini"]
    stats["src/data/statistics.py<br/>generate_statistics"]
    final["src/data/validate.py<br/>validate_exports"]
    release["metadata/validation_report.json<br/>manifest.json + config/XML/split checksums"]
    utils["src/data/utils.py<br/>YAML/JSON/CSV, SHA256, copy_image, bbox conversion"]
    raw --> inv
    cfg --> cli
    cli -->|inspect| inv
    inv --> inventory
    cli -->|prepare| prep
    prep -->|full export: inspect trước| inv
    fixed --> split
    split --> prep
    cfg --> prep
    prep --> parse
    raw --> parse
    parse -->|object tables| canonical
    canonical --> canonout
    parse -->|ignore + overlap regions| canonout
    canonical --> valid
    valid --> meta
    valid --> yolo
    valid --> mot
    yolo --> detout
    mot --> motout
    canonical --> stats
    stats --> meta
    detout --> final
    motout --> final
    final --> release
    prep -.->|I/O + checksums| utils
    yolo -.->|copy + clip + normalize| utils
    mot -.->|copy images| utils
```

`data_pipeline.py` chỉ có hai command `inspect`, `prepare`. Subset, archive,
package và rebase vẫn có CLI riêng. Gọi trực tiếp `prepare_dataset.py` cũng chạy
cùng hàm `prepare`.

`inspect_raw` phân biệt ảnh bị thiếu so với XML và ảnh không được XML khai báo.
Sequence có partial annotation vẫn có thể hợp lệ về cấu trúc. Pipeline không
tự biến frame vắng trong XML thành nhãn âm.

## 2. Quy tắc frame và annotation

```mermaid
flowchart LR
    img["Ảnh raw + XML"] --> inspect["inspect_raw / parse_detrac"]
    inspect --> full["Timeline ảnh đầy đủ<br/>1..num_frames"]
    inspect --> declared["Frame có entry XML<br/>metadata/annotated_frames.csv"]
    inspect --> absent["Frame không có entry XML<br/>metadata/unannotated_frames.csv"]
    declared --> sample["export_yolo<br/>chọn theo stride từng split"]
    sample --> knownempty["Có object: nhãn YOLO<br/>Entry XML rỗng: file nhãn rỗng"]
    full --> mot["export_mot: giữ toàn bộ ảnh<br/>Tracking chạy cả frame không detection"]
    absent -->|không xuất vào Detection| skip["Giữ trạng thái chưa gán nhãn"]
    declared --> eval["Tracking evaluator<br/>chỉ chấm các frame XML-declared"]
    absent -->|không chấm GT| evalskip["Bỏ khi evaluation<br/>không cắt timeline chạy tracker"]
```

Canonical giữ bbox gốc và annotation bổ sung: `speed`, `trajectory_length`,
`truncation`, orientation, XML/JSON occlusion và từng `region_overlap`.
Metadata giữ đúng tên XML `sence_weather`, `camera_state`, density từng frame
và các thuộc tính nguồn dưới dạng JSON. `occlusion_ratio` chỉ có khi XML cung
cấp; không suy tỷ lệ từ vùng overlap.

`track_lengths.csv` tính số frame đã gán nhãn và frame span từ canonical, đồng
thời giữ thống kê `trajectory_length` và `speed` từ XML. Chúng là các khái niệm
khác nhau, không dùng thay thế cho nhau.

## 3. Smoke, subset, labels-only và đóng gói

```mermaid
flowchart TD
    fixed["Fixed splits"] --> smoke["prepare_dataset.py --smoke<br/>một sequence đầy đủ mỗi split"]
    smoke --> smokeds["Dataset smoke riêng<br/>giữ trọn sequence"]
    rawxml["Raw XML"] --> labels["prepare_dataset.py --labels-only"]
    old["Dataset đã export<br/>tracking/*/img1 + manifest/splits"] --> labels
    labels --> rebuild["Dựng lại canonical / metadata<br/>YOLO labels + MOT GT; giữ ảnh đã export"]
    det["detection/train.txt + data.yaml"] --> subset["scripts/data/create_subset.py<br/>count + seed; hash order / sequence round-robin"]
    subset --> lists["train_nN_seedS.txt / .yaml / .json<br/>val/test giữ nguyên"]
    ds["Dataset đã validate"] --> visual["Review trực quan qua notebook<br/>manifest.visual_inspection = PASSED"]
    visual --> package["scripts/data/package_dataset.py<br/>optional --revalidate; SHA256; .partial"]
    package --> tar["ua_detrac_detection_v*.tar<br/>ua_detrac_tracking_gt_v*.tar<br/>ua_detrac_metadata_v*.tar + manifest"]
    tar --> extract["Giải nén ở local / Colab"]
    extract --> rebase["scripts/data/rebase_dataset.py<br/>cập nhật detection/data.yaml path"]
    raw["Raw đầy đủ"] --> archive["scripts/data/archive_raw.py<br/>inspect → TAR → copy → hash lại"]
    archive --> backup["Backup đã VERIFIED<br/>không xóa raw"]
```

Smoke tracking trong `src/tracking/tuning.py` là bước khác: dùng ba sequence val
đã cố định để so hai phương pháp camera. Nó không dùng bộ ba train/val/test của
data smoke.

## 4. Liên kết với Tracking và Detection

```mermaid
flowchart LR
    yolo["Detection export"] --> train["YOLO training / inference<br/>nằm ngoài scripts/data và scripts/tracking"]
    train --> csv["outputs/detections_full_yolo26l_E17 hoặc E18<br/>CSV + detection_handoff_config.json"]
    csv --> adapter["src/tracking/detections.py"]
    timeline["metadata/sequences.csv"] --> runner["src/tracking/runner.py"]
    frames["tracking/*/img1"] --> cameras["Calibration / physical preview"]
    frames --> cmc["src/tracking/gmc.py<br/>nếu bật CMC"]
    anno["canonical/annotations.csv<br/>metadata/annotated_frames.csv"] --> eval["src/tracking/evaluation.py"]
    ignored["canonical/ignored_regions.csv"] --> policy["src/data/ignore_regions.py<br/>union mask / visible overlap"]
    policy --> eval
    policy --> cases["src/analysis/tracking_cases.py"]
```

`src/data/ignore_regions.py` thuộc thư mục data nhưng thực tế được dùng khi
evaluation/analysis; không tự xóa bbox trong canonical hoặc YOLO export.
Protocol hiện tại lọc **cả GT và prediction** theo ignore policy; xem sơ đồ
tracking để biết threshold và thứ tự xử lý.

## 5. Bảng tra cứu đủ các file

### `scripts/data/`

| File | Hàm / vai trò chính | Đầu vào → đầu ra |
| --- | --- | --- |
| [`data_pipeline.py`](../scripts/data/data_pipeline.py) | `main`, `build_parser`; dispatcher inspect/prepare | CLI → inventory hoặc dataset |
| [`prepare_dataset.py`](../scripts/data/prepare_dataset.py) | `prepare`, `exported_sources`; điều phối parser, export và validation | raw/XML + config/split → dataset |
| [`create_subset.py`](../scripts/data/create_subset.py) | `create_subset` | train list → train list/YAML/manifest nhỏ có seed |
| [`archive_raw.py`](../scripts/data/archive_raw.py) | `archive_raw`; backup và đọc lại để verify | raw → TAR + verified copy/manifest |
| [`package_dataset.py`](../scripts/data/package_dataset.py) | `package`, `_full_revalidation`, `HashingWriter` | dataset đã duyệt → ba TAR + checksums |
| [`rebase_dataset.py`](../scripts/data/rebase_dataset.py) | `rebase` | thư mục detection mới → cập nhật path trong YAML |

### `src/data/`

| File | Vai trò |
| --- | --- |
| [`parse_detrac.py`](../src/data/parse_detrac.py) | `inspect_raw`; `parse_detrac` → object tables, regions, sequence/frame metadata |
| [`canonical.py`](../src/data/canonical.py) | Gộp annotation, map class 0–3, sort và ghi canonical CSV |
| [`split.py`](../src/data/split.py) | Đọc/kiểm tra fixed splits; còn có helper `create_splits` nhưng prepare hiện tại không tự chia lại |
| [`validate.py`](../src/data/validate.py) | Kiểm tra canonical, ảnh và các export; xuất validation report |
| [`export_yolo.py`](../src/data/export_yolo.py) | Sampling frame đã annotation; clip bbox khi export; chuẩn hóa YOLO |
| [`export_mot.py`](../src/data/export_mot.py) | Full timeline, GT giữ bbox nguồn, ảnh đánh số 6 chữ số |
| [`statistics.py`](../src/data/statistics.py) | Dataset/class/frame/track statistics, phân biệt XML trajectory length và observed count |
| [`utils.py`](../src/data/utils.py) | I/O, SHA256, copy ảnh và chuyển tọa độ bbox |
| [`ignore_regions.py`](../src/data/ignore_regions.py) | Union mask bằng integral image, lọc visible overlap cho evaluation/analysis |
| [`__init__.py`](../src/data/__init__.py) | Package initializer; không có bước xử lý riêng |

[`src/README.md`](../src/README.md) hiện rỗng; là file tài liệu, không có logic
pipeline. Tất cả file Python trong `src/tracking`, `src/analysis` và
`scripts/tracking` được liệt kê ở tài liệu tracking riêng.

## 6. Cập nhật bản đồ khi đổi cấu trúc code

```powershell
.\.venv-tracking\Scripts\python.exe -X utf8 docs/diagrams/build_file_maps.py
```

Lệnh chỉ parse AST, tạo SVG/HTML/JSON cạnh tài liệu; không import module nghiệp
vụ hoặc chạy dữ liệu. Mermaid mô tả workflow đã đối chiếu thủ công, nên cần sửa
theo code nếu thay logic. SVG/JSON chỉ bao phủ import tĩnh; upstream tracker và
TrackEval được import động và được ghi rõ trong sơ đồ tracking.
