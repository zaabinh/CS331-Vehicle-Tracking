# Data pipeline

```mermaid
flowchart TD
    raw[data/raw: immutable images + XML]
    inspect[scripts/data/data_pipeline.py inspect]
    inventory[src/data/inventory.py]
    prepare[scripts/data/prepare_dataset.py]
    parse[src/data/parse_detrac.py]
    canonical[src/data/canonical.py]
    validate[src/data/validate.py]
    split[splits/*.txt + configs/data]
    export[export_yolo.py + export_mot.py]
    stats[statistics.py]
    detection[detection: images / labels / split lists]
    tracking[tracking: seqinfo.ini / img1 / gt.txt]
    metadata[canonical + metadata: explicit annotation coverage]
    raw --> inspect --> inventory
    raw --> prepare --> parse --> canonical --> validate
    split --> prepare
    validate --> export
    validate --> stats
    export --> detection
    export --> tracking
    stats --> metadata
    canonical --> metadata
    detection --> yolo[YOLO26 E10 notebook]
    yolo --> csv[detection CSV + handoff JSON]
    tracking --> trackers[DeepSORT / OC-SORT / UCMCTrack]
    csv --> trackers
    metadata --> eval[shared evaluation protocol]
    trackers --> eval
```

| File/nhóm | Vai trò |
| --- | --- |
| `scripts/data/data_pipeline.py` | Inspect, statistics và những thao tác data có kiểm soát |
| `scripts/data/prepare_dataset.py` | Điều phối parse/validate/export và manifest |
| `parse_detrac.py`, `canonical.py` | Đọc XML, giữ annotation gốc và region_overlap, chuẩn hóa schema |
| `inventory.py`, `validate.py` | Kiểm tra file/timeline/schema; phân biệt lỗi cấu trúc và annotation một phần |
| `split.py` + `splits/*.txt` | Fixed split theo sequence, không chia ngẫu nhiên frame giữa train/val/test |
| `export_yolo.py`, `export_mot.py` | Detection và MOT views của cùng canonical |
| `statistics.py`, `utils.py` | Metadata, CSV/YAML/JSON và checksum |
| `ignore_regions.py` | Union vùng ignore, không đếm chồng hai lần |
| `scripts/data/create_subset.py` | Detection subset theo số ảnh; tracking subset giữ timeline liên tục |
| `scripts/data/package_dataset.py`, `archive_raw.py` | Đóng gói với manifest, không sửa raw |
| `scripts/data/rebase_dataset.py` | Cập nhật dataset paths sau khi giải nén trên máy khác |
| `notebooks/data/00..04` | Setup → prepare smoke/full → analysis → split review → visual validation → charts |

Frame ảnh không có entry XML không được tự xem là negative/empty GT.
Detection training chỉ dùng policy có bằng chứng từ annotation;
tracking vẫn chạy đầy đủ timeline và evaluator chỉ chấm frame khai báo trong XML.

Dùng [TEAM_USAGE_GUIDE](TEAM_USAGE_GUIDE.md), [CSV contract](DETECTION_TRACKING_CONTRACT_VI.md)
và [tracking guide](tracking/USAGE.md) để chạy.
[Bản đồ file tương tác offline](diagrams/pipeline_explorer.html) được tạo lại từ AST hiện tại.
