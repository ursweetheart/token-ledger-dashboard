# Ghi chép: gộp dữ liệu, Vertex qua Gateway, nhiều đường provider (29–30/12/2026)

Ghi lại yêu cầu, quyết định và việc còn lại của loạt change trong PR này. Chi tiết kỹ thuật nằm
trong `openspec/changes/<tên change>/`; ở đây chỉ ghi điều cần biết để hiểu vì sao làm như vậy.

## Quy ước từ ngữ

- **Tuyến**: một cấu hình trên Gateway, nối một tên model với một provider và một khoá.
- **Đường** (`provider_route`): nhãn ghi vào sổ cho từng lượt gọi thành công: `vertex`, `ai_studio`
  hoặc tên provider khác.

## 1. Nạp dữ liệu không làm mất lịch sử

Change: `merge-monitoring-history-instead-of-truncating`.

**Vì sao.** Google chỉ giữ số Monitoring trong một cửa sổ trượt. Loader cũ xoá trắng bảng rồi nạp
lại, nên `data/` thiếu đợt cũ là mất ngày cũ.

**Quyết định.**

| Loại dữ liệu | Cách nạp |
|---|---|
| Monitoring (token, request, độ trễ) | Gộp; phép đo trùng giữ giá trị lớn hơn; không xoá dòng chỉ có trong database |
| Hoá đơn, TLA Contract, Ralli | Chỉ thay khối mà file mới có; khối bị mất dòng thì dừng, cần `--accept-removed` |
| Danh bạ | Thêm hoặc cập nhật, giữ nguyên mã tài khoản |

Không làm: tự động sao lưu. Database giờ là nơi giữ lịch sử nên **cần sao lưu định kỳ**.

## 2. Kết nối Vertex từ tab "Kết nối agent"

Change: `add-vertex-auth-to-gateway-connections`.

**Yêu cầu.** Agent vẫn chỉ dùng virtual key của Gateway; khoá của provider nằm ở Gateway. Có chỗ
chọn kiểu xác thực và kéo thả file key trên giao diện.

**Quyết định.**

- Ba kiểu xác thực: API key, Vertex express, Vertex service account (file JSON, project, location).
- File key được kiểm tra, lưu trên máy chạy worker và mount chỉ đọc vào Gateway. Không vào git.
- Danh sách model và giá: Gateway tự tải lại mỗi 24 giờ bằng tính năng sẵn có của LiteLLM.
  Đã cân nhắc viết một service riêng và không làm.

## 3. Một agent, nhiều đường provider

Change: `add-multi-provider-routes-per-agent`.

**Yêu cầu.** Một agent (ví dụ DMS) dùng cả Vertex và AI Studio bằng cùng một virtual key, và sổ
phải cho biết mỗi request đi đường nào.

**Quyết định.**

- Mỗi model trong hồ sơ có thể mang kiểu xác thực và khoá riêng; không khai thì dùng của hồ sơ.
- **Agent chọn đường bằng tên model.** Không dùng header hay hook riêng trên Gateway.
- Đường được xác định lúc nạp sổ và lưu ở `fact_call.provider_route`.

## 4. Bỏ giới hạn RPM/TPM

Change: `remove-gateway-rate-limits`.

**Vì sao.** Không cần đến, thêm ô phải điền và thêm một nguồn lỗi 429. Chi tiêu đã chặn bằng ngân
sách của từng virtual key.

**Quyết định.** Bỏ ô trên giao diện; hồ sơ cũ còn giá trị này vẫn đọc được và bị bỏ qua. Quota phía
provider không đổi.

## 5. Thêm tuyến cho agent cấu hình sẵn

Change: `add-provider-routes-to-existing-agents`.

**Yêu cầu.** Agent được nối bằng tay (như `dms-feedback`) phải thêm được đường mới ngay trên giao
diện, không đụng vào tuyến đang chạy. Giai đoạn này chỉ **thêm**, chưa sửa tuyến viết tay.

**Quyết định.**

