/* Phiên admin trong api.js là cách vào DUY NHẤT: tự hết hạn, không sang backend khác. */
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "..", "web", "js", "api.js"), "utf8");
const storage = () => { const d = new Map(); return {
  getItem: (k) => d.has(k) ? d.get(k) : null, setItem: (k, v) => d.set(k, String(v)), removeItem: (k) => d.delete(k) }; };

function api(reply, shared = { sessionStorage: storage(), localStorage: storage() }, search = "") {
  const calls = [];
  const window = { location: { protocol: "http:", search }, ...shared };
  const fetch = async (url, options) => { calls.push({ url, options }); return reply; };
  vm.runInNewContext(source, { window, fetch, URLSearchParams, Date, JSON, Promise, console });
  return { api: window.TokenLedgerAPI, calls, shared };
}
const ok = (expires_at) => ({ ok: true, status: 200, json: async () => ({ token: "phien-1", username: "admin", expires_at }) });
const soon = () => Date.now() / 1000 + 60;

test("đăng nhập thì có phiên, đăng xuất thì hết", async () => {
  const t = api(ok(soon()));
  assert.equal(t.api.khoa(), "");
  assert.equal((await t.api.dangNhap("admin", "mk")).ok, true);
  assert.equal(t.api.khoa(), "phien-1");
  assert.ok(!t.calls[0].url.includes("mk"), "mật khẩu không được nằm trong URL");
  assert.equal(api(null, t.shared, "?api=http://host-la:8000").api.khoa(), "", "phiên không được sang backend khác");
  await t.api.dangXuat();
  assert.equal(t.calls[1].options.headers.Authorization, "Bearer phien-1");
  assert.equal(t.api.khoa(), "");
});

test("phiên hết hạn hoặc đăng nhập hỏng thì không có phiên", async () => {
  const old = api(ok(Date.now() / 1000 - 1));
  await old.api.dangNhap("admin", "mk");
  assert.equal(old.api.phien(), null);
  const bad = api({ ok: false, status: 401, json: async () => ({ detail: "Wrong" }) });
  const r = await bad.api.dangNhap("admin", "sai");
  assert.equal(r.status, 401);
  assert.equal(bad.api.phien(), null);
});

test("khoá đọc lưu từ bản cũ bị xoá và không mở được dashboard", () => {
  const removed = [];
  const localStorage = { "tokenledger.key:": "khoa-cu", "agent-dash-theme": "dark" };
  Object.defineProperty(localStorage, "removeItem", { value: (k) => { removed.push(k); } });
  Object.defineProperty(localStorage, "getItem", { value: (k) => localStorage[k] || null });
  assert.equal(api(null, { sessionStorage: storage(), localStorage }).api.khoa(), "");
  assert.deepEqual(removed, ["tokenledger.key:"]);
});

test("giao diện không còn ô nhập khoá truy cập nào", () => {
  const html = fs.readFileSync(path.join(__dirname, "..", "web", "index.html"), "utf8");
  for (const old of ['id="key-input"', 'id="connection-login"', 'name="credential"']) assert.ok(!html.includes(old), old);
  assert.match(html, /<form id="admin-login"/);
});
