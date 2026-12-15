/* 照护者确认（v2，ADR-0008）：只做两次确认。
 *   ① 今日方案：执行 / 不执行（+ 自由文本原因）
 *   ② 基线纳入：睡眠 / 皮温 / 活动 各选 纳入(1) / 降权(0.5) / 不纳入(0)
 * 只保存在本机 localStorage；不归因、不记录患者状态/用药/手动给光。
 */
(function () {
  "use strict";

  var T = (window.TODAY = window.TODAY || {});
  var $ = function (id) { return document.getElementById(id); };
  var P = window.TODAY_PLAN || {};
  var SUBJECT = {
    pid: (P.meta || {}).pid || "NA",
    date: (P.plan || {}).date || (P.meta || {}).generated || ""
  };
  var KEY = "adlight:caregiver:" + SUBJECT.pid + ":" + SUBJECT.date;
  var STREAMS = ["sleep", "thermal", "activity"];
  var SELECTS = { sleep: "wSleep", thermal: "wThermal", activity: "wActivity" };

  var MODEL = {
    plan_confirmation: { accepted: null, reason: "" },
    baseline_choice: { weights: { sleep: 1, thermal: 1, activity: 1 } }
  };

  try {
    var raw = localStorage.getItem(KEY);
    if (raw) {
      var saved = JSON.parse(raw);
      if (saved && saved.plan_confirmation) MODEL.plan_confirmation = saved.plan_confirmation;
      if (saved && saved.baseline_choice && saved.baseline_choice.weights) {
        MODEL.baseline_choice.weights = saved.baseline_choice.weights;
      }
    }
  } catch (e) { /* 隐私模式/存储被禁 */ }

  function logEvent(type, payload) {
    if (typeof T.logEvent === "function") T.logEvent(type, payload);
  }

  function save() {
    try { localStorage.setItem(KEY, JSON.stringify(MODEL)); } catch (e) { /* ignore */ }
    var el = $("saveState");
    if (el) el.textContent = "本机保存 · 已保存";
  }

  function paint() {
    var st = $("planConfirmState");
    var a = MODEL.plan_confirmation.accepted;
    if (st) {
      st.textContent = a === true ? "已确认：执行" : a === false ? "已确认：不执行" : "尚未确认";
    }
    if ($("planDeclineReason")) $("planDeclineReason").value = MODEL.plan_confirmation.reason || "";
    STREAMS.forEach(function (k) {
      var el = $(SELECTS[k]);
      if (el) el.value = String(MODEL.baseline_choice.weights[k]);
    });
    T.caregiver = MODEL;
    T.subject = SUBJECT;
  }

  if ($("planAccept")) $("planAccept").addEventListener("click", function () {
    MODEL.plan_confirmation = { accepted: true, reason: null };
    logEvent("confirm", { accepted: true });
    save(); paint();
  });

  if ($("planDecline")) $("planDecline").addEventListener("click", function () {
    var r = $("planDeclineReason");
    MODEL.plan_confirmation = { accepted: false, reason: r ? (r.value || null) : null };
    logEvent("confirm", { accepted: false, reason: MODEL.plan_confirmation.reason });
    save(); paint();
  });

  if ($("planDeclineReason")) $("planDeclineReason").addEventListener("input", function () {
    if (MODEL.plan_confirmation.accepted === false) {
      MODEL.plan_confirmation.reason = this.value || null;
      save();
    }
  });

  STREAMS.forEach(function (k) {
    var el = $(SELECTS[k]);
    if (!el) return;
    el.addEventListener("change", function () {
      var v = parseFloat(el.value);
      MODEL.baseline_choice.weights[k] = isNaN(v) ? 1 : v;
      logEvent("baseline", { stream: k, weight: MODEL.baseline_choice.weights[k] });
      save(); paint();
    });
  });

  if ($("clearLocal")) $("clearLocal").addEventListener("click", function () {
    try { localStorage.removeItem(KEY); } catch (e) { /* ignore */ }
    MODEL = {
      plan_confirmation: { accepted: null, reason: "" },
      baseline_choice: { weights: { sleep: 1, thermal: 1, activity: 1 } }
    };
    paint();
    var el = $("saveState");
    if (el) el.textContent = "本机保存 · 未保存";
  });

  paint();
})();
