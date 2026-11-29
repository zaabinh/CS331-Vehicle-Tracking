# Mở bản đồ tương tác offline

Mở **[`pipeline_explorer.html`](pipeline_explorer.html)** trực tiếp bằng
Chrome hoặc Edge. Đây là file hoàn chỉnh, có sẵn toàn bộ SVG và JavaScript,
không cần Internet hoặc HTTP server.

Không dùng `pipeline_explorer.template.html` để xem bản đồ: đây là template
để generator tạo file HTML hoàn chỉnh. Hai file `*_file_map.svg` là bản vẽ
tĩnh để xuất/in, không có các điều khiển của explorer.

Sau khi mở, trang phải hiện **“Tương tác đã sẵn sàng”** màu xanh.

- Bấm **Data / Tracking** để đổi bản đồ.
- Mỗi ô hiển thị tóm tắt chức năng; rê chuột để xem mô tả đầy đủ.
- Bấm một file để xem vai trò, danh sách hàm/lớp và số dòng trong source,
  đồng thời tô sáng quan hệ và xem danh sách import/caller bên phải.
  Bấm file trong danh sách đó để đi tiếp tới file liên quan.
- Tìm theo tên file, chức năng hoặc tên hàm/lớp để tô sáng file khớp và các
  file liên quan. Truy vấn kết thúc bằng `.py` chỉ tìm theo đường dẫn file.
- Kéo chuột trái để di chuyển; lăn chuột để zoom tại vị trí con trỏ.
  Hai nút **+/−** zoom quanh tâm vùng xem.
- **Vừa màn hình** chỉnh tỷ lệ; **Đặt lại** xóa lựa chọn/tìm kiếm và chỉnh
  bản đồ vừa màn hình. Có thể focus một file rồi nhấn Enter hoặc Space để chọn.

Nếu trang vẫn báo **“Tương tác chưa khởi tạo”**, JavaScript chưa được chạy.
Hãy đóng tab cũ và mở lại đúng file HTML đã tạo. Nếu đang dùng preview,
hãy tải file về và mở trực tiếp bằng trình duyệt; kiểm tra JavaScript được
cho phép trong cài đặt trình duyệt. Khi có lỗi JavaScript trong lúc chạy,
thông báo **“Lỗi tương tác”** sẽ hiển thị ngay trên trang. Nếu JavaScript bị
tắt/chặn, hai tab vẫn hoạt động bằng HTML/CSS; chọn file và zoom cần JavaScript.

## Tạo lại và kiểm tra

```powershell
.\.venv-tracking\Scripts\python.exe -X utf8 docs/diagrams/build_file_maps.py
```

Generator đọc template, `file_roles.json` và Python AST, ghi HTML/SVG/inventory
cạnh tài liệu. Vai trò từng file được biên tập trong `file_roles.json`; danh
sách hàm/lớp và số dòng được lấy tự động từ AST. Thêm file nghiệp vụ mới thì
cần bổ sung mô tả vào JSON; generator báo lỗi nếu thiếu mô tả.
Không sửa trực tiếp HTML được sinh vì lần build sau sẽ ghi đè thay đổi đó.

Browser regression ở [`tests/diagrams/pipeline_explorer.cjs`](../../tests/diagrams/pipeline_explorer.cjs)
kiểm tra ready status, tabs, search, selection, dependency navigation, keyboard,
button/wheel zoom, drag pan, fit và fallback khi JavaScript bị tắt. Test chỉ
mở `file://`, đồng thời kiểm tra không có HTTP request ra ngoài.

Dùng Playwright đã cài sẵn; `PLAYWRIGHT_MODULE` là đường dẫn module hoặc tên
package resolve được bởi Node. `PIPELINE_BROWSER` có thể trỏ tới Chrome/Edge
để kiểm tra đúng browser mong muốn. Script không tự tải package/browser.

```powershell
$env:PLAYWRIGHT_MODULE = '<path-to-installed-playwright-or-playwright-core>'
$env:PIPELINE_BROWSER = 'C:\Program Files\Google\Chrome\Application\chrome.exe'
node tests/diagrams/pipeline_explorer.cjs
```
