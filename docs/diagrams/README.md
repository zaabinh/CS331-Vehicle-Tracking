# Bản đồ code offline

- `pipeline_explorer.html`: mở trực tiếp trong Chrome/Edge; click file để xem chức năng/imports.
- `data_file_map.svg` / `tracking_file_map.svg`: sơ đồ tĩnh.
- `pipeline_file_inventory.json`: file roles, symbols và imports đọc từ AST.
- `build_file_maps.py`: công cụ tài liệu, không chạy dataset/tracking.

Tạo lại sau khi thêm/xóa module:

```bash
python docs/diagrams/build_file_maps.py
```

Các flow chính được mô tả bằng Mermaid trong [data pipeline](../DATA_PIPELINE_DIAGRAM.md)
và [tracking pipeline](../ucmc/TRACKING_PIPELINE_DIAGRAM.md).
