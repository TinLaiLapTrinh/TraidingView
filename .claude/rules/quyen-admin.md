---
paths:
  - "app/templates/**/*.html"
  - "app/static/js/**/*.js"
  - "app/routes/**/*.py"
  - "app/services/permissions.py"
---

# Thêm chức năng thì khai vào trang Quản trị

Người dùng yêu cầu 01/01/2027: thêm một chức năng ở bất kỳ tab nào của thanh bên trái thì **cùng lượt đó** phải khai vào `CATALOG` (`app/services/permissions.py`), để admin thấy và bật, tắt được. Trang Quản trị tự vẽ từ `CATALOG`: khai xong là mục hiện ở cả ba tab (Tài khoản, Gói cho tài khoản mới, Đóng / mở toàn hệ thống), không sửa `admin.js`.

## Khai loại nào

| Thêm gì | Khai |
|---|---|
| Tab mới ở thanh bên trái | `page.<tên>` (`endpoints`: trang, `needs`: nhóm API tab cần) và nhóm `api.<tên>`; `nav_item` trong `base.html` |
| Khối, nút, chức năng có API riêng | mục `api.<tên>` riêng, `page`: tab chứa nó. Không nhét endpoint vào nhóm có sẵn chỉ để test qua: làm vậy admin không tắt riêng được |
| Endpoint mới của một chức năng đã có mục | thêm vào `endpoints` của mục đó, không tạo mục mới |
| Chỉ báo trên biểu đồ | `show.<id>` |
| Khối chỉ tính, vẽ ở trình duyệt, không có API riêng | `kind: "show"` kèm `page`. Chưa có mục nào loại này ngoài Biểu đồ: lần đầu làm thì sửa luôn tên nhóm trong `GROUPS`, `showNote` của `admin.js` (đang nói về biểu đồ) và `test_every_chart_indicator_can_be_switched_off` (đang coi mọi `show.*` là chỉ báo) |
| Chức năng sửa dữ liệu dùng chung của mọi người | `grantable: False` kèm `note` nêu lý do |

Không cần mục riêng: đổi bố cục, màu, chữ, sửa lỗi, thêm cột hay bộ lọc nhỏ trong khối đã có mục. Không chắc thì hỏi người dùng.

- `label` viết bằng chữ người dùng thấy trên trang, để admin nhận ra; đừng trùng nhãn của mục khác trong cùng tab.
- Một mục khớp endpoint đầu tiên theo thứ tự `CATALOG`: mục riêng cho `api.home_abc` phải đứng trước mục có mẫu `api.home_*`.

## Ẩn ở giao diện khi chưa được cấp

Máy chủ tự chặn API (403), nhưng trang cũng phải ẩn khối đó, không để khung trống hay báo lỗi:

- Template: `{% if nav_allowed('api.<tên endpoint>') %}` (nhận mọi endpoint, không riêng trang).
- JS: `window.STOCKBOARD_USER` (`role`, `perms`). Không có biến này (tắt đăng nhập) hoặc `role` là `admin` thì cho dùng hết.

## Tài khoản đang có

- Mục `page.*`, `api.*`, `ind.*` mới: **không ai đang có tự được cấp**, admin phải cấp, hoặc thêm vào gói rồi bấm "Áp dụng cho người dùng đang có". Mục `show.*` thì ngược lại: ai cũng có sẵn.
- Vì vậy **tách một chức năng đang chạy** thành mục `api.*` riêng sẽ làm người đang dùng mất nó. Phải hỏi người dùng trước và chép quyền từ mục cũ sang (migration).
- `default: True` (có trong gói cho tài khoản mới) là quyết định của người dùng: chưa nói thì để tắt và hỏi trong câu trả lời.

## Trước khi báo xong

1. Chạy `tests/test_auth.py`: nhắc endpoint chưa xếp mục, mục không thuộc tab nào, tab ở thanh bên trái chưa có `page.*`. Test **không** phát hiện được khối mới dùng chung endpoint cũ: chỗ đó phải tự nhớ.
2. Thử bằng tài khoản client, không thử bằng admin: admin dùng được mọi thứ nên không thấy lỗi.
3. Câu trả lời ghi rõ: đã thêm mục nào, nằm ở tab nào, có trong gói cho tài khoản mới không, tài khoản đang có cần làm gì để dùng.
