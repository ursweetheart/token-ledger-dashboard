"use strict";
/* Hoá đơn Google có token và tiền nhưng KHÔNG có số lượt gọi. Từ 05/11/2026 bốn agent chưa
   qua Gateway chỉ còn hoá đơn, và trang từng ghi chúng là "Chưa dùng" dù chiếm 66% token. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");

const js = fs.readFileSync(path.join(__dirname, "..", "web", "js", "app.js"), "utf8");
const pick = (name) => {
  // Hàm một dòng trước, rồi mới tới hàm nhiều dòng đóng bằng "}" ở đầu dòng.
  const m = js.match(new RegExp("^function " + name + "\\(.*\\}\\r?$", "m"))
    || js.match(new RegExp("^function " + name + "\\([\\s\\S]*?\\n\\}", "m"));
  assert.ok(m, name + " phải tồn tại");
  return m[0];
};
const load = (names, last) => new Function(
  "var num=function(x){return Number(x)||0;}, fmt=String, cost=function(r){return r.cost||0;};"
  + names.map(pick).join("\n") + "; return " + last + ";")();

test("có token mà không có lượt gọi vẫn là đang dùng", () => {
  const inUse = load(["inUse"], "inUse");
  assert.equal(inUse({ r: 0, tokens: 22 }), true);
  assert.equal(inUse({ r: 3, tokens: 0 }), true);
  assert.equal(inUse({ r: 0, tokens: 0 }), false);
});

test("số lượt không đo được hiện gạch ngang, không hiện 0", () => {
  const reqText = load(["inUse", "reqText"], "reqText");
  assert.match(reqText({ r: 0, tokens: 22 }), />—</);
  assert.equal(reqText({ r: 0, tokens: 0 }), "0", "không dùng thật thì vẫn là 0");
  assert.equal(reqText({ r: 7, tokens: 22 }), "7");
});

test("chi phí mỗi lượt gọi chỉ tính những ngày agent có đo số lượt", () => {
  const costWithCalls = load(["pad2", "parseISO", "addDays", "toISO", "costWithCalls"], "costWithCalls");
  assert.equal(costWithCalls([
    { a: "A", day: "2026-04-01", r: 0, cost: 100 },  // trước khi có số lượt
    { a: "A", day: "2026-04-19", r: 0, cost: 4 },    // hoá đơn của lượt gọi ngày 20
    { a: "A", day: "2026-04-20", r: 5, cost: 0 },
    { a: "A", day: "2026-04-21", r: 0, cost: 2 },    // hoá đơn lệch ngày, vẫn trong khoảng
    { a: "A", day: "2026-04-22", r: 5, cost: 3 },
    { a: "A", day: "2026-12-01", r: 0, cost: 100 },  // chỉ còn hoá đơn
    { a: "B", day: "2026-04-21", r: 0, cost: 100 }   // chưa từng có số lượt
  ]), 9);
});

test("không màn hình nào còn tự coi 0 lượt gọi là không dùng", () => {
  for (const name of ["renderAgents", "renderOverview", "activeDeptCount", "agentActivityInsight",
    "agentCostOutliers"])
    assert.match(pick(name), /inUse/, name + " phải hỏi inUse()");
  assert.doesNotMatch(js, /u\.active=num\(u\.req\)>0;/);
});
