/* Hai tab từng ra hai số phòng ban khác nhau: số đếm phải gộp cả nguồn theo tài khoản
   lẫn nhãn của agent, và không tính "Chưa quy được". */
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const js = fs.readFileSync(path.join(__dirname, "..", "web", "js", "app.js"), "utf8");
const source = "function num(x){return Number(x)||0;}\n" + js.match(/function inUse\(g\)\{.*\}/)[0]
  + "\n" + js.match(/function activeDeptCount\(rows\)\{[\s\S]*?\n\}/)[0];

test("đếm mỗi phòng ban có sử dụng đúng một lần, bỏ phần chưa quy được", () => {
  const depts = {
    ralli: [{ key: "PBH1", r: 5 }, { key: "Kế toán", r: 0 }, { key: "Chưa quy được", r: 9, laChuaQuyDuoc: true }],
    crm: [{ key: "PBH1", r: 2 }, { key: "Đơn vị CRM", r: 7 }, { key: "—", r: 1 }],
    sale: [{ key: "Đơn vị Sale", r: 0, tokens: 5 }]   // chỉ có hoá đơn: có token, không có số lượt
  };
  const count = new Function("groupAgg", "overviewDeptRows", source + "; return activeDeptCount;")(
    () => [{ key: "ralli" }, { key: "crm" }, { key: "sale" }], (agent) => depts[agent]);
  assert.equal(count([]), 3);
});
