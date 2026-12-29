-- 017 - Có Gateway thì lấy Gateway; hoá đơn và monitoring chỉ BÙ chỗ Gateway không có.
--
-- Chốt với người dùng 24/12/2026. Trước đó `usage_resolved` chọn nguồn theo TỪNG
-- (ngày, agent, model), và cách đó đếm đôi ở hai chỗ:
--
-- (1) HOÁ ĐƠN VÀ GATEWAY LỆCH NGÀY. Google chia ngày hoá đơn theo giờ Pacific, còn
--     monitoring, app và Gateway theo giờ Việt Nam. Lượt gọi trước khoảng 14-15 giờ nằm
--     ở hoá đơn của ngày HÔM TRƯỚC, nên cùng một lưu lượng rơi vào hai khoá khác nhau và
--     view nhận cả hai. Đo: 413.009 token Hợp Đồng = hoá đơn 13/12 = Gateway 14/12.
--
-- (2) HOÁ ĐƠN DMS CHỨA CẢ AGENT KHÁC. DMS, CRM và Call Analyst đi qua Gateway bằng CHUNG
--     project của DMS. Đo từ 06/11: hoá đơn DMS $35,25 = Gateway của ba agent $35,21.
--
-- Nên phải có MỐC cho từng agent, không chọn theo ngày. Thêm một agent chuyển sang
-- Gateway = thêm một dòng vào bảng này.

CREATE TABLE ref_gateway_takeover (
    agent_code TEXT NOT NULL,
    model_name TEXT,               -- NULL = mọi model của agent
    from_day   DATE NOT NULL,      -- ngày Việt Nam đầu tiên Gateway phủ ĐỦ
    note       TEXT NOT NULL,
    UNIQUE NULLS NOT DISTINCT (agent_code, model_name)
);
COMMENT ON TABLE ref_gateway_takeover IS
    'Tu from_day chi tinh so Gateway cho (agent, model); truoc do chi tinh hoa don/monitoring/app. '
    'Khoa bang code va ten model, khong phai id: bang nay duoc gieo TRUOC catalog.';

-- tla-hd: phần Gateway nằm ở agent `ai-chatbot-contract`, store.MERGED_AGENTS gộp tên.
-- dms-feedback cần HAI dòng: flash-lite đi qua Gateway từ đầu (hoá đơn 10/10 = Gateway
-- 10/10 = 115.970), còn gemini-2.5-flash gọi thẳng Google tới 04/11, Gateway không có.
INSERT INTO ref_gateway_takeover (agent_code, model_name, from_day, note) VALUES
    ('tla-hd',       NULL,                    '2026-10-12', 'Gateway: agent ai-chatbot-contract'),
    ('dms-feedback', 'gemini-3.5-flash-lite', '2026-09-19', 'Model chi chay qua Gateway'),
    ('dms-feedback', NULL,                    '2026-11-05', 'Tu day hoa don DMS = DMS + CRM + Call Analyst tren Gateway'),
    ('crm-feedback', NULL,                    '2026-10-27', 'Truoc do chi co luot thu');


-- Dòng nào của fact_usage_daily ĐƯỢC TÍNH. usage_resolved, bảng theo giờ và các phép kiểm
-- đều hỏi cùng một luật này.
CREATE VIEW gateway_takeover_day AS
SELECT a.agent_id, m.model_id, MIN(t.from_day) AS from_day
FROM ref_gateway_takeover t
JOIN dim_agent a ON a.code = t.agent_code
JOIN dim_model m ON t.model_name IS NULL OR m.name = t.model_name
GROUP BY a.agent_id, m.model_id;

CREATE VIEW usage_counted AS
SELECT f.*
FROM fact_usage_daily f
LEFT JOIN gateway_takeover_day t ON t.agent_id = f.agent_id AND t.model_id = f.model_id
WHERE t.from_day IS NULL
   OR CASE f.source
        WHEN 'gateway' THEN f.day >= t.from_day
        -- Hoá đơn ngày D-1 (Pacific) đã chứa phần lớn ngày D giờ Việt Nam.
        WHEN 'billing' THEN f.day < t.from_day - 1
        ELSE f.day < t.from_day
      END;
COMMENT ON VIEW usage_counted IS
    'fact_usage_daily bo nhung dong da bi nguon khac thay (ref_gateway_takeover). '
    'VAN con nhieu nguon canh nhau - muon MOT con so thi doc usage_resolved.';


