/* bme-pro 照护者确认（v2，ADR-0008）：只做两次确认。
 *
 *   ① 今日方案：执行 / 不执行（+ 自由文本原因）
 *   ② 基线纳入：睡眠 / 皮温 / 活动 → 纳入(1) / 降权(0.5) / 不纳入(0)
 *
 * 设计边界：
 *   - 只在本机浏览器保存（localStorage），不上传任何数据
 *   - 不归因、不记录患者状态/用药/手动给光
 *   - 导出 adlight.caregiver-input/2：
 *       plan / plan_confirmation / normality_hints / baseline_choice
 */
(function () {
  "use strict";

  var P = window.__PLAN__ || null;
  if (!P) return;

  var $ = function (id) { return document.getElementById(id); };
  var plan = P.plan || {};
  var meta = P.meta || {};
  var SUBJECT = { pid: meta.pid || "NA", date: plan.date || meta.generated || "" };
  var KEY = "adlight:caregiver:" + SUBJECT.pid + ":" + SUBJECT.date;
  var STREAMS = ["sleep", "thermal", "activity"];
  var IDS = { sleep: "wSleep", thermal: "wThermal", activity: "wActivity" };

  var model = {
    plan_confirmation: { accepted: null, reason: null },
    baseline_choice: { weights: { sleep: 1, thermal: 1, activity: 1 } }
  };

  try {
    var raw = localStorage.getItem(KEY);
    if (raw) {
      var s = JSON.parse(raw);
      if (s && s.plan_confirmation) model.plan_confirmation = s.plan_confirmation;
      if (s && s.baseline_choice && s.baseline_choice.weights) {
        model.baseline_choice.weights = s.baseline_choice.weights;
      }
    }
  } catch (e) { /* 隐私模式 / 存储被禁 */ }

  function save() {
    try { localStorage.setItem(KEY, JSON.stringify(model)); } catch (e) { /* ignore */ }
  }

  function paint() {
    var st = $("confirmState");
    if (st) {
      var a = model.plan_confirmation.accepted;
      st.textContent = a === true ? "已确认：执行" : a === false ? "已确认：不执行" : "尚未确认";
    }
    if ($("planReason")) $("planReason").value = model.plan_confirmation.reason || "";
    STREAMS.forEach(function (k) {
      var el = $(IDS[k]);
      if (el) el.value = String(model.baseline_choice.weights[k]);
    });
    window.__CAREGIVER__ = model;
  }

  if ($("planAccept")) $("planAccept").addEventListener("click", function () {
    model.plan_confirmation = { accepted: true, reason: null };
    save(); paint();
  });

  if ($("planDecline")) $("planDecline").addEventListener("click", function () {
    var r = $("planReason");
    model.plan_confirmation = { accepted: false, reason: r ? (r.value || null) : null };
    save(); paint();
  });

  if ($("planReason")) $("planReason").addEventListener("input", function () {
    if (model.plan_confirmation.accepted === false) {
      model.plan_confirmation.reason = this.value || null;
      save();
    }
  });

  STREAMS.forEach(function (k) {
    var el = $(IDS[k]);
    if (!el) return;
    el.addEventListener("change", function () {
      var v = parseFloat(el.value);
      model.baseline_choice.weights[k] = isNaN(v) ? 1 : v;
      save(); paint();
    });
  });

  function buildRecord() {
    var pc = model.plan_confirmation || {};
    var w = (model.baseline_choice || {}).weights || {};
    return {
      schema: "adlight.caregiver-input/2",
      subject: SUBJECT,
      plan: {
        give_light: !!plan.give_light,
        clock: plan.clock || null,
        dose_kedi_h: plan.dose_kedi_h == null ? null : plan.dose_kedi_h,
        reason: plan.reason || null
      },
      plan_confirmation: {
        accepted: pc.accepted === true ? true : (pc.accepted === false ? false : null),
        reason: pc.reason || null
      },
      normality_hints: P.normality_hints || [],
      baseline_choice: {
        weights: {
          sleep: w.sleep == null ? 1 : Number(w.sleep),
          thermal: w.thermal == null ? 1 : Number(w.thermal),
          activity: w.activity == null ? 1 : Number(w.activity)
        }
      }
    };
  }
  window.__buildCaregiverRecord = buildRecord;

  if ($("btnExport")) $("btnExport").addEventListener("click", function () {
    var blob = new Blob([JSON.stringify(buildRecord(), null, 2)], { type: "application/json" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = "caregiver-input-" + SUBJECT.pid + "-" + SUBJECT.date + ".json";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    if ($("saveHint")) $("saveHint").textContent = "已导出 JSON（caregiver-input/2）";
  });

  if ($("btnReset")) $("btnReset").addEventListener("click", function () {
    try { localStorage.removeItem(KEY); } catch (e) { /* ignore */ }
    model = {
      plan_confirmation: { accepted: null, reason: null },
      baseline_choice: { weights: { sleep: 1, thermal: 1, activity: 1 } }
    };
    paint();
    if ($("saveHint")) $("saveHint").textContent = "已清空确认";
  });

  if ($("saveHint")) $("saveHint").textContent = "输入会自动保存在本机";
  paint();
})();
