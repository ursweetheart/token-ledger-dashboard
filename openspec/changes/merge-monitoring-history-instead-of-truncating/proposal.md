# Proposal

## Why

Google chỉ giữ số Monitoring trong một cửa sổ trượt, nên các ngày cũ chỉ còn trong `data/` và trong database. Loader hiện xoá trắng bảng rồi nạp lại từ file: nếu `data/` thiếu đợt kéo cũ, lịch sử mất mà không có cảnh báo. Ngoài ra `rebuild_db.py` từ chối mọi database đã nâng cấp, kể cả database trống.

```
database đang có   ████████████████████████████████
data/ thiếu đợt cũ                 ▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓
hôm nay: xoá + chép ░░░░░░░░░░░░░░░████████████████   mất ngày cũ
sau change này     ████████████████████████████████   giữ nguyên
```

## What Changes

- Monitoring (token, request, độ trễ): **gộp**, phép đo trùng giữ giá trị lớn hơn, không xoá thứ chỉ có trong database.
- Hoá đơn, TLA Contract, Ralli: **chỉ thay khối** mà file mới có; khối có dòng biến mất thì dừng, `--accept-removed` để xác nhận.
- Danh bạ (đơn vị, người dùng, tài khoản): thêm hoặc cập nhật, tài khoản giữ nguyên mã.
- `rebuild_db.py` không xoá trắng nữa; danh mục được upsert; sau mỗi lượt so khoảng ngày và số dòng từng nguồn.
- Bộ kiểm thử theo tình huống dữ liệu, và một lần kiểm trên bản sao dữ liệu thật.

## Capabilities

### New Capabilities
- `usage-history-preservation`: nạp dữ liệu không được làm mất lịch sử đã có.

### Modified Capabilities
<!-- Không: `postgres-rebuild-equivalence` vẫn đúng (dựng database rỗng phải đạt). -->

## Impact

`db/history.py` (mới), các loader, `db/load_org.py`, `db/build_performance.py`, `db/gen_catalog.py`, `db/02_catalog.sql`, `db/connect.py`, `scripts/rebuild_db.py`, migration `018`, `tests/`, `.github/workflows/ci.yml`, `docs/reference/`. Database trở thành một nơi giữ lịch sử, nên cần sao lưu định kỳ.
