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
    'Deployment recovery is required': 'Lần áp dụng trước bị lỗi. Bấm "Phục hồi thao tác bị lỗi" trước.'
  };
  var credential = '', credentialOrigin = '', selected = null, preview = null, poll = null, drift = null;
  // Form has edits not yet saved as a draft revision. Code that writes a form field
  // (import-secret, add/remove model) must set it too: programmatic writes fire no `input`.
  var dirty = false;
  var root = document.getElementById('gateway-connections');
  if (!root) return;
  function el(id) { return document.getElementById('connection-' + id); }
  // The box is sticky (see CSS) so it stays visible while the page scrolls: never scroll for it.
  function message(text, isError) {
    var box = el('message');
    box.textContent = /drift/.test(text) ? text + ' — Bấm "So sánh với bản trước đó" để xem và chấp nhận.' : text;
    box.classList.toggle('is-error', !!isError);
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
      lines.push(record.draft.name + ' (' + record.code + ')');
      lines.push('Bản nháp: ' + record.revision + ' · Đã áp dụng: ' + (record.applied_revision || 'Chưa áp dụng'));
      (record.keys || []).forEach(function (key) {
        lines.push('Key: ' + key.key_alias + ' · ' + key.status + ' · Hạn mức: ' +
          (key.budget.mode === 'unlimited' ? 'Không giới hạn' : key.budget.usd + ' USD'));
      });
      if (!(record.keys || []).length) lines.push('Chưa cấp Virtual Key.');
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
    credential = ''; credentialOrigin = ''; selected = null; preview = null; drift = null;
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
    ['secret_ref','alias','upstream','vertex_project'].forEach(function (name) { field(name).value = ''; });
    field('vertex_location').value = 'global';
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
    message('Đã lưu file key; bấm "4. Lưu thành bản nháp & xem lại" để lưu và xem trước.');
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
  // Empty = no Gateway-side limit (null); the provider's own API quota still applies.
  function limit(name) {
    var raw = field(name).value.trim();
    return raw ? Number(raw) : null;
  }
  function input() {
    var p = { code: field('code').value, name: field('name').value,
      user_mode: field('user_mode').value, reporting_start_date: field('reporting_start_date').value,
      active: field('active').checked, secret_ref: field('secret_ref').value,
      models: [{ alias: field('alias').value, upstream: field('upstream').value }],
      rpm: limit('rpm'), tpm: limit('tpm'), budget: budget(),
      quota_response_mode: field('quota_response_mode').value };
    // API key is the absence of auth_type, so older profiles compare equal.
    var auth = field('auth_type').value;
    if (auth !== 'api_key') p.auth_type = auth;
    if (auth === 'vertex_sa') { p.vertex_project = field('vertex_project').value; p.vertex_location = field('vertex_location').value || 'global'; }
    return p;
  }
  var modelLists = 0;
  function addModel(model) {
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
    var alias = add('Model alias bổ sung', input(), 'alias'), upstream = add('Model provider bổ sung', input(), 'upstream');
    var list = document.createElement('datalist'); list.id = 'connection-model-options-' + (++modelLists);
    group.appendChild(list); upstream.setAttribute('list', list.id); alias.required = upstream.required = true;
    var auth = add('Kiểu xác thực của model này', document.createElement('select'), 'auth_type');
    [['', 'Như model đầu'], ['api_key', 'API key'], ['vertex_express', 'Vertex express (API key)'], ['vertex_sa', 'Vertex service account (file)']]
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
      group.showAuth(); invalidate();
    });
    store.addEventListener('click', async function () {
      var value = secret.value; secret.value = ''; store.disabled = true;
      try { ref.value = (await request('/secrets', { value: value })).secret_ref; invalidate(); message('Đã lưu secret cho model này.'); }
      catch (error) { message(error.message, true); }
      finally { store.disabled = false; }
    });
    file.addEventListener('change', async function () {
      var picked = file.files[0]; file.value = '';
      try {
        await uploadKey(picked, function (result, who) { ref.value = result.secret_ref; project.value = result.project_id; identity.textContent = who; });
      } catch (error) { message(error.message, true); }
    });
    var remove = button('Bỏ model');
    remove.addEventListener('click',function () { group.remove(); invalidate(); });
    group.appendChild(remove); el('extra-models').appendChild(group);
    var m = model || {};
    alias.value = m.alias || ''; upstream.value = m.upstream || '';
    auth.value = m.secret_ref ? m.auth_type || 'api_key' : '';
    ref.value = m.secret_ref || ''; project.value = m.vertex_project || ''; location.value = m.vertex_location || 'global';
    identity.textContent = identities[m.secret_ref] || '';
    group.showAuth();
  }
  function readModel(group) {
    function value(name) { return group.querySelector('[data-model-field=' + name + ']').value; }
    var m = { alias: value('alias'), upstream: value('upstream') }, auth = value('auth_type');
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
  function fill(profile) {
    selected = profile; preview = null; el('apply').disabled = true; clearKey();
    el('preview-summary').textContent = ''; el('preview-result').textContent = ''; el('template').textContent = '';
    el('form').reset(); el('vertex-identity').textContent = ''; showAuth();
    el('extra-models').replaceChildren();
    keyChoices(profile || {});
    if (profile) {
      var p = profile.draft;
      ['code','name','user_mode','reporting_start_date','secret_ref','rpm','tpm','quota_response_mode'].forEach(function (key) { field(key).value = p[key] === null ? '' : p[key]; });
      field('active').checked = p.active;
      field('auth_type').value = p.auth_type || 'api_key'; showAuth();
      if (p.auth_type === 'vertex_sa') { field('vertex_project').value = p.vertex_project; field('vertex_location').value = p.vertex_location; }
      el('vertex-identity').textContent = identities[p.secret_ref] || '';
      field('alias').value = p.models[0].alias; field('upstream').value = p.models[0].upstream;
      p.models.slice(1).forEach(addModel);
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
    list.profiles.forEach(function (p) { select.add(new Option(p.draft.name + ' (' + p.code + ')', p.code)); });
    el('legacy').textContent = 'Agent legacy chỉ xem: ' + list.legacy.map(function (p) { return p.name; }).join(', ');
    if (selected) { select.value = selected.code; fill(await request('/' + encodeURIComponent(selected.code))); }
  }
  function requireProfile() { if (!selected) throw new Error('Bấm "4. Lưu thành bản nháp & xem lại" để lưu hồ sơ trước.'); return '/' + encodeURIComponent(selected.code); }
  function operationBody(extra) {
    requireProfile();
    return Object.assign({ expected_revision: selected.revision, idempotency_key: global.crypto.randomUUID() }, extra || {});
  }
  async function monitor(id) {
    var operation = await request('/operations/' + encodeURIComponent(id));
    status(operation);
    if (operation.status === 'queued' || operation.status === 'running' || operation.status === 'pending') {
      poll = global.setTimeout(function () { monitor(id).catch(function (e) { message(e.message, true); }); }, 2000);
    } else { message('Trạng thái: ' + operation.status); await reload(); }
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
  bind('select', 'change', async function () { clearTimeout(poll); fill(el('select').value ? await request('/' + encodeURIComponent(el('select').value)) : null); });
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
    ['rpm', 'RPM'], ['tpm', 'TPM'], ['quota_response_mode', 'Khi hết hạn mức'], ['budget', 'Ngân sách']];
  var SUMMARY_IGNORED = ['code'];
  root.dataset.summaryFields = SUMMARY_FIELDS.map(function (f) { return f[0]; }).concat(SUMMARY_IGNORED).join(',');
  function shown(key, value) {
    if (key === 'auth_type') return value || 'api_key';
    if ((key === 'rpm' || key === 'tpm') && value === null) return 'Không giới hạn';
    if (value === undefined || value === null) return '(trống)';
    if (key === 'models') return value.map(function (m) {
      return m.alias + ' → ' + m.upstream + (m.secret_ref ? ' [' + (m.auth_type || 'api_key') + ' …' + m.secret_ref.slice(-4) + ']' : '');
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
    return ['Thay đổi so với bản đang chạy:'].concat(lines, [outside]);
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
    el('preview-summary').textContent = changeSummary(preview.profile || {}, selected.applied).join('\n');
    el('preview-result').textContent = JSON.stringify(preview, null, 2); el('apply').disabled = false;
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
  bind('add-model','click',async function () { addModel(); invalidate(); });
  bind('import-secret','click',async function () {
    var value = el('provider-key').value; el('provider-key').value = '';
    var result = await request('/secrets', { value: value }); field('secret_ref').value = result.secret_ref;
    invalidate();
    message('Đã lưu secret vào tham chiếu; bấm "4. Lưu thành bản nháp & xem lại" để lưu và xem trước.');
  });
  bind('apply','click',async function () {
    if (!preview) throw new Error('Bấm "4. Lưu thành bản nháp & xem lại" trước khi áp dụng.');
    var result = await request(requireProfile() + '/apply', operationBody({ preview_hash: preview.preview_hash }));
    preview = null; await monitor(result.operation.id);
  });
  bind('issue','click',async function () {
    clearKey(); var result = await request(requireProfile() + '/keys', operationBody({ budget: budget() }));
    el('issued-key').value = result.key; el('issued-key').type = 'password'; el('key-once').hidden = false;
    message('Đã cấp key. Nếu phản hồi bị mất, tải lại trạng thái và thu hồi key trước khi cấp thay thế.');
    selected = await request(requireProfile()); keyChoices(selected); status(selected);
  });
  bind('revoke','click',async function () {
    requireProfile(); selected = await request(requireProfile());
    var aliases = selected.keys.filter(function (k) { return k.status === 'active'; }).map(function (k) { return k.key_alias; });
    if (!aliases.length) throw new Error('Không có key nào đang hoạt động.');
    if (!global.confirm('Thu hồi ' + aliases.length + ' key: ' + aliases.join(', ') + '? Agent dùng các key này sẽ ngừng chạy, không hoàn tác được.')) return;
    await request(requireProfile() + '/revoke', operationBody({ key_aliases: aliases })); clearKey(); await reload();
    message('Đã thu hồi các key; giữ lịch sử. Key ngoài quản lý cần kiểm riêng.');
  });
  bind('revoke-one','click',async function () {
    var alias = el('key-select').value; if (!alias) throw new Error('Chọn key trước.');
    if (!global.confirm('Thu hồi key ' + alias + '? Agent dùng key này sẽ ngừng chạy, không hoàn tác được.')) return;
    await request(requireProfile() + '/revoke',operationBody({ key_aliases:[alias] })); clearKey(); await reload();
    message('Đã thu hồi key ' + alias + '; giữ lịch sử.');
  });
  bind('budget','click',async function () {
    var alias = el('key-select').value; if (!alias) throw new Error('Chọn key trước.');
    await request(requireProfile() + '/budget',operationBody({ key_alias:alias,budget:budget() })); await reload(); message('Đã cập nhật hạn mức của key.');
  });
  bind('reconcile','click',async function () {
    drift = await request(requireProfile() + '/reconcile',{ expected_revision:selected.revision });
    el('preview-summary').textContent = ''; el('preview-result').textContent = JSON.stringify(drift,null,2); el('accept-drift').disabled = false;
  });
  bind('accept-drift','click',async function () {
    if (!drift) throw new Error('Bấm "So sánh với bản trước đó" trước.');
    await request(requireProfile() + '/reconcile',{ expected_revision:selected.revision,accept_hash:drift.review_hash });
    drift = null; el('accept-drift').disabled = true; preview = null; el('apply').disabled = true;
    message('Đã chấp nhận bản đã xem. Bấm "4. Lưu thành bản nháp & xem lại" để xem bản mới trước khi áp dụng.');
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
    var operation = await request(requireProfile() + '/recover',operationBody());
    status(operation); await reload();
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
