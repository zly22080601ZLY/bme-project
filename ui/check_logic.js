/* 照护者确认（v2，ADR-0008）的纯逻辑验证：用最小假 DOM 跑 ui/interaction.js。
 * 只验证逻辑分支，不验证浏览器渲染。
 *
 * 运行方式：**人工运行**（CI 流水线没有 node，不自动跑本脚本）。
 *
 *     node ui/check_logic.js
 *
 * 验证：两次确认互相独立、基线三选一权重、导出 schema = adlight.caregiver-input/2。
 */
const fs = require("fs");
const path = require("path");

const root = path.resolve(__dirname, "..");
const code = fs.readFileSync(path.join(root, "ui", "interaction.js"), "utf8");
const PLAN = JSON.parse(fs.readFileSync(path.join(root, "ui", "sample_plan.json"), "utf8"));

function run() {
  const store = new Map();
  const listeners = {};
  const el = (id) => {
    if (!store.has(id)) {
      store.set(id, {
        value: "",
        textContent: "",
        innerHTML: "",
        disabled: false,
        addEventListener(ev, fn) {
          (listeners[id] = listeners[id] || {})[ev] = fn;
        },
      });
    }
    return store.get(id);
  };
  const document = {
    getElementById: el,
    createElement: () => ({ click() {}, style: {} }),
    body: { appendChild() {}, removeChild() {} },
  };
  const localStorage = { getItem: () => null, setItem() {}, removeItem() {} };
  const window = { __PLAN__: PLAN };
  const Blob = class {};
  const URL = { createObjectURL: () => "blob:", revokeObjectURL() {} };

  const fn = new Function("window", "document", "localStorage", "Blob", "URL", code);
  fn(window, document, localStorage, Blob, URL);
  return { el, listeners, window };
}

let fail = 0;
function expect(cond, msg) {
  console.log((cond ? "  v " : "  x ") + msg);
  if (!cond) fail++;
}

const h1 = run();
expect(h1.window.__CAREGIVER__.plan_confirmation.accepted === null, "初始：尚未确认");
h1.listeners.planAccept.click();
expect(h1.window.__CAREGIVER__.plan_confirmation.accepted === true, "点「执行」→ accepted = true");
expect(String(h1.el("confirmState").textContent).indexOf("执行") >= 0, "状态文案显示「已确认：执行」");

const h2 = run();
h2.el("planReason").value = "今天要出门";
h2.listeners.planDecline.click();
expect(h2.window.__CAREGIVER__.plan_confirmation.accepted === false, "点「不执行」→ accepted = false");
expect(h2.window.__CAREGIVER__.plan_confirmation.reason === "今天要出门", "不执行原因保存为自由文本");

const h3 = run();
h3.el("wSleep").value = "0.5";
h3.listeners.wSleep.change();
expect(h3.window.__CAREGIVER__.baseline_choice.weights.sleep === 0.5, "睡眠选「降权」→ 0.5");
h3.el("wThermal").value = "0";
h3.listeners.wThermal.change();
expect(h3.window.__CAREGIVER__.baseline_choice.weights.thermal === 0, "皮温选「不纳入」→ 0");
expect(h3.window.__CAREGIVER__.plan_confirmation.accepted === null, "改基线权重不影响方案确认（互相独立）");

const h4 = run();
h4.listeners.planAccept.click();
const rec = h4.window.__buildCaregiverRecord();
expect(rec.schema === "adlight.caregiver-input/2", "导出 schema = adlight.caregiver-input/2");
expect(rec.plan_confirmation.accepted === true, "导出包含 plan_confirmation.accepted");
expect(rec.baseline_choice.weights.sleep === 1 && rec.baseline_choice.weights.thermal === 1,
  "默认权重全 1（不操作 = 全纳入）");
expect(!("patient_state" in rec) && !("medication" in rec) && !("manual_command" in rec),
  "导出不再含 patient_state / medication / manual_command");

console.log(fail ? `\nFAIL ${fail}` : "\nALL PASS");
process.exit(fail ? 1 : 0);
