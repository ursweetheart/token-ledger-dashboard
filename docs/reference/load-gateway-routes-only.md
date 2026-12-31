# `load_gateway.py --routes-only`: sửa nhãn đường của các lượt Vertex cũ

Chỉ cần chạy **một lần** trên mỗi server, ngay sau khi nâng database lên migration `019`.

## Vì sao cần

Migration `019` thêm cột `fact_call.provider_route` (đường: `vertex`, `ai_studio`, ...) và điền cho các
lượt cũ. Sổ của dashboard chỉ giữ tên model, mà lượt Vertex express cũng mang tên `gemini/...` như
AI Studio, nên nó bị ghi thành `ai_studio`. Sổ Gateway còn giữ địa chỉ đã gọi (`api_base`), đủ để
phân biệt.

Lượt mới được ghi đúng ngay lúc nạp, không cần lệnh này.

## Lệnh làm gì

- Đọc sổ Gateway, lấy các lượt đi Vertex.
- Trong `fact_call`, lượt nào trong số đó đang ghi `ai_studio` thì đổi thành `vertex`.
- Không thêm, không xoá dòng, không đổi cột nào khác.

Chạy lại lần nữa không gây gì: không còn dòng nào để đổi.

## Cách chạy

Sao lưu database trước. Trên server chạy Docker:

```bash
# chỉ đếm, không ghi
docker compose --profile refresh run --rm --build ledger-refresh \
    python3 db/load_gateway.py --routes-only --dry-run

# ghi thật
docker compose --profile refresh run --rm --build ledger-refresh \
    python3 db/load_gateway.py --routes-only
```

`--build` để image có code mới sau khi pull. Chạy trực tiếp bằng Python thì đặt `TOKEN_LEDGER_DSN`
và `GATEWAY_DSN` rồi gọi `python db/load_gateway.py --routes-only`.

Kết quả in ra số lượt sẽ đổi (`would relabel N calls to vertex`) hoặc đã đổi
(`relabelled N calls to vertex`). `0` nghĩa là không có lượt nào bị ghi sai.

## Khác gì `--full`

`--full` đọc lại toàn bộ sổ và ghi đè nhiều cột của lượt đã có, trong đó có phòng ban
(`unit_id`) theo phòng **hiện tại** của tài khoản. Người đã chuyển phòng sẽ bị chuyển cả lượt cũ.
Vì vậy không dùng `--full` chỉ để sửa nhãn đường.

## Giới hạn

Lượt đã bị dọn khỏi sổ Gateway thì không sửa được nhãn.
