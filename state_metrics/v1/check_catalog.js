// Test the generated cards with a small DOM substitute. No browser or network needed.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { mountCatalog } = require("./catalog.js");

const html = fs.readFileSync(path.join(__dirname, "候选指标池.html"), "utf8");
const cards = [...html.matchAll(/<details class="card" id="item-([^"]+)" ([^>]+)>([\s\S]*?)<\/details>/g)]
  .map(([, id, attrs, body]) => ({
    id, textContent: body.replace(/<[^>]*>/g, ""),
    dataset: Object.fromEntries([...attrs.matchAll(/data-(\w+)="([^"]*)"/g)].map(m => [m[1], m[2]]))
  }));
assert.equal(cards.length, 45);
const inputs = [...html.matchAll(/<(?:input|select)\b[^>]* name="(\w+)"/g)]
  .map(m => ({name: m[1], value: ""}));
assert.equal(inputs.length, 6);
function listener() {
  return {addEventListener(event, callback) { this[event] = callback; }};
}
const tools = {...listener(), querySelectorAll: () => inputs};
const parts = {"#tools": tools, "#toggle": listener(), "#clear": listener(),
  "#empty": {}, "#catalog": {}, output: {}};
const root = {querySelector: key => parts[key], querySelectorAll: () => cards};
mountCatalog(root);

function filter(values, expected) {
  for (const input of inputs) input.value = values[input.name] || "";
  tools.input();
  const visible = cards.filter(row => !row.hidden).map(row => row.id);
  if (Array.isArray(expected)) assert.deepEqual(visible, expected);
  else assert.equal(visible.length, expected);
  assert.equal(parts.output.textContent, "显示 " + visible.length + " / 45 项");
  assert.equal(parts["#empty"].hidden, !!visible.length);
}
filter({}, 45);
filter({tier: "通用核心"}, ["M1","M2","M3","M4","M5","M6","E","B"]);
filter({tier: "任务特定", time: "在线"}, 19);
filter({tier: "异常诊断"}, 14);
filter({tier: "通用核心", task: "写作"}, 8);
filter({time: "预测"}, ["T21","T22"]);
filter({time: "离线"}, ["T11","T23","D13","D14"]);
filter({time: "影子"}, ["D12"]);
filter({q: "goal alignment"}, ["M3"]);
filter({q: "计划失效", tier: "通用核心"}, ["M5"]);
filter({q: "目标漂移", tier: "异常诊断"}, ["D03"]);
filter({q: "合理重规划", tier: "异常诊断"}, ["D04"]);
filter({task: "分析", q: "t17 容差", cost: "高", level: "迁移提案"}, ["T17"]);
filter({tier: "异常诊断", task: "软件", q: "交替"}, ["D06"]);
parts["#toggle"].click();
assert.deepEqual(cards.filter(r => r.open).map(r => r.id), ["D06"]);
parts["#toggle"].click();
assert.ok(cards.every(r => !r.open));
filter({q: "T12", task: "写作"}, []);
assert.ok(parts["#toggle"].disabled);
parts["#clear"].click();
assert.ok(cards.every(r => !r.hidden && !r.open));
assert.ok(inputs.every(r => !r.value));
console.log("通过　筛选、组合查询、展开、空结果与清除");