- **Agent quyết định model; Gateway chỉ cho phép và điều hướng.** Không bắt đặt tên tuyến riêng:
  tên tuyến chính là tên model agent gửi.
- Dùng wildcard theo provider (`vertex_ai/*`, `gemini/*`) để agent đổi model mà không phải cấu hình
  lại. Tuyến wildcard thì tên phải trùng model.
- Tên mới không được chồng lên tên đang có của cùng agent hoặc của tuyến dùng chung, vì LiteLLM có
  thể chia một tên cho cả hai đường.
- Chỉ sửa và gỡ được tuyến do trang thêm.
- Không cấp hay thu hồi key, không có ngân sách riêng cho tuyến mới: tuyến mới tính vào ngân sách
  của key đang dùng.
- Key bị giới hạn model thì phải bấm cho phép tên mới, sau khi áp dụng.

**Giao diện (cả tab "Kết nối agent").**

- Thông báo nổi ở góc phải: đang chạy, thành công, lỗi (lỗi phải tự đóng).
- Khung thêm tuyến rộng hết trang.
- Gỡ tuyến bằng biểu tượng thùng rác trên bảng; chỉ gỡ thật sau khi lưu và áp dụng.

## Sự cố đã gặp

- **Áp dụng lỗi rồi phục hồi cũng lỗi.** Worker tham chiếu `managed.env` chưa tồn tại, và lúc phục
  hồi tạo lại container thiếu `runtime.yaml` nên mất cổng. Đã sửa cả hai trong worker.
- **CI đỏ sau khi push.** Hai bộ kiểm chưa theo kịp câu truy vấn và cột `provider_route` mới. Đã sửa,
  CI xanh ở commit `955ea88`.

## Đã kiểm

- DMS gọi `vertex_ai/gemini-3.8-flash` qua Gateway: thành công, sổ ghi agent `dms-feedback`, đường
  `vertex`.
- DMS gọi `gemini/gemini-3.8-flash`: **lỗi xác thực**, vì khoá AI Studio trên máy thử không hợp lệ.
  Sổ ghi lượt lỗi ở đường `ai_studio`.

## Chưa làm

| Change | Việc |
|---|---|
| `add-vertex-auth-to-gateway-connections` | 1.2: thử một lượt Vertex express và đối chiếu giá. 6.1: chạy trọn express và service account, xem model và tiền trên dashboard |
| `add-multi-provider-routes-per-agent` | 2.2: viết và làm theo tài liệu hai đường. 5.1: agent mới gọi cả hai đường bằng một key |
| `add-provider-routes-to-existing-agents` | 3.2: làm thử theo tài liệu. 4.1: gọi được cả tên cũ (AI Studio) và tên mới (Vertex) |
| `merge-monitoring-history-instead-of-truncating` | 4.4 chưa đánh dấu trong `tasks.md`, dù job kiểm giữ lịch sử đã xanh trên CI |

## Khi đưa lên server

- Nâng database lên migration `019` (`main` đang ở `017`). Sao lưu trước.
- Sau migration, chạy **một lần** `python db/load_gateway.py --routes-only`. Migration đoán đường của lượt gọi
  cũ theo tiền tố tên model, nên lượt Vertex express cũ (cũng mang `gemini/`) bị ghi thành `ai_studio`;
  lệnh này đọc lại sổ Gateway và chỉ sửa nhãn đường. Không dùng `--full` cho việc này: `--full` còn
  ghi lại phòng ban của các lượt cũ theo phòng hiện tại của tài khoản.
  Cách chạy: [load-gateway-routes-only.md](load-gateway-routes-only.md).
- `docker/gateway/config.gateway.yaml` và `config/gateway-agents.yaml` sửa trên máy thử **không** nằm
  trong PR, để tránh xung đột với cấu hình trên server. Vì vậy:
  - tuyến viết tay trên server vẫn còn `rpm`/`tpm`, phải gỡ tại chỗ;
  - tuyến Vertex của DMS phải thêm lại trên tab "Kết nối agent", kèm file key.
- Build lại `web`, `api` và khởi động lại connection worker.
