/* ═══════════════════════════════════════════════════════════════════════
   Nối dashboard với backend đọc database.

   Nạp TRƯỚC app.js. CHỈ BƠM DỮ LIỆU — không đụng vào giao diện: không thêm
   phần tử, không đổi chữ, không đổi màu. Dashboard trông y hệt như trước, chỉ
   khác là số bên trong đến từ database.

   Không gọi được backend thì file này trả về LÝ DO, không im lặng rút lui: xem
   `load()` ở cuối file. app.js quyết định vẽ lý do đó thế nào — file này không
   vẽ gì.

   Bật backend (PHẢI có, dashboard không còn dữ liệu dự phòng):
       docker compose up -d
       python -m uvicorn backend.main:app --port 8000

   Đổi địa chỉ backend: thêm ?api=http://may-khac:8000 vào URL, hoặc sửa
   DEFAULT_BASE bên dưới.

   ─── PHẢI CÓ KHOÁ (từ 21/08/2026) ────────────────────────────────────
   Backend trả 401 cho mọi endpoint không mang `Authorization: Bearer`.
   Người xem nhập khoá một lần, trình duyệt nhớ trong localStorage.
   KHOÁ KHÔNG BAO GIỜ ĐI QUA URL — xem khối `khoa()` bên dưới để biết vì sao.

   ─── VÌ SAO PHẢI CHUYỂN ĐỔI ───────────────────────────────────────────
   Database nói bằng từ vựng của nó (agent_id, total_tokens, token_source).
   app.js nói bằng từ vựng cũ từ thời nhập Excel (a, m, ti, to). Chỗ dịch giữa
   hai bên nằm gọn trong file này, để app.js không phải sửa và database không
   phải bóp méo theo màn hình.

   ─── TỶ LỆ ÁP DỤNG KHÔNG THEO THANH TRƯỢT NGÀY ───────────────────────
   /api/adoption trả về chỉ tiêu TÍCH LUỸ trên toàn bộ dữ liệu, kèm from_day/
   to_day. Đó là chủ ý: "đã từng dùng chưa" ép vào một kỳ thì cùng một agent
   nhảy từ 49% xuống 7% chỉ vì đổi kỳ, mà con số nào cũng trông như phép đo.

   ─── BA CHỖ KHÔNG CÓ NGUỒN, VÀ ĐỂ 0 CHỨ KHÔNG BỊA ────────────────────
       ug   nhóm người dùng     — không nguồn nào ghi
       u    số user được cấp    — là ảnh chụp, không phải số đo theo ngày
       c    số cuộc chat        — không đo được
   Ba trường này để 0. Trước đây dashboard suy chúng ra bằng hệ số; số suy ra
   trông y hệt số đo, nên thà để trống còn hơn.
   ═══════════════════════════════════════════════════════════════════════ */
