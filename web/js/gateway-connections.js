/* Uses the admin login session, bound to the backend origin it was opened for. */
(function (global) {
  'use strict';
  function base() {
    var value = new URLSearchParams(global.location.search).get('api');
    return (value || (global.location.protocol === 'file:' ? 'http://127.0.0.1:8000' : global.location.origin)).replace(/\/+$/, '');
  }
  // Backend messages an admin meets in normal use; rarer operator errors stay as sent.
  var VIETNAMESE = {
    'Key file must be JSON text of at most 16 KB': 'File key phải là JSON, tối đa 16 KB.',
    'Key file must be a service_account JSON key': 'File không phải key JSON của service account.',
    'Key file must use the Google OAuth token endpoint': 'File key trỏ tới địa chỉ cấp token không phải của Google.',
    'Key file is missing service account fields': 'File key thiếu trường của service account.',
    'Upload the service account file before using its reference': 'Hãy tải file key lên trước khi dùng tham chiếu này.',
    'Worker unavailable; inspect operation status before retrying': 'Không kết nối được dịch vụ quản lý Gateway. Xem trạng thái thao tác trước khi thử lại.',
    'Profile revision changed': 'Hồ sơ vừa được sửa ở nơi khác. Bấm Tải lại rồi làm lại.',
    'Preview expired; review a fresh preview': 'Bản xem trước đã cũ. Hãy xem lại bản mới.',
    'Apply this revision before issuing or testing keys': 'Hãy áp dụng bản này trước khi sinh hoặc kiểm tra key.',
    'Another deployment operation is running': 'Đang có một thao tác triển khai khác chạy. Đợi xong rồi thử lại.',
    'models.alias: a provider wildcard alias must equal its upstream': 'Tuyến provider/* phải mang đúng tên provider/*.',
    'Deployment recovery is required': 'Lần áp dụng trước bị lỗi. Bấm "Phục hồi thao tác bị lỗi" trước.'
  };
  var credential = '', credentialOrigin = '', selected = null, preview = null, poll = null, drift = null;
  // `adding` is set while the form only adds routes to an agent the tab does not own.
  var adding = null, legacyAgents = [], agentInfo = null;
  // Form has edits not yet saved as a draft revision. Code that writes a form field
  // (import-secret, add/remove model) must set it too: programmatic writes fire no `input`.
  var dirty = false;
  var root = document.getElementById('gateway-connections');
  if (!root) return;
  function el(id) { return document.getElementById('connection-' + id); }
  // The box is sticky (see CSS) so it stays visible while the page scrolls: never scroll for it.
  // Floating notice. `kind`: true/'error' stays until closed, 'busy' until replaced, the rest fade.
  var toastTimer = null;
  function message(text, kind) {
    var box = el('message'), error = kind === true || kind === 'error';
    clearTimeout(toastTimer);
    var body = document.createElement('span');
    body.textContent = /drift/.test(text) ? text + ' — Bấm "So sánh với bản trước đó" để xem và chấp nhận.' : text;
    var close = document.createElement('button'); close.type = 'button'; close.textContent = '×';
    close.setAttribute('aria-label', 'Đóng thông báo');
    close.addEventListener('click', function () { box.replaceChildren(); });
    box.replaceChildren(body, close);
    box.classList.toggle('is-error', error);
    box.classList.toggle('is-ok', kind === 'ok');
    if (!error && kind !== 'busy') toastTimer = global.setTimeout(function () { box.replaceChildren(); }, 8000);
  }
  // Inconclusive is not a failure: missing evidence does not prove the route wrong.
  function mark(value) {
    if (['verified', 'applied', 'issued', 'refresh-complete'].indexOf(value) >= 0) return '✅ ';
    if (['failed', 'mismatch', 'recovery-required'].indexOf(value) >= 0) return '❌ ';
    if (value === 'inconclusive') return '⚠️ ';
    // Needs a request ID from the deployed app; nothing will change it on its own.
    if (value === 'awaiting-agent-request') return '➖ ';
    return '⏳ ';
  }
  // External-agent evidence is excluded: the pinned image can never verify it.
  function summary(result) {
    var checks = [result.gateway, result.reporting].filter(Boolean);
    var passed = checks.filter(function (v) { return v === 'verified'; }).length;
    if (checks.some(function (v) { return mark(v) === '❌ '; })) return '❌ Tổng kết: kết nối lỗi, xem lý do ở trên';
    if (checks.indexOf('inconclusive') >= 0) return '⚠️ Tổng kết: chưa đủ bằng chứng, hãy kiểm tra lại';
    if (passed === checks.length) return '✅ Tổng kết: kết nối Gateway đạt (' + passed + '/' + checks.length + ')';
    return '⏳ Tổng kết: đang chờ bằng chứng (' + passed + '/' + checks.length + ' mục đã đạt)';
  }
  function status(record) {
    var lines = [];
    if (record.draft) {
      lines.push((record.draft.name || (adding && adding.name)) + ' (' + record.code + ')');
      lines.push('Bản nháp: ' + record.revision + ' · Đã áp dụng: ' + (record.applied_revision || 'Chưa áp dụng'));
      var managed = record.draft.mode !== 'add_routes';
      (record.keys || []).forEach(function (key) {
        lines.push('Key: ' + key.key_alias + ' · ' + key.status + ' · Hạn mức: ' +
          (key.budget.mode === 'unlimited' ? 'Không giới hạn' : key.budget.usd + ' USD'));
      });
      if (managed && !(record.keys || []).length) lines.push('Chưa cấp Virtual Key.');
      if (record.operations && record.operations.length) record = record.operations[0];
      else lines.push('Chưa có thao tác áp dụng hoặc bằng chứng kết nối.');
    }
    if (record.status) {
      lines.push(mark(record.status) + 'Thao tác: ' + record.kind + ' · Trạng thái: ' + record.status + ' · Bước: ' + record.stage);
      var result = record.result || {};
      if (result.reporting) lines.push(mark(result.reporting) + 'Usage dashboard: ' + result.reporting);
      if (result.gateway) lines.push(mark(result.gateway) + 'Kiểm chứng Gateway: ' + result.gateway);
      if (result.external_agent) lines.push(mark(result.external_agent) + 'Ứng dụng agent: ' + result.external_agent +
        (result.external_agent === 'awaiting-agent-request' ? ' (không tự đổi — cần Request ID từ app)' : ''));
      if (result.reason) lines.push(result.reason);
      lines.push('Mã thao tác: ' + record.id);
      if (record.kind === 'verify' && (result.gateway || result.reporting)) lines.push('─────────────', summary(result));
    }
    el('status').textContent = lines.join('\n');
  }
  function clearKey() { el('issued-key').value = ''; el('key-once').hidden = true; }
  function logout() {
    credential = ''; credentialOrigin = ''; selected = null; preview = null; drift = null; adding = null; agentInfo = null;
    clearTimeout(poll); clearKey(); el('workspace').hidden = true;
    el('provider-key').value = ''; el('test').elements.virtual_key.value = '';
    el('status').textContent = ''; el('preview-summary').textContent = ''; el('preview-result').textContent = '';
    dirty = false;
  }
  async function request(path, body) {
    var origin = new URL(base()).origin;
    if (!credential || origin !== credentialOrigin) {
      logout(); throw new Error('Hãy tải lại trang và đăng nhập admin cho địa chỉ backend này.');
    }
    var response = await global.fetch(base() + '/api/gateway-connections' + path, {
      method: body === undefined ? 'GET' : 'POST', redirect: 'error',
      headers: { Authorization: 'Bearer ' + credential, 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body)
    });
    var result = await response.json();
    if (!response.ok) {
      if (response.status === 401 || response.status === 403) logout();
      if (response.status === 401) throw new Error('Phiên đăng nhập đã hết hạn. Tải lại trang để đăng nhập lại.');
      throw new Error(typeof result.detail === 'string' ? VIETNAMESE[result.detail] || result.detail : 'Thông tin không hợp lệ.');
    }
    return result;
  }
  // Re-enable by state, not blindly: Apply needs a current preview, accepting drift needs a review.
  function enabled(id) {
    if (id === 'apply') return !!preview;
    if (id === 'accept-drift') return !!drift;
    return true;
  }
  function bind(id, event, action) {
    el(id).addEventListener(event, async function (e) {
      e.preventDefault();
      var control = e.currentTarget;
      if (control.tagName === 'BUTTON') control.disabled = true;
      try { await action(e); } catch (error) { message(error.message, true); }
      finally { if (control.tagName === 'BUTTON') control.disabled = !enabled(id); }
    });
  }
  function field(name) { return el('form').elements[name]; }
  // The form no longer matches the last preview: forget it, including what is on screen.
  function invalidate() {
    dirty = true; preview = null; el('apply').disabled = true;
    el('preview-summary').textContent = ''; el('preview-result').textContent = '';
  }
  // Routable chat models from the pinned Gateway; suggestions only, the worker re-checks on preview.
  var catalog = { providers: [], models: {} };
  function renderModels() {
    fillOptions(el('model-options'), field('auth_type').value, el('provider').value);
    el('extra-models').querySelectorAll('.connection-extra-model').forEach(function (group) { group.showAuth(); });
  }
  function fillOptions(list, auth, provider) {
    var providers = (provider ? [provider] : catalog.providers).filter(function (p) {
      var only = AUTH_PROVIDER[auth];
      return only ? p === only : p !== 'vertex_ai';
    });
    var options = [];
    providers.forEach(function (p) {
      [p + '/*'].concat(catalog.models[p] || []).forEach(function (name) {
        var option = document.createElement('option'); option.value = name; options.push(option);
      });
    });
    list.replaceChildren.apply(list, options);
  }
  // Each Vertex type calls through one LiteLLM provider; the worker enforces the same rule.
  var AUTH_PROVIDER = { vertex_express: 'gemini', vertex_sa: 'vertex_ai' };
  function showAuth() {
    var auth = field('auth_type').value, file = auth === 'vertex_sa';
    el('form').querySelectorAll('[data-auth]').forEach(function (node) { node.hidden = (node.getAttribute('data-auth') === 'file') !== file; });
    el('express-note').hidden = auth !== 'vertex_express';
    field('vertex_project').required = file;
    field('vertex_project').disabled = field('vertex_location').disabled = !file;
    el('provider').value = AUTH_PROVIDER[auth] || '';
    el('provider').disabled = !!AUTH_PROVIDER[auth];
    renderModels();
  }
  // Another type means another kind of secret and model names: keep nothing from the previous one.
  function switchAuth() {
    ['secret_ref','upstream','vertex_project'].forEach(function (name) { field(name).value = ''; });
    field('vertex_location').value = 'global';
    showSavedName(field('upstream'), el('saved-name'));
    el('provider-key').value = ''; el('vertex-file').value = ''; el('vertex-identity').textContent = '';
    // Rows with their own credential do not depend on the profile's type.
    el('extra-models').querySelectorAll('.connection-extra-model').forEach(function (group) {
      if (!group.querySelector('[data-model-field=auth_type]').value) group.remove();
    });
    showAuth(); invalidate();
  }
  // Who each uploaded key belongs to. The server does not return it again, so it lasts until page reload.
  var identities = {};
  async function uploadKey(file, use) {
    if (!file) return;
    var target = new URL(base());
    if (target.protocol !== 'https:' && ['localhost','127.0.0.1','[::1]'].indexOf(target.hostname) < 0) {
      throw new Error('Trang đang dùng HTTP từ máy khác: không gửi file key. Hãy mở bằng HTTPS.');
    }
    if (file.size > 16384) throw new Error('File key tối đa 16 KB.');
    var result = await request('/secrets/vertex', { value: await file.text() });
    var identity = identities[result.secret_ref] =
      result.client_email + ' · project ' + result.project_id + ' · key …' + result.private_key_id.slice(-6);
    if (use) use(result, identity);
    else {
      field('secret_ref').value = result.secret_ref; field('vertex_project').value = result.project_id;
      el('vertex-identity').textContent = identity;
    }
    invalidate();
    message('Đã lưu file key; bấm "4. Lưu thành bản nháp & xem lại" để lưu và xem trước.', 'ok');
  }
  async function loadCatalog() {
    var result = null;
    try { result = await request('/catalog'); }
    catch (error) { message('Chưa tải được danh mục model: ' + error.message, true); }
    catalog = result && Array.isArray(result.providers) && result.models ? result : { providers: [], models: {} };
    el('provider').replaceChildren(new Option('Tất cả provider', ''));
    catalog.providers.forEach(function (p) { el('provider').add(new Option(p, p)); });
    showAuth();
  }
  function budget() {
    if (field('budget_mode').value === 'unlimited') return { mode: 'unlimited' };
    var raw = field('budget_usd').value, amount = Number(raw);
    if (!raw.trim() || !Number.isFinite(amount) || amount < 0) throw new Error('Nhập hạn mức USD không âm hoặc chọn không giới hạn.');
    return { mode: 'finite', usd: amount };
  }
  function input() {
    if (adding) return { code: adding.code, mode: 'add_routes', models: [] };  // save() appends the rows
    var p = { code: field('code').value, name: field('name').value,
      user_mode: field('user_mode').value, reporting_start_date: field('reporting_start_date').value,
      active: field('active').checked, secret_ref: field('secret_ref').value,
      models: [{ alias: routeName(field('upstream')), upstream: field('upstream').value }],
      budget: budget(),
      quota_response_mode: field('quota_response_mode').value };
    // API key is the absence of auth_type, so older profiles compare equal.
    var auth = field('auth_type').value;
    if (auth !== 'api_key') p.auth_type = auth;
    if (auth === 'vertex_sa') { p.vertex_project = field('vertex_project').value; p.vertex_location = field('vertex_location').value || 'global'; }
    return p;
  }
  // The agent calls a model by its own name. An entry saved under another name keeps it until the model changes.
  // `draft` is what the form shows; an old name can also live only in the applied profile.
  function rememberName(upstream, draft, applied) {
    function other(m) { return m && m.alias !== m.upstream; }
    var model = other(draft) ? draft : other(applied) ? applied : null;
    upstream.dataset.savedName = model ? model.alias : '';
    upstream.dataset.savedUpstream = model ? model.upstream : '';
  }
  function routeName(upstream) {
    var saved = upstream.dataset.savedName;
    return saved && upstream.dataset.savedUpstream === upstream.value ? saved : upstream.value;
  }
  function showSavedName(upstream, note) {
    var saved = upstream.dataset.savedName;
    note.hidden = !saved;
    note.textContent = !saved ? '' : routeName(upstream) === saved
      ? 'Tên cũ: agent đang gửi "' + saved + '". Đổi model thì tên này bị gỡ.'
      : '⚠️ Tên cũ "' + saved + '" sẽ bị gỡ khi áp dụng; agent còn gửi tên này sẽ bị lỗi.';
  }
  var TRASH = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v5M14 11v5"/></svg>';
  function trashButton(label, action) {
    var node = document.createElement('button'); node.type = 'button'; node.className = 'connection-trash';
    node.title = label; node.setAttribute('aria-label', label); node.innerHTML = TRASH;
    node.addEventListener('click', action);
    return node;
  }
  var modelLists = 0;
  function addModel(model, applied) {
    var group = document.createElement('div'); group.className = 'connection-extra-model';
    function add(text, control, name, parent) {
      var label = document.createElement('label'); label.textContent = text;
      if (name) control.setAttribute('data-model-field', name);
      control.className = control.tagName === 'SELECT' ? 'filter-select' : 'text-input';
      label.appendChild(control); (parent || group).appendChild(label); return control;
    }
    function input(type) { var node = document.createElement('input'); if (type) node.type = type; return node; }
    function button(text) {
      var node = document.createElement('button'); node.type = 'button'; node.className = 'btn btn-secondary'; node.textContent = text; return node;
    }
    var upstream = add(adding ? 'Model cho phép (agent gửi đúng tên này)' : 'Model bổ sung (agent gửi đúng tên này)', input(), 'upstream');
    var savedNote = document.createElement('p'); group.appendChild(savedNote);
    rememberName(upstream, model, applied);
    var list = document.createElement('datalist'); list.id = 'connection-model-options-' + (++modelLists);
    group.appendChild(list); upstream.setAttribute('list', list.id); upstream.required = true;
    var auth = add('Kiểu xác thực của model này', document.createElement('select'), 'auth_type');
    [['', 'Như model đầu'], ['api_key', 'API key'], ['vertex_express', 'Vertex express (API key)'], ['vertex_sa', 'Vertex service account (file)']]
      .slice(adding ? 1 : 0)  // an added route has no "first model" to borrow from
      .forEach(function (o) { auth.add(new Option(o[1], o[0])); });
    var own = document.createElement('div'); own.className = 'connection-extra-fields'; group.appendChild(own);
    var ref = add('Tham chiếu khoá của model này', input(), 'secret_ref', own); ref.placeholder = 'KEY_MANAGED_…';
    var byKey = document.createElement('div'), byFile = document.createElement('div');
    byKey.className = byFile.className = 'connection-extra-fields'; own.append(byKey, byFile);
    var secret = add('Khoá API provider mới', input('password'), null, byKey); secret.autocomplete = 'new-password';
    var store = button('Lưu key và lấy tham chiếu'); byKey.appendChild(store);
    var file = add('File key JSON', input('file'), null, byFile); file.accept = '.json,application/json';
    var identity = document.createElement('p'); byFile.appendChild(identity);
    var project = add('Google Cloud project', input(), 'vertex_project', byFile);
    var location = add('Location', input(), 'vertex_location', byFile);
    project.pattern = location.pattern = '[a-z0-9\\-]+';
    group.showAuth = function () {
      var isFile = auth.value === 'vertex_sa';
      own.hidden = !auth.value; byKey.hidden = isFile; byFile.hidden = !isFile;
      ref.required = !!auth.value; project.required = isFile;
      fillOptions(list, auth.value || field('auth_type').value, '');
    };
    auth.addEventListener('change', function () {
      ref.value = project.value = secret.value = ''; location.value = 'global'; identity.textContent = '';
      // A service account file only reaches Vertex: offer all of it, the admin may narrow it.
      if (adding) {
        if (auth.value === 'vertex_sa' && !upstream.value) upstream.value = 'vertex_ai/*';
        else if (auth.value !== 'vertex_sa' && upstream.value === 'vertex_ai/*') upstream.value = '';
        showSavedName(upstream, savedNote);
      }
      group.showAuth(); invalidate();
    });
    store.addEventListener('click', async function () {
      var value = secret.value; secret.value = ''; store.disabled = true;
      try { ref.value = (await request('/secrets', { value: value })).secret_ref; invalidate(); message('Đã lưu secret cho model này.', 'ok'); }
      catch (error) { message(error.message, true); }
      finally { store.disabled = false; }
    });
    file.addEventListener('change', async function () {
      var picked = file.files[0]; file.value = '';
      try {
        await uploadKey(picked, function (result, who) { ref.value = result.secret_ref; project.value = result.project_id; identity.textContent = who; });
      } catch (error) { message(error.message, true); }
    });
    function drop() { group.remove(); invalidate(); }
    var remove = adding ? trashButton('Bỏ tuyến', drop) : button('Bỏ model');
    if (!adding) remove.addEventListener('click', drop);
    group.dataset.savedName = (model && model.alias) || '';
    group.appendChild(remove); el('extra-models').appendChild(group);
    var m = model || {};
    upstream.value = m.upstream || '';
    auth.value = m.secret_ref ? m.auth_type || 'api_key' : adding ? 'api_key' : '';
    ref.value = m.secret_ref || ''; project.value = m.vertex_project || ''; location.value = m.vertex_location || 'global';
    identity.textContent = identities[m.secret_ref] || '';
    upstream.addEventListener('input', function () { showSavedName(upstream, savedNote); });
    showSavedName(upstream, savedNote);
    group.showAuth();
  }
  function readModel(group) {
    function value(name) { return group.querySelector('[data-model-field=' + name + ']').value; }
    var m = { alias: routeName(group.querySelector('[data-model-field=upstream]')), upstream: value('upstream') }, auth = value('auth_type');
    if (!auth) return m;
    m.secret_ref = value('secret_ref');
    if (auth !== 'api_key') m.auth_type = auth;
    if (auth === 'vertex_sa') { m.vertex_project = value('vertex_project'); m.vertex_location = value('vertex_location') || 'global'; }
    return m;
  }
  function keyChoices(profile) {
    el('key-select').replaceChildren(new Option('Chọn key',''));
    var active = (profile.keys || []).filter(function (key) { return key.status === 'active'; });
    active.forEach(function (key) {
      // Label by agent, budget and creation time (VN) so a person can tell keys apart; the value stays the alias.
      var made = new Date(key.created_at).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', hour12: false });
      var cap = key.budget && key.budget.mode === 'finite' ? key.budget.usd + ' USD' : 'không giới hạn';
      el('key-select').add(new Option(key.code + ' · ' + cap + ' · tạo ' + made + ' · …' + key.key_alias.slice(-6), key.key_alias));
    });
    // One active key leaves nothing to choose; with two or more the person must pick (no wrong-key mistakes).
    if (active.length === 1) el('key-select').selectedIndex = 1;
  }
  function setMode(agent) {
    adding = agent; agentInfo = null;
    root.querySelectorAll('[data-full-only]').forEach(function (node) {
      node.hidden = !!agent;
      // Disabled fields are skipped by form validation; hidden ones are not.
      node.querySelectorAll('input, select').forEach(function (control) { control.disabled = !!agent; });
    });
    root.querySelectorAll('[data-add-only]').forEach(function (node) { node.hidden = !agent; });
    el('form').classList.toggle('is-adding', !!agent);
    el('add-model').textContent = agent ? 'Thêm tuyến' : 'Thêm model';
    el('agent-routes').tBodies[0].replaceChildren(); el('agent-keys').replaceChildren();
  }
  var PATHS = { vertex: 'Vertex', ai_studio: 'Google AI Studio' };
  // Same rule as the worker: an empty list or a matching pattern already allows the name.
  function allows(models, name) {
    return !models.length || models.some(function (m) {
      return m === '*' || m === 'all-proxy-models' || (m.slice(-1) === '*' ? name.indexOf(m.slice(0, -1)) === 0 : m === name);
    });
  }
  function renderAgent() {
    el('agent-routes').tBodies[0].replaceChildren.apply(el('agent-routes').tBodies[0], agentInfo.routes.map(function (r) {
      var row = document.createElement('tr');
      [r.name, r.upstream, PATHS[r.path] || r.path, r.added ? 'Thêm từ trang này' : 'Cấu hình sẵn (chỉ xem)', ''].forEach(function (text) {
        var cell = document.createElement('td'); cell.textContent = text; row.appendChild(cell);
      });
      if (!r.added) return row;
      var group = Array.prototype.filter.call(el('extra-models').children, function (g) { return g.dataset.savedName === r.name; })[0];
      function dropped() { row.className = 'is-removed'; row.cells[3].textContent = 'Sẽ gỡ khi áp dụng'; row.cells[4].replaceChildren(); }
      if (!group) { dropped(); return row; }
      group.querySelector('.connection-trash').hidden = true;  // its bin is in this row
      row.cells[4].appendChild(trashButton('Gỡ tuyến ' + r.name, function () {
        group.remove(); invalidate(); dropped();
        message('Đã bỏ ' + r.name + ' khỏi bản nháp. Lưu và áp dụng thì tuyến mới được gỡ.');
      }));
      return row;
    }));
    var box = el('agent-keys'), applied = (selected && selected.applied && selected.applied.models) || [];
    box.replaceChildren();
    function line(text) { var p = document.createElement('p'); p.textContent = text; box.appendChild(p); return p; }
    if (!agentInfo.keys.length) line('Không có key đang hoạt động nào mang tag của agent này.');
    agentInfo.keys.forEach(function (key) {
      var row = line((key.key_alias || '(key không tên)') + ': ' + (applied.length ? '' : 'chưa có tuyến mới nào được áp dụng.'));
      applied.forEach(function (m) {
        if (allows(key.models, m.alias)) { row.append(' ✅ gọi được ' + m.alias); return; }
        if (!key.key_alias) { row.append(' ➖ chưa gọi được ' + m.alias + ' (sửa key tại Gateway)'); return; }
        var button = document.createElement('button'); button.type = 'button'; button.className = 'btn btn-secondary';
        button.textContent = 'Cho phép ' + m.alias;
        button.addEventListener('click', async function () {
          if (!global.confirm('Thêm tên ' + m.alias + ' vào key ' + key.key_alias + '? Phần khác của key giữ nguyên.')) return;
          button.disabled = true;
          try {
            await request(requireProfile() + '/keys/models', { key_alias: key.key_alias, model: m.alias, confirm: true });
            await loadAgent(); message('Đã thêm ' + m.alias + ' vào key ' + key.key_alias + '.', 'ok');
          } catch (error) { button.disabled = false; message(error.message, true); }
        });
        row.append(' ', button);
      });
    });
  }
  async function loadAgent() {
    var agent = adding, info = await request('/agents/' + encodeURIComponent(agent.code));
    if (adding !== agent) return;  // another agent was chosen meanwhile
    agentInfo = info; renderAgent();
  }
  // `add:<code>` picks an agent to add routes to; anything else is a tab-owned profile.
  async function choose(value) {
    el('select').value = value;
    if (value.indexOf('add:') !== 0) { fill(value ? await request('/' + encodeURIComponent(value)) : null); return; }
    var code = value.slice(4), option = el('select').selectedOptions[0];
    var agent = legacyAgents.filter(function (a) { return a.code === code; })[0];
    fill(option.dataset.saved ? await request('/' + encodeURIComponent(code)) : null, agent);
    await loadAgent();
  }
  function fill(profile, agent) {
    setMode(agent || null);
    selected = profile; preview = null; el('apply').disabled = true; clearKey();
    el('preview-summary').textContent = ''; el('preview-result').textContent = ''; el('template').textContent = '';
    el('form').reset(); el('vertex-identity').textContent = ''; showAuth();
    rememberName(field('upstream'), null, null); showSavedName(field('upstream'), el('saved-name'));
    el('extra-models').replaceChildren();
    keyChoices(profile || {});
    if (adding) {
      if (profile) profile.draft.models.forEach(function (m, i) { addModel(m, ((profile.applied && profile.applied.models) || [])[i]); });
      else addModel();
      if (profile) status(profile); else el('status').textContent = 'Chưa thêm tuyến nào cho ' + adding.name + '.';
      dirty = false; return;
    }
    if (profile) {
      var p = profile.draft;
      ['code','name','user_mode','reporting_start_date','secret_ref','quota_response_mode'].forEach(function (key) { field(key).value = p[key] === null ? '' : p[key]; });
      field('active').checked = p.active;
      field('auth_type').value = p.auth_type || 'api_key'; showAuth();
      if (p.auth_type === 'vertex_sa') { field('vertex_project').value = p.vertex_project; field('vertex_location').value = p.vertex_location; }
      el('vertex-identity').textContent = identities[p.secret_ref] || '';
      field('upstream').value = p.models[0].upstream;
      var live = (profile.applied && profile.applied.models) || [];
      rememberName(field('upstream'), p.models[0], live[0]); showSavedName(field('upstream'), el('saved-name'));
      p.models.slice(1).forEach(function (m, i) { addModel(m, live[i + 1]); });
      field('budget_mode').value = p.budget.mode; field('budget_usd').value = p.budget.usd === undefined ? '' : p.budget.usd;
    }
    field('code').disabled = !!profile;
    ['user_mode','reporting_start_date'].forEach(function (key) { field(key).disabled = !!(profile && profile.applied_revision); });
    if (profile) status(profile); else el('status').textContent = 'Agent mới: chưa lưu, chưa áp dụng, chưa có traffic.';
    dirty = false;  // last: addModel() above rebuilt the extra models from the saved draft
  }
  async function reload() {
    var list = await request('');
    var select = el('select'); select.replaceChildren(new Option('Agent mới', ''));
    var added = {};
    legacyAgents = list.legacy;
    list.profiles.forEach(function (p) {
      if (p.draft.mode === 'add_routes') added[p.code] = p.draft.models.length;
      else select.add(new Option(p.draft.name + ' (' + p.code + ')', p.code));
    });
    var group = document.createElement('optgroup'); group.label = 'Thêm tuyến cho agent có sẵn';
    list.legacy.forEach(function (a) {
      var option = new Option(a.name + ' (' + a.code + ')' + (added[a.code] ? ' · đã thêm ' + added[a.code] : ''), 'add:' + a.code);
      if (a.code in added) option.dataset.saved = '1';
      group.appendChild(option);
    });
    if (list.legacy.length) select.appendChild(group);
    el('legacy').textContent = list.legacy.length ? 'Agent cấu hình sẵn: chọn trong ô Hồ sơ để thêm tuyến; tuyến đang chạy không bị sửa.' : '';
    if (adding) await choose('add:' + adding.code);
    else if (selected) await choose(selected.code);
  }
  function requireProfile() { if (!selected) throw new Error('Bấm "4. Lưu thành bản nháp & xem lại" để lưu hồ sơ trước.'); return '/' + encodeURIComponent(selected.code); }
  function operationBody(extra) {
    requireProfile();
    return Object.assign({ expected_revision: selected.revision, idempotency_key: global.crypto.randomUUID() }, extra || {});
  }
  function outcome(operation) {
    var reason = (operation.result || {}).reason;
    if (operation.status === 'applied') return ['✅ Đã áp dụng. Bước tiếp: ' +
      (adding ? 'cho phép model trên key bên dưới.' : 'sinh Virtual key.'), 'ok'];
    if (operation.status === 'verified') return ['✅ Kết nối Gateway đạt.', 'ok'];
    if (operation.status === 'failed' || operation.status === 'recovery-required') {
      return ['❌ Thao tác lỗi' + (reason ? ': ' + reason : ', xem khung "Trạng thái thao tác".'), 'error'];
    }
    return ['Trạng thái: ' + operation.status];
  }
  async function monitor(id) {
    var operation = await request('/operations/' + encodeURIComponent(id));
    status(operation);
    if (operation.status === 'queued' || operation.status === 'running' || operation.status === 'pending') {
      message(operation.kind === 'apply' ? '⏳ Đang áp dụng, Gateway đang được tạo lại. Đừng tải lại trang.'
                                         : '⏳ Đang chờ kết quả kiểm tra…', 'busy');
      poll = global.setTimeout(function () { monitor(id).catch(function (e) { message(e.message, true); }); }, 2000);
    } else {
      var done = outcome(operation);
      await reload(); message(done[0], done[1]);  // after reload: its own notices must not cover the result
    }
  }
  async function open(value) {
    logout(); credential = value; credentialOrigin = new URL(base()).origin;
    await reload(); el('workspace').hidden = false; message('Đã mở quản trị: ' + credentialOrigin);
    await loadCatalog();
  }
  var session = global.TokenLedgerAPI && global.TokenLedgerAPI.phien && global.TokenLedgerAPI.phien();
  if (session) {
    open(session.token).catch(function (error) { message(error.message, true); });
  }
  el('provider').addEventListener('change', renderModels);
  bind('reload', 'click', reload);
  bind('select', 'change', async function () { clearTimeout(poll); await choose(el('select').value); });
  // The provider filter and the new-key box sit inside the form but are not part of the draft.
  var NOT_DRAFT = ['connection-provider', 'connection-provider-key', 'connection-vertex-file'];
  el('form').addEventListener('input', function (e) {
    if (NOT_DRAFT.indexOf(e.target.id) >= 0) return;
    invalidate();
  });
  async function save() {
    var p = input();
    el('extra-models').querySelectorAll('.connection-extra-model').forEach(function (group) {
      p.models.push(readModel(group));
    });
    selected = await request('', { profile: p, expected_revision: selected ? selected.revision : 0 });
    dirty = false;
    await reload();
  }
  // Fields an admin can change, compared against the applied profile. `code` never changes
  // once saved. A draft key missing from both lists fails browser_check.py (case 4.8).
  var SUMMARY_FIELDS = [['auth_type', 'Kiểu xác thực'], ['vertex_project', 'Project'], ['vertex_location', 'Location'], ['name', 'Tên'], ['active', 'Đang hoạt động'], ['user_mode', 'Người dùng'],
    ['reporting_start_date', 'Ngày bắt đầu báo cáo'], ['secret_ref', 'Tham chiếu khoá'], ['models', 'Model'],
    ['quota_response_mode', 'Khi hết hạn mức'], ['budget', 'Ngân sách']];
  var SUMMARY_IGNORED = ['code'];
  root.dataset.summaryFields = SUMMARY_FIELDS.map(function (f) { return f[0]; }).concat(SUMMARY_IGNORED).join(',');
  function shown(key, value) {
    if (key === 'auth_type') return value || 'api_key';
    if (value === undefined || value === null) return '(trống)';
    if (key === 'models') return value.map(function (m) {
      return (m.alias === m.upstream ? m.upstream : m.alias + ' → ' + m.upstream) + (m.secret_ref ? ' [' + (m.auth_type || 'api_key') + ' …' + m.secret_ref.slice(-4) + ']' : '');
    }).join(', ');
    if (key === 'budget') return value.mode === 'unlimited' ? 'Không giới hạn' : value.usd + ' USD';
    if (key === 'active') return value ? 'có' : 'không';
    return String(value);
  }
  function changeSummary(draft, applied) {
    var outside = 'Thay đổi ngoài UI (sửa tay file cấu hình, agent khác) không nằm ở đây: xem bằng nút "So sánh với bản trước đó".';
    if (!applied) return ['Chưa áp dụng lần nào — toàn bộ cấu hình bên dưới là mới.', outside];
    var lines = SUMMARY_FIELDS.filter(function (f) {
      return JSON.stringify(draft[f[0]]) !== JSON.stringify(applied[f[0]]);
    }).map(function (f) { return f[1] + ': ' + shown(f[0], applied[f[0]]) + ' → ' + shown(f[0], draft[f[0]]); });
    if (!lines.length) return ['Không có thay đổi so với bản đang chạy.', outside];
    var names = (draft.models || []).map(function (m) { return m.alias; });
    (applied.models || []).forEach(function (m) {
      // A name still served by a `provider/*` route of the new profile is not lost.
      if (!allows(names, m.alias)) lines.push('Gỡ: ' + m.alias + ' — ứng dụng còn gửi tên này sẽ bị lỗi.');
    });
    return ['Thay đổi so với bản đang chạy:'].concat(lines, [outside]);
  }
  function addedSummary(draft, applied) {
    var before = {}, lines = [];
    ((applied && applied.models) || []).forEach(function (m) { before[m.alias] = m; });
    draft.models.forEach(function (m) {
      var old = before[m.alias]; delete before[m.alias];
      if (!old) lines.push('Thêm: ' + shown('models', [m]));
      else if (JSON.stringify(old) !== JSON.stringify(m)) lines.push('Sửa: ' + shown('models', [old]) + ' → ' + shown('models', [m]));
    });
    Object.keys(before).forEach(function (name) { lines.push('Gỡ: ' + name + ' — ứng dụng còn gửi tên này sẽ bị lỗi.'); });
    if (!lines.length) lines.push('Không có thay đổi so với bản đang chạy.');
    return lines.concat(['Áp dụng sẽ ghi docker/gateway/config.gateway.yaml và tạo lại Gateway trong lúc agent đang chạy.']);
  }
  // Only the routes added here: the full file also holds other agents' routes.
  function addedRoutes(result) {
    var owned = result.ownership || [];
    return { added_routes: ((result.routes && result.routes.model_list) || []).filter(function (r) {
      return owned.indexOf(r.model_info && r.model_info.id) >= 0 && r.litellm_params.tags.indexOf(adding.code) >= 0;
    }) };
  }
  // One flow for the button and for Enter in the form: save only unsaved edits, then preview
  // exactly that draft. A failed save stops here and leaves Apply disabled.
  async function saveThenPreview() {
    preview = null; el('apply').disabled = true;
    el('preview-summary').textContent = ''; el('preview-result').textContent = '';
    if (!el('form').reportValidity()) throw new Error('Kiểm lại các ô còn thiếu hoặc sai trong form.');
    var saved = '';
    if (dirty || !selected) { await save(); saved = 'Đã lưu bản nháp (revision ' + selected.revision + '). '; }
    preview = await request(requireProfile() + '/preview', { expected_revision: selected.revision });
    el('preview-summary').textContent = (adding ? addedSummary : changeSummary)(preview.profile || {}, selected.applied).join('\n');
    el('preview-result').textContent = JSON.stringify(adding ? addedRoutes(preview) : preview, null, 2); el('apply').disabled = false;
    if (adding) { message(saved + 'Xem trước xong. Bấm "5. Áp dụng" để đưa lên Gateway.', 'ok'); return; }
    var open = (preview.changes && preview.changes.untagged_routes) || [];
    message(saved + (open.length ? '⚠️ Key của agent (models "*") cũng gọi được tuyến không tag: ' + open.join(', ') + ' — tiền sẽ tính vào khoá của tuyến đó.'
                                 : 'Xem trước xong; không có tuyến không tag.'));
  }
  // "4. Lưu thành bản nháp & xem lại" is the form's submit button: a form without one ignores Enter, so the
  // button and Enter both arrive here. bind() can only disable the form, so guard the button.
  bind('form', 'submit', async function () {
    el('preview').disabled = true;
    try { await saveThenPreview(); } finally { el('preview').disabled = false; }
  });
  field('auth_type').addEventListener('change', switchAuth);
  bind('vertex-file', 'change', async function () {
    var picked = el('vertex-file').files[0]; el('vertex-file').value = '';
    await uploadKey(picked);
  });
  ['dragover','dragleave'].forEach(function (name) {
    el('vertex-drop').addEventListener(name, function (e) { e.preventDefault(); el('vertex-drop').classList.toggle('is-over', name === 'dragover'); });
  });
  bind('vertex-drop', 'drop', async function (e) {
    el('vertex-drop').classList.remove('is-over');
    if (e.dataTransfer.files.length !== 1) throw new Error('Thả đúng một file key.');
    await uploadKey(e.dataTransfer.files[0]);
  });
  field('upstream').addEventListener('input', function () { showSavedName(field('upstream'), el('saved-name')); });
  bind('add-model','click',async function () { addModel(); invalidate(); });
  bind('import-secret','click',async function () {
    var value = el('provider-key').value; el('provider-key').value = '';
    var result = await request('/secrets', { value: value }); field('secret_ref').value = result.secret_ref;
    invalidate();
    message('Đã lưu secret vào tham chiếu; bấm "4. Lưu thành bản nháp & xem lại" để lưu và xem trước.', 'ok');
  });
  bind('apply','click',async function () {
    if (!preview) throw new Error('Bấm "4. Lưu thành bản nháp & xem lại" trước khi áp dụng.');
    var result = await request(requireProfile() + '/apply', operationBody({ preview_hash: preview.preview_hash }));
    preview = null; await monitor(result.operation.id);
  });
  bind('issue','click',async function () {
    clearKey(); var result = await request(requireProfile() + '/keys', operationBody({ budget: budget() }));
    el('issued-key').value = result.key; el('issued-key').type = 'password'; el('key-once').hidden = false;
    message('Đã cấp key. Nếu phản hồi bị mất, tải lại trạng thái và thu hồi key trước khi cấp thay thế.', 'ok');
    selected = await request(requireProfile()); keyChoices(selected); status(selected);
  });
  bind('revoke','click',async function () {
    requireProfile(); selected = await request(requireProfile());
    var aliases = selected.keys.filter(function (k) { return k.status === 'active'; }).map(function (k) { return k.key_alias; });
    if (!aliases.length) throw new Error('Không có key nào đang hoạt động.');
    if (!global.confirm('Thu hồi ' + aliases.length + ' key: ' + aliases.join(', ') + '? Agent dùng các key này sẽ ngừng chạy, không hoàn tác được.')) return;
    await request(requireProfile() + '/revoke', operationBody({ key_aliases: aliases })); clearKey(); await reload();
    message('Đã thu hồi các key; giữ lịch sử. Key ngoài quản lý cần kiểm riêng.', 'ok');
  });
  bind('revoke-one','click',async function () {
    var alias = el('key-select').value; if (!alias) throw new Error('Chọn key trước.');
    if (!global.confirm('Thu hồi key ' + alias + '? Agent dùng key này sẽ ngừng chạy, không hoàn tác được.')) return;
    await request(requireProfile() + '/revoke',operationBody({ key_aliases:[alias] })); clearKey(); await reload();
    message('Đã thu hồi key ' + alias + '; giữ lịch sử.', 'ok');
  });
  bind('budget','click',async function () {
    var alias = el('key-select').value; if (!alias) throw new Error('Chọn key trước.');
    await request(requireProfile() + '/budget',operationBody({ key_alias:alias,budget:budget() })); await reload(); message('Đã cập nhật hạn mức của key.', 'ok');
  });
  bind('reconcile','click',async function () {
    drift = await request(requireProfile() + '/reconcile',{ expected_revision:selected.revision });
    el('preview-summary').textContent = ''; el('preview-result').textContent = JSON.stringify(drift,null,2); el('accept-drift').disabled = false;
  });
  bind('accept-drift','click',async function () {
    if (!drift) throw new Error('Bấm "So sánh với bản trước đó" trước.');
    await request(requireProfile() + '/reconcile',{ expected_revision:selected.revision,accept_hash:drift.review_hash });
    drift = null; el('accept-drift').disabled = true; preview = null; el('apply').disabled = true;
    message('Đã chấp nhận bản đã xem. Bấm "4. Lưu thành bản nháp & xem lại" để xem bản mới trước khi áp dụng.', 'ok');
  });
  // Copy the result box. navigator.clipboard needs https or localhost; the server may be plain http.
  el('copy-result').addEventListener('click', async function (e) {
    var button = e.currentTarget, text = el('preview-result').textContent;
    try {
      if (global.navigator.clipboard && global.isSecureContext) await global.navigator.clipboard.writeText(text);
      else {
        var area = document.createElement('textarea');
        area.value = text; area.style.position = 'fixed'; area.style.opacity = '0';
        document.body.appendChild(area); area.select();
        var copied = document.execCommand('copy');
        document.body.removeChild(area);
        if (!copied) throw new Error('copy failed');
      }
      button.classList.add('copied'); button.title = 'Đã sao chép';
    } catch (error) { button.title = 'Không sao chép được, hãy bôi đen và Ctrl+C'; }
    global.setTimeout(function () { button.classList.remove('copied'); button.title = 'Sao chép'; }, 1500);
  });
  bind('recover','click',async function () {
    message('⏳ Đang phục hồi, Gateway đang được tạo lại (1–2 phút). Đừng tải lại trang.', 'busy');
    var operation = await request(requireProfile() + '/recover',operationBody());
    status(operation); await reload(); message('✅ Đã phục hồi thao tác bị lỗi.', 'ok');
  });
  ['host','docker'].forEach(function (context) { bind('template-' + context,'click',async function () {
    var result = await request(requireProfile() + '/template', { context: context }); el('template').textContent = result.text;
  }); });
  bind('show-key','click',async function () { el('issued-key').type = el('issued-key').type === 'password' ? 'text' : 'password'; });
  bind('clear-key','click',async function () { clearKey(); });
  bind('test','submit',async function () {
    var value = el('test').elements.virtual_key.value; el('test').elements.virtual_key.value = '';
    var body = { virtual_key: value, accept_cost: el('test').elements.accept_cost.checked };
    var testModel = el('test').elements.test_model.value.trim();
    if (testModel) body.test_model = testModel;
    var result = await request(requireProfile() + '/verify',operationBody(body));
    status(result); if (result.id) await monitor(result.id);
  });
  bind('external-test','submit',async function () {
    var result = await request(requireProfile() + '/external-verify',operationBody({ request_id:el('external-test').elements.request_id.value }));
    status(result); message('Đã đối chiếu log. Thiếu bằng chứng nguồn request hoặc route thì kết quả chưa xác minh.');
  });
  global.addEventListener('pagehide', logout);
})(window);
