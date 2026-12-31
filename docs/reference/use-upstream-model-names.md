# Bỏ tên tắt model, gọi bằng tên model gốc: tài liệu để review

Change: `openspec/changes/use-upstream-model-names/` (proposal, design, specs, tasks).
Ngày viết: 31/12/2026. Trạng thái: **xong 2/7 việc** (phần code của trang "Kết nối agent").
Chưa đổi cấu hình Gateway nào, chưa đổi agent nào.

## 1. Vấn đề

Nhiều tuyến trên Gateway mang tên riêng khác tên model (`gemini-flash-lite`, `tap-flash-lite`, ...).

- Admin phải nghĩ ra tên, agent phải học tên đó.
- Nhìn tên không biết model hay phiên bản nào đang chạy.
- Ô chọn model của DMS trộn tên model thật với "Gateway Alias: ...", người dùng thắc mắc.

**Lý do cũ và vì sao không còn đúng.** `gateway-architecture-and-agent-integration.md` ghi: agent gọi
bằng bí danh để "đổi model upstream không phải sửa agent". Nay mỗi agent **tự chọn model**; khi một
model bị ngừng thì agent tự đổi.

## 2. Quy tắc mới

Agent gửi đúng tên model theo quy ước của LiteLLM, `<provider>/<model>`:

| Muốn gọi | Tên gửi |
|---|---|
| Gemini qua Google AI Studio | `gemini/<model>` |
| Gemini qua Vertex (file service account) | `vertex_ai/<model>` |
| Claude, GPT, ... | `anthropic/<model>`, `openai/<model>`, ... |

Mỗi agent có tuyến `<provider>/*` cho provider nó dùng, nên model mới không cần sửa Gateway.

```yaml
- model_name: gemini/*        # hai dòng giống nhau: không còn tên tắt
  litellm_params:
    model: gemini/*
    tags: ["<mã agent>"]
```

Phần đầu `gemini/` hay `vertex_ai/` là thứ chọn đường đi, không bỏ được.

## 3. Đã làm (việc 2.1, 2.2)

### 3.1. Server tự lấy tên tuyến từ model

**Vì sao:** quy tắc phải nằm ở server thì mới áp cho mọi provider và không lách được qua API.

- `backend/connection_config.py`, `validate_models`: mục model chỉ bắt buộc `upstream`; thiếu `alias`
  thì `alias = upstream`.
- Cùng file, hàm mới `check_new_names`: `alias` khác `upstream` chỉ được chấp nhận khi **đúng cặp đó**
  đã có trong bản nháp trước hoặc bản đã áp dụng.
- `backend/connection_api.py`, `POST /api/gateway-connections`: gọi phép kiểm trên, sai thì trả 422.

**Vì sao kiểm ở API mà không trong `validate_profile`:** hồ sơ đã lưu có tên khác vẫn phải đọc,
preview và apply được. `ConnectionStore.save` không kiểm; chỉ đường vào từ trình duyệt kiểm.
Người review cân nhắc xem còn đường ghi nào khác không (hiện chỉ có endpoint này gọi `save`).

### 3.2. Trang "Kết nối agent" bỏ ô đặt tên

**Vì sao:** còn ô là còn người đặt tên.

- `web/index.html`, `web/js/gateway-connections.js`: bỏ ô "Model alias", "Model alias bổ sung",
  "Tên tuyến mới". Còn một ô "Model cho phép (agent gửi đúng tên này)".
- Hồ sơ cũ có tên khác: giữ tên, hiện dòng "Tên cũ: agent đang gửi ...". Đổi model thì tên thành
  tên model mới. Mở rồi preview mà không sửa thì không đổi gì.

### 3.3. Kiểm thử và tài liệu

- `tests/connection_config_cases.py`: tên tự lấy với nhiều provider (kể cả provider lạ); tên tự đặt bị
  từ chối; tên đã lưu được giữ; đổi model thì không giữ được tên cũ.