(function (global) {
  "use strict";

  var DEFAULT_BASE = global.location.protocol === "file:"
    ? "http://127.0.0.1:8000"
    : "";

  function base() {
    try {
      var q = new URLSearchParams(global.location.search).get("api");
      if (q) return q.replace(/\/+$/, "");
    } catch (e) {}
    return DEFAULT_BASE;
  }

  /* ─── KHOÁ ĐỌC API ────────────────────────────────────────────────────
     Backend từ chối mọi endpoint không mang `Authorization: Bearer <khoá>`.

     KHOÁ KHÔNG BAO GIỜ ĐI QUA URL. Ngay phía trên, `base()` đọc `?api=...`,
     nên lối "cứ thêm `?key=...` cho nhanh" là lối tự nhiên nhất và nó SAI:
     tham số truy vấn nằm trong nhật ký truy cập của máy chủ, trong lịch sử
     trình duyệt, và trong header `Referer` gửi sang bên thứ ba. Ba chỗ đó
     không xoá lại được. File này CỐ Ý không có dòng nào đọc `?key=`.

     Dùng `Authorization: Bearer` chứ không đặt tên riêng kiểu
     `X-Dashboard-Key`: ngày lên JWT theo người, header KHÔNG đổi tên - chỉ
     đổi thứ nằm sau chữ `Bearer`. Frontend viết một lần.

     Từ 23/12/2026 trình duyệt chỉ giữ PHIÊN ADMIN, không còn ô nhập khoá đọc. */
  /* PHIÊN CẤT THEO TỪNG ĐỊA CHỈ BACKEND, không cất một phiên dùng cho mọi nơi.

     Đây không phải chuyện tiện dụng, mà là bịt một lỗ do CHÍNH change này mở
     ra. `base()` ngay phía trên cho phép đổi địa chỉ backend bằng `?api=...`.
     Trước đây tham số đó chỉ quyết định ĐỌC DỮ LIỆU TỪ ĐÂU. Từ lúc trình duyệt
     giữ một bí mật, nó quyết định luôn GỬI BÍ MẬT ĐI ĐÂU:

         ai do gui link  dashboard?api=http://host-la:8000
         -> trinh duyet dinh kem khoa cua nguoi bam vao request toi host do
         -> khong canh bao nao, vi day van la mot tinh nang co that

     Cất theo địa chỉ thì một địa chỉ lạ đơn giản là KHÔNG có phiên nào: người
     dùng gặp màn hình đăng nhập và phải tự gõ vào — tức phải cố ý. */

  /* Khoá đọc mà các bản trước đã lưu: không còn dùng, xoá để khỏi nằm lại trong máy. */
  try {
    Object.keys(global.localStorage).forEach(function (k) {
      if (k.indexOf("tokenledger.key:") === 0) global.localStorage.removeItem(k);
    });
  } catch (e) {}

  /* PHIÊN ADMIN: token do /api/auth/login cấp, hết hạn sau 8 giờ. Nằm trong
     sessionStorage (mất khi đóng tab), không vào localStorage, vì token này sửa được
     cấu hình kết nối. */
  var SESSION_PREFIX = "tokenledger.admin:";

  function phien() {
    try {
      var s = JSON.parse(global.sessionStorage.getItem(SESSION_PREFIX + base()));
      if (s && s.token && s.expires_at * 1000 > Date.now()) return s;
    } catch (e) {}
    return null;
  }

  function xoaPhien() {
    try { global.sessionStorage.removeItem(SESSION_PREFIX + base()); } catch (e) {}
  }

  function khoa() {
    var s = phien();
    return s ? s.token : "";
  }

  /* Lỗi mang theo ĐỦ THÔNG TIN để phân loại được, không chỉ một câu chữ.
     `loai` là thứ app.js dùng để chọn thông báo; `endpoint` và `maHttp` là thứ
     người đọc cần để biết phải sửa ở đâu. */
  function makeError(kind, message, extra) {
    var e = new Error(message);
    e.kind = kind;
    e.apiBase = base();
    if (extra) for (var k in extra) if (extra.hasOwnProperty(k)) e[k] = extra[k];
    return e;
  }

  /* ─── TÊN AGENT HIỆN TRÊN MÀN HÌNH ───────────────────────────────────
     Database giữ tên gốc `Tools Quizzer`; trong công ty người ta gọi nó là
     "Tool dịch". Đổi Ở ĐÂY, trong lớp dịch, chứ không đổi trong database: tên
     gốc còn phải khớp với nguồn thu thập.

     ĐỔI CHO MỌI ĐƯỜNG mà tên agent đi vào app.js - dòng usage, danh bạ tài
     khoản, sổ theo tài khoản, tỷ lệ áp dụng, hạn mức, danh sách chưa nối
     billing. Sót một đường là hai tên cùng sống: ô lọc hiện "Tool dịch" còn cột
     ma trận hiện "Tools Quizzer", và mọi phép tra THEO TÊN (budget, no-billing)
     lặng lẽ trượt - không lỗi nào báo ra, chỉ là hạn mức biến mất. */
  var TEN_AGENT_HIEN = { "Tools Quizzer": "Tool dịch" };

  function tenAgent(name) {
    var s = String(name == null ? "" : name);
    return TEN_AGENT_HIEN[s] || s;
  }

  function fetchJson(path) {
    var k = khoa(), headers = {};
    if (k) headers["Authorization"] = "Bearer " + k;
    return fetch(base() + path, { cache: "no-store", headers: headers }).then(
      function (r) {
        /* 401 là một loại RIÊNG, không gộp vào "endpoint-error". Hai tình
           huống này đòi hai hành động khác hẳn nhau: 401 là "nhập lại khoá",
           còn 500 là "đi xem log uvicorn". Gộp chung thì người xem đọc được
           một câu không giúp họ làm gì. */
        if (r.status === 401) {
          throw makeError("unauthorized", "khoa khong dung hoac da doi",
                          { endpoint: path, httpStatus: 401 });
        }
        /* Máy chủ trả lời nhưng trả mã lỗi - KHÁC HẲN không nối được. Giữ
           riêng hai trường hợp này: một cái là "bật backend lên", cái kia là
           "backend đang lỗi ở endpoint nào đó". */
        if (!r.ok) {
          throw makeError("endpoint-error", path + " → HTTP " + r.status,
                          { endpoint: path, httpStatus: r.status });
        }
        return r.json();
      },
      function () {
        /* fetch chỉ reject khi KHÔNG tới được máy chủ: chưa bật, sai cổng,
           mạng chặn, hoặc CORS. Không phân biệt được sâu hơn từ trong trang -
           trình duyệt cố ý không nói, nên đừng đoán. */
        throw makeError("unreachable", "khong toi duoc " + base() + path,
                        { endpoint: path });
      });
  }

  /* Độ trễ và mã trả về đo ở mức (ngày, agent) — KHÔNG có chiều model.
     Gộp về khoá "ngày|agent" rồi gắn cho mọi dòng model của agent đó.

     Đây là chỗ duy nhất trong file này làm một việc không hoàn toàn đúng, nên
     nói thẳng: p95 gắn cho từng dòng model là p95 CỦA CẢ AGENT, không phải của
     riêng model đó. Cộng gộp lại theo trọng số request sẽ ra xấp xỉ đúng ở mức
     agent, nhưng đọc trên một dòng model đơn lẻ thì con số ấy không có nghĩa
     riêng. Google không đo độ trễ theo model, nên không có cách nào đúng hơn. */
  function perfByAgent(perf) {
    var out = {};
    function slot(k) {
      if (!out[k]) out[k] = { r: 0, e4: 0, e5: 0, e429: 0, lat: 0, lat99: 0,
                              enough: false };
      return out[k];
    }
    (perf.response_codes || []).forEach(function (x) {
      var d = slot(x.day + "|" + x.agent_id),
          code = String(x.response_code),
          n = x.calls || 0;
      d.r += n;
      if (code === "429") d.e429 += n;
      else if (code.charAt(0) === "4") d.e4 += n;
      else if (code.charAt(0) === "5") d.e5 += n;
    });
    (perf.latency || []).forEach(function (x) {
      var d = slot(x.day + "|" + x.agent_id);
      d.lat = x.p95_seconds || 0;
      d.lat99 = x.p99_seconds || 0;
      d.enough = !!x.enough_samples;
    });
    return out;
  }

  /* Bộ lọc agent dùng cây NGUỒN: không gộp canonical liên agent, không đổi cha.
     Giữ cả nút kỹ thuật để usage còn tra được ID; chúng không là lựa chọn tổ chức. */
  function orgTree(catalog) {
    var all = catalog.units || [];
    var agents = {};
    (catalog.agents || []).forEach(function(a){ agents[a.agent_id] = tenAgent(a.name); });
    var canonicalOf = {};
    all.forEach(function (u) { canonicalOf[u.unit_id] = u.unit_id; });

    var out = [];
    all.forEach(function (u) {
      out.push({
        id: u.unit_id,
        name: u.name,
        parent: u.parent_id || null,
        level: u.level,
        agentId: u.agent_id,
        agent: agents[u.agent_id] || "",
        technical: !!u.is_technical,
        /* Cấp gom thuần tuý - báo cáo bắt đầu BÊN DƯỚI nó. Trước 20/08/2026
           app.js ghim cứng hai mã `company` và `rd-corp` cho việc này. */
        reportAggregate: !!u.is_report_aggregate
      });
    });
    return { units: out, canonicalOf: canonicalOf };
  }

  var TIEN_TO_DON_VI_KY_THUAT = "Đơn vị sử dụng ";

  function primaryUnit(catalog) {
    /* Đơn vị hiện ở cột "Phòng ban / Đơn vị" của mỗi dòng usage.

       SỬA THỨ NHẤT — ƯU TIÊN ĐƠN VỊ THẬT.
       Bản cũ chỉ so `level` nhỏ nhất. Hai hàng kỹ thuật "Chưa quy được"
       (`__unattributed_5__`, `__unattributed_8__`) có level 0, nhỏ hơn cả gốc
       cây thật (level 1) - nên chúng THẮNG. Hệ quả đo 30/08/2026: toàn bộ usage
       của Trợ lý ảo Ralli và Trợ Lý Ảo Hợp Đồng mang nhãn "Chưa quy được", dù
       hai agent này có cây tổ chức đầy đủ. Bảng "Chi tiết theo AI Agent & phòng
       ban" vì thế nói sai về đúng hai agent có phòng ban thật.

       SỬA THỨ HAI — AGENT KHÔNG CÓ CÂY THÌ PHÒNG BAN LÀ CHÍNH TÊN AGENT.
       Sáu project Google Cloud Console không có phòng ban lẫn người dùng.
       Database dựng cho mỗi cái một hàng kỹ thuật "Đơn vị sử dụng <agent>"
       (db/load_org.py:309) để phép JOIN không rơi mất chúng. Trên màn hình thì
       quy ước là gọi thẳng tên agent - "Sale Agent", không phải "Đơn vị sử dụng
       Sale Agent". Đổi NHÃN ở đây, giữ nguyên `unit_id` để mọi phép tra theo mã
       vẫn trúng hàng cũ trong database. */
    var ten = {};
    (catalog.agents || []).forEach(function (a) { ten[a.agent_id] = tenAgent(a.name); });

    var that = {}, ky = {};
    (catalog.units || []).forEach(function (u) {
      var bang = u.is_technical ? ky : that;
      var cur = bang[u.agent_id];
      if (!cur || (u.level || 0) < (cur.level || 0)) bang[u.agent_id] = u;
    });

    var out = {};
    Object.keys(ky).forEach(function (id) { out[id] = ky[id]; });
    Object.keys(that).forEach(function (id) { out[id] = that[id]; });   // đơn vị thật đè lên

    Object.keys(out).forEach(function (id) {
      var u = out[id];
      /* CHỈ đổi nhãn hàng "Đơn vị sử dụng <agent>". "Chưa quy được" cũng là hàng
         kỹ thuật nhưng nó nói một chuyện KHÁC - "không lần ra được đơn vị" - và
         đổi tên nó thành tên agent là biến một lời thú nhận thành một khẳng định. */
      if (!u.is_technical) return;
      if (String(u.name || "").indexOf(TIEN_TO_DON_VI_KY_THUAT) !== 0) return;
      if (!ten[id]) return;
      out[id] = { unit_id: u.unit_id, name: ten[id], level: u.level,
                  agent_id: u.agent_id, is_technical: true };
    });
    return out;
  }

  function buildState(usage, perf, catalog) {
    var byAgent = perfByAgent(perf),
        unit = primaryUnit(catalog),
        tree = orgTree(catalog);
    var agentName = {};
    (catalog.agents || []).forEach(function (a) { agentName[a.agent_id] = tenAgent(a.name); });

    /* PHẢI CHIA số lượt lỗi cho các dòng model, KHÔNG lặp lại nguyên con số.

       app.js gộp bằng `a.e4 += row.e4` — cộng thẳng số lượt. Nếu mỗi dòng model
       của cùng một agent đều mang nguyên con số lỗi của cả agent thì tổng bị
       nhân lên đúng bằng số model. Đã đo: tab Hiệu năng báo tỉ lệ thành công
       91,9% trong khi số thật là 99,9% — sai gấp 81 lần, và nó trông hoàn toàn
       hợp lý trên màn hình.

       Chia theo tỷ lệ số lượt gọi của từng dòng, nên cộng lại đúng bằng con số
       của agent. Agent nào không có lượt gọi nào thì dồn hết vào dòng đầu để
       lỗi không biến mất. */
    var callsPerAgentDay = {};
    (usage.rows || []).forEach(function (x) {
      var k = x.day + "|" + x.agent_id;
      callsPerAgentDay[k] = (callsPerAgentDay[k] || 0) + (x.calls || 0);
    });
    var firstRowSeen = {};

    var days = {}, dayOrder = [];
    (usage.rows || []).forEach(function (x) {
      if (!days[x.day]) { days[x.day] = []; dayOrder.push(x.day); }
      var key = x.day + "|" + x.agent_id;
      var p = byAgent[key] || {};
      var u = unit[x.agent_id];
      var total = callsPerAgentDay[key] || 0;
      var share;
      if (total > 0) share = (x.calls || 0) / total;
      else { share = firstRowSeen[key] ? 0 : 1; firstRowSeen[key] = 1; }

      /* Độ trễ KHÔNG chia — nó là phân vị, không phải số đếm. app.js lấy trung
         bình có trọng số theo số lượt, nên lặp lại cùng một p95 trên mọi dòng
         của agent sẽ ra đúng p95 của agent đó. */
      var enough = !!p.enough;

      /* `cached` CÓ BA NGHĨA KHÁC NHAU TUỲ NGUỒN - cái bẫy đắt nhất của dữ
         liệu này, và dashboard đã dính:
             billing     SKU RIÊNG, NẰM NGOÀI input -> total = i + o + cached
             app         TẬP CON của prompt_tokens  -> total = i + o
             monitoring  không có phép đo nào       -> luôn NULL
         Chỉ chuyển tiếp `cached` khi nó nằm NGOÀI input. Nhờ vậy app.js cộng
         ti + to + cached là ra đúng tổng mà không cần biết nguồn nào.
         Trước 15/08 app.js chỉ cộng ti + to, tức đánh rơi toàn bộ token cache
         của hoá đơn: 224,6 / 851,9 triệu = 26% tổng token không lên màn hình. */
      var cachedOutsideInput = x.token_source === "billing" ? (x.cached_tokens || 0) : 0;

      days[x.day].push({
        day: x.day,
        a: tenAgent(x.agent) || agentName[x.agent_id] || ("agent " + x.agent_id),
        d: u ? u.name : "—",
        /* Mã đơn vị, đã quy về bản chuẩn. app.js ghép usage vào đơn vị bằng mã
           này; `d` (TÊN) giữ lại để hiện ra và để đối chiếu khi lần lỗi.
           Ghép bằng tên thì gãy lặng lẽ mỗi khi app đổi nhãn tiếng Việt. */
        unitId: u ? (tree.canonicalOf[u.unit_id] || u.unit_id) : "",
        m: x.model,
        ug: "", u: 0, c: 0,
        ti: x.input_tokens || 0,
        to: x.output_tokens || 0,
        r: x.calls != null ? x.calls : 0,
        /* er là TỶ LỆ (%) của cả agent - app.js lấy trung bình có trọng số theo
           số lượt nên không chia. */
        er: p.r ? (100 * ((p.e4 || 0) + (p.e5 || 0) + (p.e429 || 0)) / p.r) : 0,
        /* Dưới ngưỡng mẫu thì để 0: app.js coi lat=0 là "không có số liệu" và
           hiện '-' thay vì vẽ một con số vô nghĩa từ 3 lượt gọi. */
        lat: enough ? (p.lat || 0) : 0,
        lat99: enough ? (p.lat99 || 0) : 0,
        e4: (p.e4 || 0) * share,
        e5: (p.e5 || 0) * share,
        e429: (p.e429 || 0) * share,
        /* eKnown là SỐ LƯỢT biết được mã trả về, không phải cờ 0/1 - app.js
           cộng nó lại rồi dùng làm mẫu số. Để cờ thì mẫu số thành "số dòng". */
        eKnown: (p.r || 0) * share,
        cached: cachedOutsideInput,
        /* TIỀN LẤY TỪ HOÁ ĐƠN, không nhân lại token với đơn giá.
           NULL ở những ngày hoá đơn chưa về - khi đó app.js mới ước tính, và
           cột token_estimated nói rõ dòng nào là ước tính. */
        cost: x.cost_usd,
        estimated_cost_usd: x.estimated_cost_usd,
        estimate_source: x.estimate_source,
        estimate_status: x.estimate_status,
        price_version_id: x.price_version_id,
        priced_rows: x.priced_rows,
        unpriced_rows: x.unpriced_rows,
        /* Ba trường dưới đây không thuộc hình dạng cũ — thêm vào để phần hiển
           thị nào cần thì biết con số này đáng tin đến đâu. app.js hiện không
           đọc chúng; chúng có mặt để không mất thông tin trong lúc dịch. */
        _source: x.token_source,
        _estimated: !!x.token_estimated,
        _latencyEnough: enough
      });
    });
    dayOrder.sort();

    /* Bảng giá lấy từ database (Cloud Billing Catalog), không gõ tay.

       HAI BẢN CHỈ MỤC CỦA CÙNG MỘT BẢNG GIÁ, vì hai nơi hỏi bằng hai khoá khác
       nhau và không nơi nào đổi được:
           pricing      khoá theo TÊN model - dòng /api/usage trả `model`
           pricingById  khoá theo model_id  - dòng /api/usage-by-account trả
                        `model_id` chứ không trả tên (xem backend/store.py)
       Dựng cả hai ở đây, trong lớp dịch, thay vì bắt app.js tự tra chéo. */
    var pricing = {}, pricingById = {}, modelNameById = {};
    (catalog.models || []).forEach(function (m) {
      /* TEN model theo model_id - dung cho MOI model, ke ca model chua co gia.
         /api/usage-by-account tra `model_id`, con o loc Model tren man hinh
         liet ke TEN. Khong co bang tra nay thi hai ben khong bao gio gap nhau. */
      modelNameById[m.model_id] = m.name;
      if (m.price_input != null || m.price_output != null) {
        // `c` chỉ dùng cho những ngày hoá đơn chưa về. Model nào chưa có giá
        // cache thì để 0 - thà thiếu một khoản nhỏ còn hơn bịa một đơn giá.
        var p = { i: m.price_input, o: m.price_output,
                  c: m.price_cached };
        pricing[m.name] = p;
        pricingById[m.model_id] = p;
      }
    });

    /* Ngân sách tháng lấy từ ref_budget qua /api/catalog, thay cho hằng số
       AGENT_MONTHLY_BUDGETS gõ tay trong app.js. Hai bên đang trùng khớp, nhưng
       trùng khớp hôm nay không phải bảo đảm: đổi hạn mức trên Google Cloud thì
       chỉ database biết. Agent chưa đặt hạn mức USD (Ralli đặt theo token) thì
       bỏ qua, không suy ra 0 - 0 nghĩa là "hết hạn mức", khác hẳn "chưa đặt". */
    var budgets = [];
    (catalog.agents || []).forEach(function (a) {
      if (a.budget_usd != null) budgets.push({ agent: tenAgent(a.name), usd: a.budget_usd });
    });

    /* Cây đơn vị từ database, đã gộp hai cây thành một. app.js CHƯA dùng - nó
       vẫn đang chạy trên ORG_UNITS gõ cứng (108 đơn vị, app.js:67-177). Bước
       thay nằm ở nhóm 4-7 của change serve-department-metrics-from-database.
       Phơi sẵn ở đây để bước đó chỉ còn là đổi nguồn, không phải viết lại phép
       gộp: đã đối chiếu 20/08/2026, cây này cho ra ĐÚNG 15 gốc báo cáo mà bản
       gõ cứng đang cho. */
    /* Agent CHƯA NỐI Google Billing. Khác hẳn "hoá đơn chưa về": bên kia vài
       ngày là hết, bên này suy ra mãi cho tới khi ai đó nối billing cho project.
       `dim_agent.has_google_source` đã tách riêng chuyện này khỏi
       `gcp_project_id` từ 14/08/2026 - `tla-ralli` CÓ project nhưng chưa nối. */
    var noBilling = {};
    (catalog.agents || []).forEach(function (a) {
      if (!a.has_google_source) noBilling[tenAgent(a.name)] = true;
    });

    var routes = (perf.routes || []).map(function (x) {
      return { day: x.day, a: agentName[x.agent_id] || ("#" + x.agent_id), route: x.route,
               r: x.calls || 0, tokens: x.total_tokens || 0, cost: x.cost_usd || 0 };
    });

    return { days: days, dayOrder: dayOrder, pricing: pricing, routes: routes,
             pricingById: pricingById, modelNameById: modelNameById,
             units: tree.units, canonicalUnitOf: tree.canonicalOf,
             noBillingAgents: noBilling,
             budgets: budgets, fxRate: catalog.fx_rate || null };
  }

  /* Gọi một endpoint hạn mức. LUÔN resolve, không bao giờ reject.

     Thông báo lỗi lấy nguyên văn `detail` của FastAPI khi có, vì nó là thứ nói
     được VÌ SAO bị từ chối ("must not be negative", "no key named ..."). Một câu
     "lưu không được" chung chung thì người dùng không sửa được gì. */
  function quotaCall(path, method, payload, credential) {
    // `credential`: khoá quản trị kết nối cho đường ghi sức khỏe agent; bỏ trống thì dùng khoá đọc.
    var k = credential || khoa(), headers = {}, goi;
    if (k) headers["Authorization"] = "Bearer " + k;
    if (payload) headers["Content-Type"] = "application/json";
    try {
      goi = fetch(base() + path, {
        method: method, cache: "no-store", headers: headers,
        body: payload ? JSON.stringify(payload) : undefined
      });
    } catch (e) {
      /* `fetch` ném NGAY thay vì trả Promise hỏng - hiếm, nhưng xảy ra khi môi
         trường không có `fetch`, hoặc một tiện ích mở rộng chặn lời gọi. Không
         bắt ở đây thì lỗi lọt ra ngoài và app.js treo ở chữ "Đang lưu…" mãi mãi:
         `.then` của nó không bao giờ chạy, kể cả nhánh thất bại. */
      return Promise.resolve({ ok: false, message: "khong goi duoc: " + (e && e.message) });
    }
    return goi.then(function (r) {
      return r.json().then(function (j) { return { r: r, j: j }; },
                           function () { return { r: r, j: null }; });
    }).then(function (x) {
      if (x.r.ok) return { ok: true, data: x.j };
      var d = x.j && x.j.detail;
      // `status` và `detail` thô cho phía gọi cần phân nhánh (409 của "Chạy ngay" mang `id`).
      return { ok: false, status: x.r.status, detail: d,
               message: (typeof d === "string" ? d : JSON.stringify(d || {}))
                        || ("HTTP " + x.r.status) };
    }, function () {
      return { ok: false, message: "khong toi duoc " + base() + path };
    });
  }

  global.TokenLedgerAPI = {
    gatewayIdentities: function (query) {
      return quotaCall('/api/gateway-identities?' + new URLSearchParams(query).toString(), 'GET');
    },
    /* Sức khỏe agent. Hai hàm đọc dùng khoá đọc; hai hàm ghi nhận khoá riêng nếu có. */
    agentHealth: function () { return quotaCall('/api/agent-health', 'GET'); },
    agentHealthRun: function (id) {
      return quotaCall('/api/agent-health/runs/' + encodeURIComponent(id), 'GET');
    },
    setAgentHealthSchedule: function (runAt, credential) {
      return quotaCall('/api/agent-health/schedule', 'PUT', { run_at: runAt }, credential);
    },
    startAgentHealthRun: function (credential) {
      return quotaCall('/api/agent-health/run', 'POST', undefined, credential);
    },
    pricingProviders: async function () {
      // ponytail: page the existing catalog; use a distinct-provider endpoint if catalog size grows.
      var providers=new Set();
      for(var offset=0;offset<100000;offset+=200){
        var res=await quotaCall('/api/pricing/models?offset='+offset+'&limit=200','GET');
        if(!res.ok)return res;
        res.data.rows.forEach(function(row){if(row.provider)providers.add(row.provider);});
        if(res.data.rows.length<200)return {ok:true,data:Array.from(providers).sort()};
      }
      return {ok:false,message:'Danh sách provider vượt giới hạn tải; vui lòng thu hẹp catalog.'};
    },
    pricingCall: function (endpoint, method, payload, key, query) {
      var path = '/api/pricing/' + endpoint;
      if(key != null) path += '?catalog_key=' + encodeURIComponent(key);
      else if(query) path += '?' + new URLSearchParams(query).toString();
      return quotaCall(path, method || 'GET', payload);
    },
    base: base,

    /* Token gửi kèm mọi lời gọi; rỗng khi chưa đăng nhập. File này KHÔNG vẽ gì. */
    khoa: khoa,

    /* Đăng nhập admin. Cùng hợp đồng `{ok, ...}` không ném như các hàm ghi bên dưới. */
    phien: phien,
    xoaPhien: xoaPhien,
    dangNhap: function (username, password) {
      return quotaCall('/api/auth/login', 'POST', { username: username, password: password }).then(function (r) {
        if (!r.ok) return r;
        try { global.sessionStorage.setItem(SESSION_PREFIX + base(), JSON.stringify(r.data)); }
        catch (e) { return { ok: false, message: 'Trình duyệt không cho lưu phiên đăng nhập.' }; }
        return { ok: true };
      });
    },
    dangXuat: function () {
      var s = phien();
      xoaPhien();
      return s ? quotaCall('/api/auth/logout', 'POST', undefined, s.token) : Promise.resolve({ ok: true });
    },

    /* ─── HẠN MỨC ────────────────────────────────────────────────────────
       Ba hàm này là ĐƯỜNG GHI DUY NHẤT của cả frontend. Mọi thứ khác trong
       file này chỉ đọc.

       Chúng trả về `{ok:true, data}` hoặc `{ok:false, message}` - KHÔNG ném.
       Cùng hợp đồng với `load()` ở dưới, và cùng một lý do: phía gọi phải
       phân biệt được "lưu xong" với "lưu hỏng" để không hiện số mới như thể
       đã lưu. Đó đúng là cái bẫy của panel nhập tay bị xoá 17/08/2026. */
    quotaList: function () { return quotaCall("/api/quota", "GET"); },

    quotaSet: function (keyAlias, usd) {
      return quotaCall("/api/quota?key_alias=" + encodeURIComponent(keyAlias),
                       "POST", { quota_usd: usd });
    },

    quotaTopUp: function (keyAlias, usd) {
      return quotaCall("/api/quota/top-up?key_alias=" + encodeURIComponent(keyAlias),
                       "POST", { quota_usd: usd });
    },

    /* Trả về Promise, LUÔN resolve - không bao giờ reject.
       Hình dạng kết quả:
           { ok: true,  data: <state> }
           { ok: false, error: { kind, message, apiBase, endpoint?, httpStatus? } }

       VÌ SAO KHÔNG resolve(null) NHƯ TRƯỚC
       ------------------------------------
       Trước 17/08/2026 mọi thất bại đều thành `null`, nên bốn tình huống rất
       khác nhau trông y hệt nhau ở phía gọi:

           backend chưa bật            -> null
           một endpoint trả 500        -> null
           database chưa có dữ liệu    -> null
           mở bằng file://             -> null

       Bốn cái đó cần bốn câu trả lời khác nhau cho người xem, mà `null` thì
       không mang nổi thông tin nào. Kết quả là dashboard giữ nguyên số cũ trên
       màn hình và chỉ ghi một dòng console.warn - phải mở DevTools mới thấy.

       VÌ SAO VẪN KHÔNG reject
       -----------------------
       Backend chưa chạy là chuyện thường, không phải ngoại lệ chương trình. Nếu
       reject thì mọi chỗ gọi phải bọc try/catch, và một lần quên là quay lại
       đúng chỗ cũ: thất bại im lặng. */
    load: function () {
      var health;
      /* Mở bằng file:// thì fetch tới http://127.0.0.1:8000 sẽ hỏng vì lý do
         khác hẳn (origin 'null', CORS), và cách khắc phục cũng khác - phải chạy
         máy chủ tĩnh, không phải bật backend. Bắt trường hợp này TRƯỚC khi thử
         gọi, để không báo sai nguyên nhân. */
      if (global.location && global.location.protocol === "file:") {
        return Promise.resolve({
          ok: false,
          error: {
            kind: "file-protocol",
            message: "dang mo bang file://, khong goi duoc API",
            apiBase: base()
          }
        });
      }
      /* Chưa có khoá thì KHÔNG gọi endpoint dữ liệu nào, kể cả /api/health.
         Cứ gọi rồi nhận 401 cũng ra cùng màn hình, nhưng nó ghi một dòng 401
         vào log máy chủ mỗi lần ai đó mở trang - và tệ hơn: nó biến "chưa
         đăng nhập bao giờ" thành "hết phiên", tức nói sai chuyện đang xảy ra. */
      if (!khoa()) {
        return Promise.resolve({
          ok: false,
          error: {
            kind: "need-key",
            message: "chua dang nhap",
            apiBase: base()
          }
        });
      }
      return fetchJson("/api/health")
        .then(function (h) {
          health = h;
          var r = (h.ranges && h.ranges.usage) || {};
          if (!r.from) {
            throw makeError("empty-database",
                            "database chua co du lieu su dung",
                            { endpoint: "/api/health" });
          }
          var q = "?start=" + r.from + "&end=" + r.to;
          return Promise.all([fetchJson("/api/usage" + q),
                              fetchJson("/api/performance" + q),
                              fetchJson("/api/catalog"),
                              fetchJson("/api/adoption"),
                              fetchJson("/api/accounts"),
                              fetchJson("/api/usage-by-account" + q)])
            .then(function (r) {
              /* ĐẶT TÊN NGAY, KHÔNG ĐỌC THEO CHỈ SỐ XUỐNG DƯỚI. Bỏ `/api/thinking`
                 ra khỏi danh sách này làm lệch mọi `r[N]` phía sau nó, và kiểu lỗi
                 đó KHÔNG ném exception - nó chỉ đưa sai bảng vào sai chỗ. Cùng lý
                 lẽ `backend/store.py::_rows` đã ghi cho việc đọc cột theo tên. */
              return { usage: r[0], perf: r[1], catalog: r[2],
                       adoption: r[3], accounts: r[4], byAccount: r[5] };
            });
        })
        .then(function (r) {
          var state = buildState(r.usage, r.perf, r.catalog);
          state.health = health;
          state.adoption = ((r.adoption && r.adoption.rows) || []).map(function (x) {
            return x && x.agent ? Object.assign({}, x, { agent: tenAgent(x.agent) }) : x;
          });
          /* Giữ unit_id nguồn: cây của mỗi agent được hiển thị độc lập. */
          state.accounts = ((r.accounts && r.accounts.rows) || []).map(function (a) {
            /* `agents` = mọi agent nơi người này có mặt (backend store.accounts, D4).
               Dịch tên cùng một kiểu với `agent`, không thì lọc theo tên sẽ lệch. */
            return Object.assign({}, a, {
              agent: tenAgent(a.agent),
              agents: (Array.isArray(a.agents) ? a.agents : [a.agent]).map(tenAgent)
            });
          });
          state.byAccount = ((r.byAccount && r.byAccount.rows) || []).map(function (x) {
            return x && x.agent ? Object.assign({}, x, { agent: tenAgent(x.agent) }) : x;
          });
          /* Cảnh báo độ phủ đi KÈM bảng theo người dùng, không để app.js phải
             nhớ sang hỏi /api/health - xem ghi chú ở backend/main.py. */
          state.accountWarnings = (r.byAccount && r.byAccount.warnings) || [];
          return { ok: true, data: state };
        })
        .catch(function (e) {
          /* Vẫn ghi console cho người đang mở DevTools, NHƯNG console không còn
             là chỗ duy nhất biết chuyện: lý do được trả về để app.js hiện lên
             màn hình. File này KHÔNG vẽ gì - đó là hợp đồng ghi ở đầu file. */
          console.warn("[TokenLedgerAPI] " + (e.kind || "loi") + ": " + e.message);
          return {
            ok: false,
            error: {
              kind: e.kind || "unknown",
              message: e.message,
              apiBase: e.apiBase || base(),
              endpoint: e.endpoint,
              httpStatus: e.httpStatus
            }
          };
        });
    }
  };
})(window);
