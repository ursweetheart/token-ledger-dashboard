# Proposal

## Why

Review nhánh `Tuan-develop` ngày 30/12/2026, thử trên bản sao database thật, thấy ba chỗ cho ra số sai mà không báo lỗi:

- Hai người cộng thêm hạn mức cùng lúc thì mất một lần cộng. Đo được: 50 + 10 + 10 = 60, nhật ký cũng thiếu một dòng.
- Người đã nghỉ vẫn được tính là "được cấp tài khoản", nên tỷ lệ áp dụng thấp dần. Lỗi này mới có từ khi `load_org` thôi xoá trắng danh bạ.
- Migration `019` ghi 11 lượt Vertex express cũ của CRM thành AI Studio, vì nó giả định trước đó chưa có lượt nào như vậy.

## What Changes

- Worker đọc, cộng và ghi hạn mức của khoá theo từng người một.
- Nạp danh bạ chuyển người không còn trong file sang `found_in = 'log'`. Tài khoản, mã tài khoản và số liệu cũ giữ nguyên.
- `/api/accounts` chỉ trả người còn trong danh bạ hoặc có số liệu sử dụng, như trước khi `load_org` thôi xoá bảng.
- Các bước triển khai có thêm một lần `db/load_gateway.py --routes-only` sau migration `019`, để đọc lại đường đi từ sổ Gateway.

## Capabilities

### New Capabilities
<!-- none -->

### Modified Capabilities
- `project-quota-budgets`: hai lần sửa hạn mức cùng lúc đều được giữ.
- `usage-history-preservation` (thêm ở `merge-monitoring-history-instead-of-truncating`): người đã rời danh bạ thôi được đếm là được cấp.
- `gateway-provider-route-tracking` (thêm ở `add-multi-provider-routes-per-agent`): lượt gọi có từ trước migration lấy đường đi từ sổ Gateway.

## Impact

- `backend/connection_worker.py`, `db/load_org.py`, `backend/store.py`, `backend/check_api.py`
- `db/migrations/versions/019_provider_route.py`: chỉ sửa ghi chú, SQL không đổi
- `docs/reference/ghi-chep-gateway-vertex-12-2026.md`, `docs/reference/data-loading-and-backup.md`
- `tests/connection_quota_cases.py`, `tests/history_preservation_cases.py`
- Không đổi giao diện, hình dạng dữ liệu của API hay cấu trúc bảng.
- Không gồm: phòng ban đã bị bỏ khỏi file vẫn còn trong `dim_unit`; thời gian chờ 35 giây của nút "Kiểm tra Gateway"; mô tả cũ của `load_billing.py --rebuild`.