- `tests/connection_auth_cases.py`: API trả 422 và không lưu khi tên tự đặt.
- `tests/gateway-connections/browser_check.py`: form không còn ô tên; hồ sơ tên cũ giữ tên rồi đổi.
- `docs/reference/gateway-connection-management.md`: cập nhật một dòng.

Kết quả trên máy phát triển: bộ tích hợp kết nối 147 phép đạt, bộ Python 259 phép đạt (CI chạy 256,
ba phép còn lại thuộc một file chưa commit), kiểm giao diện trên Chrome đạt.

### 3.4. Triển khai riêng phần này có an toàn không

Có: tuyến đang chạy và hồ sơ đã áp dụng không bị sửa. Cần build lại `web`, `api` và khởi động lại
connection worker (worker dùng `connection_config.py`).

### 3.5. Sau review: cảnh báo trước khi mất tên cũ

Đổi model của hồ sơ có tên cũ thì trang cảnh báo "sẽ bị gỡ khi áp dụng", phần xem trước có dòng
"Gỡ: ...", và gõ lại model cũ thì lấy lại được tên chừng nào chưa áp dụng.

## 4. Chưa làm

### 4.0. Lỗi phải sửa trước khi merge: tuyến của agent này che model của agent khác

Tuyến mang tên model cụ thể (hoặc wildcard hẹp hơn) làm agent khác bị từ chối. Nguyên nhân, số đo và
hai hướng sửa: [research-route-shadowing.md](../../openspec/changes/use-upstream-model-names/research-route-shadowing.md).
Đang chờ quyết định; **mục 3.4 bên trên không còn đúng khi thêm agent mới bằng tên model cụ thể**.

Làm **theo đúng thứ tự**; xoá tên tắt sớm là agent đang chạy bị lỗi ngay.

### 4.1. Kiểm kê (việc 1.1), chỉ đọc

**Vì sao:** cấu hình trên server có thể khác git, và chỉ sổ Gateway cho biết agent thật sự gửi gì.

Đổi `litellm` nếu database Gateway tên khác.

```bash
# mỗi agent đang gửi tên gì (30 ngày)
docker exec token-ledger-postgres sh -c 'psql -U "$POSTGRES_USER" -d litellm -c "
select request_tags::text as agent_tags, model_group as ten_agent_gui, model as model_that,
       status, count(*) as so_luot, max(\"startTime\") as lan_cuoi
from \"LiteLLM_SpendLogs\"
where \"startTime\" > now() - interval '\''30 days'\''
group by 1,2,3,4 order by 1,2"'

# key nào bị giới hạn theo tên model
docker exec token-ledger-postgres sh -c 'psql -U "$POSTGRES_USER" -d litellm -c "
select key_alias, models, metadata->>'\''tags'\'' as tags, expires
from \"LiteLLM_VerificationToken\" order by 1"'
```

Đọc kết quả:

- `model_group` là tên agent gửi (đã kiểm trên sổ thử: đúng cả khi đi qua tuyến `*`).
- **Tên tắt là dòng có `model_group` khác `model`.** Đừng chỉ nhìn có hay không dấu `/`: một tuyến tên
  `gemini/abc` vẫn có thể trỏ sang `vertex_ai/...`.
- Lượt hỏng có thể để trống `model_group`; khi đó nhìn cột `model`.
- Xem thêm file `docker/gateway/config.gateway.yaml` **trên server**.

Cũng cần xem tên `openrouter/...` hiện trên dashboard thế nào. Đọc code thì `db/load_gateway.py` cắt
đoạn đầu để đặt tên model, nên `openrouter/google/x` thành model `google/x`, tách khỏi `x`. Chưa chạy thử.

### 4.2. Tuyến đang commit trong git

| Tên tuyến | Model thật | Tag | Cần làm |
|---|---|---|---|
| `gemini-flash` | `gemini/gemini-3.6-flash` | không | Tên tắt, ai cũng gọi được |
| `gemini-flash-preview` | `gemini/gemini-3-flash-preview` | không | Tên tắt |
| `gemini-flash-lite` | `gemini/gemini-3.5-flash-lite` | `dms-feedback` | Tên tắt |
| `gemini-2.5-flash` | `gemini/gemini-2.5-flash` | `crm-feedback` | **Tên CRM đang gọi**, thiếu tiền tố |
| `gemini/*` | `gemini/*` | `crm-feedback`, `dms-feedback`, `tla-hd` | Đúng quy tắc |
| `*` | `gemini/*` | `ralli` | Cho gửi tên trơn; Ralli chưa có `gemini/*` |

