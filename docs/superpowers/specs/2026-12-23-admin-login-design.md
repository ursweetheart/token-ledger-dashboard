# Đăng nhập admin cho dashboard

**Mục đích:** một người quản trị đăng nhập bằng tên và mật khẩu, không phải tìm và dán hai khoá.

**Đã chốt:** đúng một tài khoản admin (đã cân nhắc 3 tài khoản và bỏ).

**Hành vi**
- Đăng nhập một lần dùng được mọi tab, gồm Kết nối agent và Sức khỏe agent.
- Phiên 8 giờ, còn sau khi tải lại trang, có nút Đăng xuất. Đóng tab trình duyệt là hết phiên
  (token nằm trong `sessionStorage`, không nằm trong `localStorage`).
- Sai 5 lần liên tiếp thì khoá đăng nhập 15 phút. Phiên đang mở không bị ảnh hưởng.
- Trình duyệt chỉ còn đăng nhập admin, không còn ô nhập khoá; khoá đã lưu từ bản cũ bị xoá.
- API vẫn nhận `DASHBOARD_KEY` và `CONNECTION_ADMIN_KEY` cho script, quyền không đổi.
- Lịch sử thay đổi ghi tên admin thay cho `dashboard` / `connection-admin`.

**Lưu trữ:** `.local/admin/account.json` chỉ chứa tên và băm scrypt, mount chỉ đọc vào container `api`.
Đổi mật khẩu có hiệu lực ngay và huỷ mọi phiên cũ; xoá file là tắt đăng nhập admin.
Phiên nằm trong bộ nhớ tiến trình API, nên khởi động lại API là phải đăng nhập lại.

**Các cách đã cân nhắc**
- File riêng + lệnh đặt mật khẩu: **đã chọn**, ít thứ để hỏng.
- `.env`: bị loại, connection worker theo dõi file này và sẽ báo drift.
- Bảng trong database + màn hình quản lý: thừa cho một tài khoản, và API đang dùng role chỉ đọc.

**Không làm:** nhiều người dùng, phân quyền, đổi mật khẩu trên web, khôi phục mật khẩu qua email.
