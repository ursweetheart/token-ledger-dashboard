# Lỗi tuyến che nhau: kết quả nghiên cứu

Trạng thái: PR này **chặn tạm** ở `render_routes`; vá router làm ở change riêng, **chưa sửa code router**. Image đã thử: image Gateway đang ghim
(`ghcr.io/ursweetheart/litellm_rang_dong:bfee7d0…`), tách mạng, khoá giả.

## Nguyên nhân

`Router._common_checks_available_deployment` (`litellm/router.py`): có tuyến trùng tên thì chỉ lấy nhóm
đó; việc lọc theo tag (`get_deployments_for_tag`) chạy **sau**, không quay lại xét wildcard. Tương tự,
`gemini/*` thắng `*` trước khi xét tag.

## Đo được

Cấu hình thử: `gemini/*` (dms, tla), `*` (ralli), `gemini/g25` (A, B), `gemini/g38` (A).

| Agent gọi | Hiện nay | Router vá thử | Sinh thêm tuyến |
|---|---|---|---|
| dms, tla: `g25`, `g38` | Từ chối | Được, khoá của mình | Được, khoá của mình |
| ralli: `g25`, `g38` | Từ chối | Được | Được |
| ralli: `gemini/new` | Từ chối (bị `gemini/*` che) | Được | Vẫn từ chối (bản thử chưa xử lý wildcard che wildcard) |
| A: `gemini/new`; B: `g38`, `new` | Từ chối | Vẫn từ chối | Vẫn từ chối |
| Agent lạ | Từ chối | Vẫn từ chối | Vẫn từ chối |

## Bản vá thử (chỉ trong bộ nhớ)

```python
_orig = Router._common_checks_available_deployment
def _tag_first(self, model, *args, **kwargs):
    rk = kwargs.get('request_kwargs') or {}
    tags = set((rk.get('metadata') or {}).get('tags') or [])
    mine = [d for d in self.model_list if tags & set(d['litellm_params'].get('tags') or [])
            and fnmatch.fnmatchcase(model, d['model_name'])]
    if not mine:
        return _orig(self, model, *args, **kwargs)
    best = max(mine, key=lambda d: ('*' not in d['model_name'], len(d['model_name'])))['model_name']
    out = []
    for d in mine:
        if d['model_name'] == best:
            d = {**d, 'litellm_params': dict(d['litellm_params'])}
            if '*' in best:
                upstream = d['litellm_params']['model']
                if best == '*':  # a bare name must keep the provider prefix of the route
                    d['litellm_params']['model'] = model if model.startswith(upstream[:-1]) else upstream.replace('*', model)
                else:
                    d['litellm_params']['model'] = upstream.replace('*', model[len(best) - 1:])
            out.append(d)
    return model, out
```

## Bản vá thật phải xét thêm (chưa kiểm)

- Đường gọi đồng bộ, fallback, cooldown, team và access group.
- Bước kiểm quyền model của key ở proxy.
- Đặt tên tag đọc từ `metadata` hay `litellm_metadata` tuỳ endpoint.
- Test trong fork cho ba scenario ở `specs/gateway-model-naming/spec.md`.

## Từ review

- Người review chạy bản vá trên bản sao cấu hình thật: các agent đang chạy đều đúng tuyến, đúng khoá.
  Bản đầu làm mất tiền tố `gemini/` khi gửi tên trơn qua tuyến `*`; đoạn trên đã sửa, **chưa chạy lại**.
  Change vá router cần thêm scenario cho trường hợp đó nếu còn giữ tuyến `*`.
- Không tuyến nào trên server dựa vào việc che nhau để chặn model.
- Khi router đã vá: gỡ đoạn `shortcut:` trong `render_routes`.
