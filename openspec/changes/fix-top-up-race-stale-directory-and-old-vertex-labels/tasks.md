# Tasks

## 1. Hạn mức

- [x] 1.1 Viết ca hai lần cộng cùng lúc trong `tests/connection_quota_cases.py` và thấy nó hỏng (50 thay vì 60)
- [x] 1.2 Đọc, cộng, ghi trong một khoá; kiểm bằng ca 1.1 và các ca hạn mức có sẵn

## 2. Danh bạ

- [x] 2.1 Viết ca người đã nghỉ rồi quay lại trong `tests/history_preservation_cases.py`, chạy `load_org` thật, và thấy nó hỏng
- [x] 2.2 Chuyển người không còn trong file sang `log`; kiểm bằng ca 2.1: mã tài khoản không đổi, nạp lại file đủ thì trở lại danh bạ
- [x] 2.3 Bỏ người đã rời danh bạ mà không có số liệu khỏi `/api/accounts`; kiểm bằng ca người đó hiện lại khi có số liệu

## 3. Đường đi của lượt gọi cũ

- [x] 3.1 Sửa ghi chú sai trong migration `019` và thêm bước `--full` vào phần triển khai
- [x] 3.2 Chạy migration rồi `--full` trên bản sao hai database thật: 11 lượt thành công của CRM chuyển sang `vertex`; 9.350 dòng, tổng token và tổng tiền không đổi

## 4. Nghiệm thu

- [ ] 4.1 CI xanh, gồm `tests/connection_admin_cases.py` (cần hai Gateway thử, chưa chạy được ở máy cục bộ)
- [ ] 4.2 Khi triển khai: chạy `--routes-only` một lần, rồi xem dòng CRM – Vertex trên bảng "Theo đường provider"
