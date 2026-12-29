# Design

## Context

- `merge_monitoring.py` đã gộp mọi đợt kéo theo khoá "mọi cột trừ `value`", trùng thì giữ số lớn hơn. `load_monitoring.py` lại `DELETE` rồi chèn bản gộp.
- Đo ngày 29/12/2026: bảng có 954.517 dòng, 22/01–04/11. Đợt kéo 04/11 chỉ bắt đầu từ 10/07.
- Theo các cột bảng lưu có 47.431 khoá trùng (99.387 dòng), 29.184 khoá có giá trị khác nhau: **không thể dùng các cột này làm khoá**.
- `connect.rebuild` từ chối khi có bảng `ref_model_catalog`, vì `TRUNCATE dim_model CASCADE` lan sang bảng giá.

## Goals / Non-Goals

**Goals:** nạp nhiều lần không mất lịch sử; một máy chỉ có đợt kéo mới vẫn nối tiếp được database.

**Non-Goals:** làm `rebuild` thành một giao dịch duy nhất; tự động sao lưu; xoá phép đo sai (làm tay); số nhà cung cấp (loader đã upsert).

## Decisions

1. **Cột `series_key`**: hash của các cột định danh trong dòng thô, gồm cả `metric_labels_json`, `resource_labels_json`, `res_location`, `model`, `aligner`; bỏ `value` và cột suy ra (`metric_alias`, `ts_ict`, `unit`). Danh sách cột ghi cố định để đợt kéo thêm cột mới không làm đổi khoá. Chỉ mục duy nhất trên `series_key`.
2. **Upsert `value = GREATEST`**: cùng luật với bản gộp, nên mọi tình huống trong spec đều đúng mà không cần phán đoán "bản nào đủ hơn". Phương án thay theo từng (project, ngày) phức tạp hơn và vẫn mất dòng khi hai bản thiếu lẫn nhau.

```
phép đo chỉ có trong DB    → giữ
phép đo chỉ có trong file  → thêm
có ở cả hai                → giá trị lớn hơn
(project, ngày) file ít dòng hơn DB → vẫn như trên, kèm cảnh báo
```

3. **Dòng cũ không có `series_key`**: lần nạp đầu kiểm file phủ đủ rồi mới thay, trong một giao dịch. Không backfill được vì bảng đã bỏ nhãn.
4. **Danh mục**: `gen_catalog.py` sinh `INSERT … ON CONFLICT DO UPDATE`; trước đó kiểm không `agent_id`/`model_id` nào đổi nghĩa, vì lịch sử giữ lại đang trỏ vào các mã đó.
5. **`rebuild_db.py` mặc định không `TRUNCATE`**: áp migration, upsert danh mục, chạy các loader.
6. **Nguồn có file đầy đủ thay theo khối** (`db/history.py`): không dùng "giữ số lớn hơn", vì hoá đơn có thể chỉnh giảm. Khối thiếu dòng thì dừng, vì máy không phân biệt được "nguồn đã bỏ" với "file thiếu".
7. **`load_org` không xoá gì**: `fact_call` và `fact_app_daily` cũ trỏ vào `account_id`, mà cách cũ đánh số lại theo chữ cái.
8. **Độ trễ**: upsert theo (ngày, agent, nguồn), chỉ khi số mẫu không nhỏ hơn. Phần gateway suy ra từ `fact_call` nên vẫn dựng lại.

## Risks / Trade-offs

- [`series_key` đụng nhau trên dữ liệu thật] → việc 1.1 đếm khoá riêng biệt trước khi code tiếp.
- [Google đổi nhãn làm cùng phép đo ra khoá khác, đếm đôi] → cảnh báo khi một (project, ngày) đã có mà số dòng tăng hơn 20%.
- [Google sửa số xuống, database giữ số cũ] → chấp nhận, giống `merge_monitoring.py`.
- [Database giữ thứ không còn trong `data/`] → nghiệm thu đổi từ "bằng file" thành "không ít hơn file"; phải sao lưu.
- [Chỉ mục làm nạp chậm] → nạp qua bảng tạm, đo thời gian ở việc 2.4.

## Migration Plan

Sao lưu → chạy migration → nạp lần đầu bằng bản gộp đầy đủ. Lỗi thì khôi phục bản sao lưu và dùng lại code cũ (cột mới cho phép NULL).