-- Cột và thứ tự cột giữ nguyên bản 005. Hai thay đổi: đọc `usage_counted`, và token của
-- monitoring/app = 0 khi agent đã có hoá đơn phủ qua ngày đó (cột `covered`).
CREATE OR REPLACE VIEW usage_resolved AS
WITH keys AS (
    SELECT DISTINCT day, agent_id, model_id FROM usage_counted
),
g AS (
    SELECT day, agent_id, model_id,
           SUM(total_tokens) AS tokens, SUM(cost_usd) AS cost, SUM(calls) AS calls,
           SUM(input_tokens) AS tok_in, SUM(output_tokens) AS tok_out,
           SUM(cached_tokens) AS tok_cached
    FROM usage_counted WHERE source = 'gateway'
    GROUP BY day, agent_id, model_id
),
b AS (
    SELECT day, agent_id, model_id,
           SUM(total_tokens) AS tokens, SUM(cost_usd) AS cost, SUM(calls) AS calls,
           SUM(input_tokens) AS tok_in, SUM(output_tokens) AS tok_out,
           SUM(cached_tokens) AS tok_cached
    FROM usage_counted WHERE source = 'billing'
    GROUP BY day, agent_id, model_id
),
m AS (
    SELECT day, agent_id, model_id,
           SUM(total_tokens) AS tokens, SUM(calls) AS calls,
           SUM(input_tokens) AS tok_in, SUM(output_tokens) AS tok_out,
           SUM(cached_tokens) AS tok_cached
    FROM usage_counted WHERE source = 'monitoring'
    GROUP BY day, agent_id, model_id
),
a AS (
    SELECT day, agent_id, model_id,
           SUM(total_tokens) AS tokens, SUM(calls) AS calls,
           SUM(input_tokens) AS tok_in, SUM(output_tokens) AS tok_out,
           SUM(cached_tokens) AS tok_cached
    FROM usage_counted WHERE source = 'app'
    GROUP BY day, agent_id, model_id
),
-- Khoảng ngày hoá đơn đã phủ của từng agent. Trong khoảng này, ngày không có dòng hoá đơn
-- KHÔNG phải ngày thiếu: token của nó nằm ở dòng hoá đơn hôm trước. Lấy monitoring để lấp
-- là đếm đôi (đo 24/12/2026: Hợp Đồng thừa 35%, Sale Agent 10%).
-- Ngày ngay SAU hoá đơn cuối vẫn lấy monitoring dù có thể trùng một phần: bỏ đi thì ngày
-- mới nhất hiện 0 token trong lúc chờ hoá đơn.
-- Đọc fact_usage_daily chứ không phải usage_counted: hoá đơn sau mốc Gateway không được tính
-- nhưng vẫn chứng tỏ ngày sát mốc đã nằm trong hoá đơn (Hợp Đồng 11/10 = hoá đơn 10/10).
span AS (
    SELECT agent_id, MIN(day) AS lo, MAX(day) AS hi
    FROM fact_usage_daily WHERE source = 'billing'
    GROUP BY agent_id
),
k AS (
    SELECT keys.*, g.tokens IS NULL AND b.tokens IS NULL
                   AND COALESCE(keys.day BETWEEN span.lo AND span.hi, FALSE) AS covered
    FROM keys
    LEFT JOIN span USING (agent_id)
    LEFT JOIN g USING (day, agent_id, model_id)
    LEFT JOIN b USING (day, agent_id, model_id)
)
SELECT k.day,
       k.agent_id,
       k.model_id,
       CASE WHEN k.covered THEN 0
            ELSE COALESCE(g.tokens, b.tokens, m.tokens, a.tokens) END AS total_tokens,
       -- Ba cột này lấy từ CÙNG nguồn với total_tokens, không COALESCE riêng từng cột.
       CASE WHEN k.covered THEN 0
            WHEN g.tokens IS NOT NULL THEN g.tok_in
            WHEN b.tokens IS NOT NULL THEN b.tok_in
            WHEN m.tokens IS NOT NULL THEN m.tok_in
            ELSE a.tok_in     END               AS input_tokens,
       CASE WHEN k.covered THEN 0
            WHEN g.tokens IS NOT NULL THEN g.tok_out
            WHEN b.tokens IS NOT NULL THEN b.tok_out
            WHEN m.tokens IS NOT NULL THEN m.tok_out
            ELSE a.tok_out    END               AS output_tokens,
       CASE WHEN k.covered THEN 0
            WHEN g.tokens IS NOT NULL THEN g.tok_cached
            WHEN b.tokens IS NOT NULL THEN b.tok_cached
            WHEN m.tokens IS NOT NULL THEN m.tok_cached
            ELSE a.tok_cached END               AS cached_tokens,
       -- Tiền 0 chứ không NULL khi covered: NULL thì dashboard tự ước tính thêm tiền cho
       -- lưu lượng mà hoá đơn hôm trước đã tính.
       CASE WHEN k.covered THEN 0
            ELSE COALESCE(b.cost, g.cost) END   AS cost_usd,
       -- Lượt gọi KHÔNG bị bỏ: hoá đơn không có số lượt, chỉ monitoring/app mới biết.
       COALESCE(g.calls, m.calls, a.calls)      AS calls,
       CASE WHEN k.covered            THEN 'billing'
            WHEN g.tokens IS NOT NULL THEN 'gateway'
            WHEN b.tokens IS NOT NULL THEN 'billing'
            WHEN m.tokens IS NOT NULL THEN 'monitoring'
            WHEN a.tokens IS NOT NULL THEN 'app'   END AS token_source,
       CASE WHEN g.calls  IS NOT NULL THEN 'gateway'
            WHEN m.calls  IS NOT NULL THEN 'monitoring'
            WHEN a.calls  IS NOT NULL THEN 'app'   END AS call_source,
       -- 1 = TOKEN của dòng này chưa được hoá đơn xác nhận.
       CASE WHEN b.tokens IS NULL AND NOT k.covered THEN 1 ELSE 0 END AS token_estimated