Bản trên server có thể còn thêm tuyến (ví dụ `tap-flash-lite` cho `dms-tap`).

### 4.3. Thêm tuyến còn thiếu, mở quyền key (việc 3.1)

**Vì sao:** agent đổi tên khi chưa có tuyến hoặc key chưa cho phép thì bị từ chối.

- Thêm `gemini/*` (hoặc `<provider>/*` tương ứng) cho agent chưa có, **giữ nguyên tuyến cũ**.
- Key có `models` liệt kê tên tắt thì thêm tên mới vào trước.
- Một tên chỉ được đi một đường: không đặt hai tuyến `gemini/*` (ví dụ Vertex express và AI Studio)
  cho cùng một agent.

### 4.4. Đổi từng agent (việc 3.2, 3.3, ở repo của agent)

Đổi **một agent một lần**, gọi thử, xem sổ rồi mới sang agent sau. Quay lại được ngay vì tuyến cũ còn.

- **DMS:** ô chọn model (`service/src/dms/web/api/settings_api.py`) bỏ hai dòng "Gateway Alias" và gửi
  tên có tiền tố; đặt mặc định bằng tên gốc.
- **CRM:** sổ Gateway trên server (người review đã kiểm) cho thấy đang gửi `gemini-flash-lite`, không phải
  `gemini-2.5-flash`. CRM có đường dự phòng gọi thẳng Google
  ([fallback-crm-12-09.md](fallback-crm-12-09.md)). **Phải kiểm trong repo CRM** đường đó có dùng chung
  biến tên model không; nếu có, thêm tiền tố `gemini/` sẽ làm hỏng đường dự phòng. Chưa kiểm.
- **Ralli, DMS TAP, TLA:** theo kết quả kiểm kê.

### 4.5. Xoá tên tắt (việc 4.1, 4.2)

**Vì sao làm sau cùng:** đây là bước duy nhất làm đứt agent nếu sai.

- Chỉ xoá tuyến khi sổ Gateway không còn lượt nào gửi tên đó (kể cả lượt hỏng) trong thời gian theo
  dõi. **Thời gian do chủ dự án quyết**; chú ý agent chạy theo tuần hoặc tháng.
- Sửa tài liệu: `onboard-a-new-agent.md`, `noi-agent-vao-gateway-hai-phia.md`,
  `gateway-architecture-and-agent-integration.md`, `gateway-connection-management.md`.
- Không dùng `model_group_alias` để nối tên cũ sang tên mới: cơ chế đó từng che mất một tuyến thật.

**Kết quả kiểm kê trên server** (theo người review): `call-analyst`, `ai-chatbot-contract` đã gửi
`gemini/<model>`, không cần đổi. `dms-feedback` chủ yếu gửi `gemini-flash-lite`. `ralli`, `tla-hd` không có
lượt gọi trong 45 ngày. Không key nào bị giới hạn theo tên model.

## 5. Ngoài phạm vi

- Gateway không tự chọn hay đổi model, không tự chuyển đường khi lỗi.
- Model chưa có giá trong LiteLLM: chấp nhận, vì nhóm kiểm model và giá trước khi chọn.

## 6. Nhờ người review xem

1. `check_new_names` có lỗ nào không (đường ghi khác ngoài API, hồ sơ chế độ `add_routes`).
2. Tuyến `*` của `ralli` (và bất kỳ tuyến `*` nào trên server): proposal chưa nói rõ có bỏ không. Bỏ
   thì agent gửi tên trơn sẽ lỗi.
3. CRM: đường dự phòng và tên `gemini-2.5-flash` (mục 4.4).
4. Kết quả kiểm kê trên server có agent hay tên tắt nào chưa nằm trong bảng 4.2.
