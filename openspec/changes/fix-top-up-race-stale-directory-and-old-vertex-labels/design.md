# Design

## Context

- `/key/update` của LiteLLM thay cả cục `metadata`, nên worker phải đọc, gộp rồi ghi lại. Hai yêu cầu chạy trên hai luồng của cùng tiến trình worker có thể cùng đọc số cũ.
- `adoption()` lấy mẫu số từ các dòng `dim_user` có `found_in = 'directory'`. Trước đây `load_org` xoá bảng nên người đã nghỉ tự biến mất; nay nó chỉ thêm và cập nhật.
- `fact_call` không lưu `api_base`. Từ database báo cáo không phân biệt được Vertex express với AI Studio: cả hai đều mang tiền tố `gemini/`.

## Goals / Non-Goals

**Goals:** ba con số trên đúng, với ít code nhất.

**Non-Goals:** xem mục Impact của proposal.md.

## Decisions

1. **Khoá riêng trong tiến trình (`threading.Lock`), không dùng `Worker.lock()`.** `Worker.lock()` từ chối ngay khi đang có lần triển khai, mà nút "Chặn" ở tab Setting phải dùng được cả lúc đó. Worker chỉ chạy một tiến trình nên khoá trong tiến trình là đủ.
2. **`quota_top_up` dùng chung đường ghi với `quota_set`.** Chỉ còn một chỗ đọc và một chỗ ghi, nên không thể quên khoá ở một trong hai.
3. **Hạ cờ rồi để câu upsert dựng lại.** Trước khi chèn, mọi dòng `directory` của Ralli và TLA Contract thành `log`; người còn trong file được upsert đặt lại `directory`. Tất cả nằm trong một giao dịch nên dashboard không thấy trạng thái dở dang. Không xoá dòng nào, vì số liệu cũ đang trỏ vào tài khoản.
4. **Lọc danh sách người dùng ở `store.accounts()`, không xoá tài khoản.** Tab người dùng đếm mọi dòng `/api/accounts` trả về, nên chỉ đổi `found_in` thì người đã nghỉ vẫn nằm trong "Tổng" và "chưa từng dùng". Đo trên database thật ngày 30/12: bộ lọc bớt đúng một dòng, `nghiệp vụ bh1`, tài khoản đã bị xoá khỏi danh bạ và không có số liệu.
5. **Không để migration tự sửa nhãn.** Thông tin nằm ở database khác (sổ Gateway). `load_gateway.py --routes-only` đã làm đúng việc này, chỉ cần chạy một lần. Bản sửa sau review dùng `--routes-only` thay cho `--full`, vì `--full` còn ghi lại `unit_id` của lượt cũ.

## Risks / Trade-offs

- [File danh bạ thiếu người thì họ tạm rời mẫu số] → giống cách làm trước khi thôi xoá bảng; nạp lại file đủ là trở lại như cũ.
- [Quên chạy `--routes-only`] → 11 lượt cũ của CRM nằm sai dòng ở bảng "Theo đường provider". Tổng lượt, token và tiền không đổi.
- [Sau này chạy nhiều tiến trình worker] → khoá trong tiến trình không còn đủ; khi đó chuyển sang advisory lock của PostgreSQL.

## Migration Plan

Sao lưu → migration `019` → `db/load_gateway.py --routes-only` một lần → khởi động lại worker cùng `api`. Không có bước lùi riêng: quay lại code cũ là đủ.