FROM k
LEFT JOIN g ON g.day = k.day AND g.agent_id = k.agent_id AND g.model_id = k.model_id
LEFT JOIN b ON b.day = k.day AND b.agent_id = k.agent_id AND b.model_id = k.model_id
LEFT JOIN m ON m.day = k.day AND m.agent_id = k.agent_id AND m.model_id = k.model_id
LEFT JOIN a ON a.day = k.day AND a.agent_id = k.agent_id AND a.model_id = k.model_id;


-- Bản 009, chỉ đổi fact_usage_daily thành usage_counted. Thiếu bước này thì dòng hoá đơn đã
-- bị Gateway thay vẫn lọt vào chiều tài khoản (đo trên bản sao: DMS thừa 4.956.102 token).
CREATE OR REPLACE VIEW usage_by_account_resolved AS
WITH t AS (
    -- Nhanh TOKEN: lay dung nguon ma usage_resolved da chon cho token.
    SELECT f.day, f.agent_id, f.model_id, f.account_id,
           f.total_tokens, f.input_tokens, f.output_tokens, f.cached_tokens,
           f.source AS token_source
    FROM usage_counted f
    JOIN usage_resolved v
      ON v.day = f.day AND v.agent_id = f.agent_id AND v.model_id = f.model_id
     AND f.source = v.token_source
),
c AS (
    -- Nhanh CALLS: nguon KHAC, vi billing khong co cot calls.
    SELECT f.day, f.agent_id, f.model_id, f.account_id,
           f.calls, f.source AS call_source
    FROM usage_counted f
    JOIN usage_resolved v
      ON v.day = f.day AND v.agent_id = f.agent_id AND v.model_id = f.model_id
     AND f.source = v.call_source
),
gop AS (
    SELECT COALESCE(t.day, c.day)               AS day,
           COALESCE(t.agent_id, c.agent_id)     AS agent_id,
           COALESCE(t.model_id, c.model_id)     AS model_id,
           COALESCE(t.account_id, c.account_id) AS account_id,
           c.calls,
           t.total_tokens, t.input_tokens, t.output_tokens, t.cached_tokens,
           t.token_source, c.call_source
    FROM t
    FULL OUTER JOIN c
      ON c.day = t.day AND c.agent_id = t.agent_id
     AND c.model_id = t.model_id AND c.account_id = t.account_id
)
SELECT g.day, g.agent_id, g.model_id, g.account_id,
       a.username, a.full_name, a.email,
       a.kind,                      -- 'real' | 'service_account'
                                    -- 'whole_agent' | 'unattributed'
       a.unit_id, u.path AS unit_path, a.unit_conflict, a.is_shared,
       g.calls, g.total_tokens, g.input_tokens, g.output_tokens, g.cached_tokens,
       g.token_source, g.call_source
FROM gop g
JOIN account a  ON a.account_id = g.account_id
JOIN dim_unit u ON u.unit_id = a.unit_id;
