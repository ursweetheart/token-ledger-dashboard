# Tasks

## 1. Khoá phép đo

- [x] 1.1 `series_key`: bản gộp thật cho 954.517 khoá trên 954.517 dòng; 470.058 dòng đợt kéo thô 04/11 đều trùng khoá trong bản gộp
- [x] 1.2 Migration 018 (cột cho phép NULL, chỉ mục duy nhất); nâng cấp từ 017 trên bản sao

## 2. Gộp Monitoring

- [x] 2.1 `tests/history_preservation_cases.py`; loader cũ đỏ 6/7 case (case "khác nhãn" vốn đạt)
- [x] 2.2 `load_monitoring.py` upsert và cảnh báo
- [x] 2.3 Dòng cũ không có khoá: file đủ thì thay, file thiếu thì dừng
- [x] 2.4 Nghiệm thu "không ít hơn file"; thời gian nạp: cũ 21 s, lần đầu 43 s, nạp đợt 470.058 dòng 22 s

## 3. Khối, danh bạ, độ trễ, dựng lại

- [x] 3.1 Thay theo khối cho hoá đơn, TLA, Ralli; `--accept-removed`
- [x] 3.2 `load_org` chỉ thêm hoặc cập nhật, giữ mã tài khoản
- [x] 3.3 Độ trễ upsert theo số mẫu
- [x] 3.4 Danh mục upsert và chốt mã đổi nghĩa; `rebuild` không xoá
- [x] 3.5 So trước và sau trong `rebuild_db.py`
- [x] 3.6 Job CI và `docs/reference/data-loading-and-backup.md`

## 4. Kiểm trên bản sao dữ liệu thật

- [x] 4.1 Sao lưu `var/backups/token_ledger_v2-truoc-018-20261229.dump`; ghi mốc theo (project, ngày)
- [x] 4.2 Nạp bản gộp đầy đủ rồi chỉ đợt kéo 04/11: cả 755 cặp giống hệt từng giá trị
- [x] 4.3 `rebuild_db.py` đạt 11 bước, chạy lại được; tổng tiền, token, số dòng, mã tài khoản không đổi; `audit_db.py` 0 lỗi
- [ ] 4.4 Job CI `history-preservation` chạy xanh trên GitHub (chưa push)
