/* 照护者平台（v2，ADR-0008）：两次确认 + 基线纳入 + 本机保存。零依赖。
 *
 *   ① 今日方案：执行 / 不执行（+ 自由文本原因）
 *   ② 基线纳入：睡眠 / 皮温 / 活动 → 纳入(1.0) / 降权(0.5) / 不纳入(0)
 *
 * 只在本机保存（localStorage），不上传；不归因、不记录患者状态/用药/手动给光。
 * 导出 adlight.caregiver-input/2。
 */
(function () {
  "use strict";

  var DATA = window.PLATFORM_DATA;
  if (!DATA) return;

  var $ = function (id) { return document.getElementById(id); };
  var STREAMS = ["sleep", "thermal", "activity"];
  var STREAM_LABELS = { sleep: "睡眠", thermal: "皮温", activity: "活动" };
  var WEIGHT_OPTS = [
    { v: 1, label: "纳入 1.0" },
    { v: 0.5, label: "降权 0.5" },
    { v: 0, label: "不纳入 0" }
  ];
  var STORE_KEY = "adlight:platform:" + DATA.patient.pid;
  var MODE_LABELS = {
    maintenance: "维持档",
    normal: "正常档",
    frozen: "冻结（不给光）",
    observe: "观察（不给光）"
  };

  function defaultState() {
    return {
      plan_confirmation: { accepted: null, reason: null },
      baseline_choice: { weights: { sleep: 1, thermal: 1, activity: 1 } },
      history: []
    };
  }

  function loadState() {
    var s = defaultState();
    try {
      var raw = localStorage.getItem(STORE_KEY);
      if (raw) {
        var d = JSON.parse(raw);
        if (d && d.plan_confirmation) {
          var a = d.plan_confirmation.accepted;
          s.plan_confirmation = {
            accepted: a === true ? true : (a === false ? false : null),
            reason: d.plan_confirmation.reason || null
          };
        }
        if (d && d.baseline_choice && d.baseline_choice.weights) {
          STREAMS.forEach(function (k) {
            var v = Number(d.baseline_choice.weights[k]);
            s.baseline_choice.weights[k] = isNaN(v) ? 1 : v;
          });
        }
        if (Array.isArray(d.history)) s.history = d.history;
      }
    } catch (e) { /* 隐私模式 / 存储被禁 */ }
    return s;
  }

  var state = loadState();

  function persist() {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(state)); } catch (e) { /* ignore */ }
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function hhmm(h) {
    if (h == null || isNaN(h)) return "—";
    var m = Math.round((((h % 24) + 24) % 24) * 60);
    var hh = Math.floor(m / 60) % 24, mm = m % 60;
    return (hh < 10 ? "0" : "") + hh + ":" + (mm < 10 ? "0" : "") + mm;
  }

  /* ---------------- 加权分位数与基线 ---------------- */
  function wquant(pairs, q) {
    if (!pairs.length) return null;
    var s = pairs.slice().sort(function (a, b) { return a[0] - b[0]; });
    var n = s.length, i;
    var equal = true;
    for (i = 1; i < n; i++) if (Math.abs(s[i][1] - s[0][1]) > 1e-9) { equal = false; break; }
    if (equal) {
      var pos = (n - 1) * q, lo = Math.floor(pos), hi = Math.min(lo + 1, n - 1), f = pos - lo;
      return s[lo][0] * (1 - f) + s[hi][0] * f;
    }
    var total = 0;
    for (i = 0; i < n; i++) total += s[i][1];
    var mids = [], acc = 0;
    for (i = 0; i < n; i++) { mids.push((acc + s[i][1] / 2) / total); acc += s[i][1]; }
    if (q <= mids[0]) return s[0][0];
    if (q >= mids[n - 1]) return s[n - 1][0];
    for (i = 1; i < n; i++) {
      if (q <= mids[i]) {
        var x0 = mids[i - 1], x1 = mids[i];
        if (x1 <= x0) return s[i][0];
        var t = (q - x0) / (x1 - x0);
        return s[i - 1][0] + (s[i][0] - s[i - 1][0]) * t;
      }
    }
    return s[n - 1][0];
  }

  function baselineStats() {
    var pairs = [];
    STREAMS.forEach(function (k) {
      var w = Number(state.baseline_choice.weights[k]);
      if (!(w > 0)) return;
      DATA.baseline.streams[k].forEach(function (v) { pairs.push([v, w]); });
    });
    if (!pairs.length) return { n: 0, median: null, iqr: null, weightSum: 0 };
    var q25 = wquant(pairs, 0.25), q50 = wquant(pairs, 0.5), q75 = wquant(pairs, 0.75);
    return { n: pairs.length, median: q50, iqr: q75 - q25, weightSum: pairs.reduce(function (a, p) { return a + p[1]; }, 0) };
  }

  /* ---------------- 渲染 ---------------- */
  function renderPlan() {
    var p = DATA.plan;
    $("todayMeta").textContent = DATA.patient.label + " · " + DATA.patient.date + " · 合成数据";
    $("chipState").textContent = p.state + " " + p.state_name;
    $("chipPheno").textContent = "分型：" + p.phenotype;
    $("chipCbt").textContent = "CBTmin " + hhmm(p.cbtmin_h) + " ± " + Number(p.cbtmin_sigma_h).toFixed(2) + " h";
    $("planMode").textContent = MODE_LABELS[p.mode] || p.mode;
    $("planMode").className = "pill" + (p.give_light ? "" : " bad");
    if (p.give_light) {
      $("planClock").textContent = p.start + " – " + p.end;
      $("planSub").textContent = "中点 " + p.midpoint + " · 预测相移 " + Number(p.predicted_shift).toFixed(2) + " h";
    } else {
      $("planClock").textContent = "今日不给光";
      $("planSub").textContent = p.reason || "";
    }
    $("fDur").textContent = p.give_light ? p.duration_min + " min" : "—";
    $("fIllum").textContent = p.give_light ? Number(p.illuminance_kedi).toFixed(2) + " kEDI" : "—";
    $("fDose").textContent = p.give_light ? Number(p.dose_kedi_h).toFixed(2) + " kEDI·h" : "—";
    $("fShift").textContent = p.give_light ? Number(p.predicted_shift).toFixed(2) + " h" : "—";
    $("planReason").textContent = p.reason || "";
    var ol = $("planConstraints");
    ol.innerHTML = "";
    (p.constraints || []).forEach(function (c) {
      var li = document.createElement("li");
      li.textContent = c;
      ol.appendChild(li);
    });
  }

  function paintConfirm() {
    var a = state.plan_confirmation.accepted;
    var pill = $("confirmPill");
    pill.className = "pill" + (a === true ? " ok" : a === false ? " bad" : "");
    pill.textContent = a === true ? "已确认：执行" : a === false ? "已确认：不执行" : "尚未确认";
    var note = $("confirmNote");
    if (a === true) {
      note.className = "note ok";
      note.textContent = "今天按方案给光。";
    } else if (a === false) {
      note.className = "note warn";
      note.textContent = "今日不给光" + (state.plan_confirmation.reason ? "：" + state.plan_confirmation.reason : "（未写原因）");
    } else {
      note.className = "note";
      note.textContent = "";
    }
    $("declineReason").disabled = a !== false;
    if ($("declineReason").value !== (state.plan_confirmation.reason || "")) {
      $("declineReason").value = state.plan_confirmation.reason || "";
    }
  }

  function renderStreams() {
    var grid = $("streamGrid");
    grid.innerHTML = "";
    STREAMS.forEach(function (k) {
      var cur = Number(state.baseline_choice.weights[k]);
      var box = document.createElement("div");
      box.className = "stream";
      var head = document.createElement("div");
      head.className = "stream-head";
      head.innerHTML = "<b>" + STREAM_LABELS[k] + "</b><span>" + DATA.baseline.streams[k].length + " 夜 · 当前 " + cur.toFixed(1) + "</span>";
      box.appendChild(head);
      var seg = document.createElement("div");
      seg.className = "seg";
      WEIGHT_OPTS.forEach(function (opt) {
        var b = document.createElement("button");
        b.type = "button";
        b.textContent = opt.label;
        if (Math.abs(cur - opt.v) < 1e-9) b.className = "is-on";
        b.addEventListener("click", function () {
          state.baseline_choice.weights[k] = opt.v;
          syncHistoryWeights();
          persist();
          renderAll();
        });
        seg.appendChild(b);
      });
      box.appendChild(seg);
      grid.appendChild(box);
    });
  }

  function suggestWeight(s) {
    return s === "downweight" ? 0.5 : s === "exclude" ? 0 : 1;
  }
  function suggestLabel(s) {
    return s === "downweight" ? "降权" : s === "exclude" ? "不纳入" : "纳入";
  }

  function renderHints() {
    var list = $("hintList");
    list.innerHTML = "";
    (DATA.hints || []).forEach(function (h) {
      var cur = Number(state.baseline_choice.weights[h.stream]);
      var sw = suggestWeight(h.suggestion);
      var item = document.createElement("div");
      item.className = "hint";
      var main = document.createElement("div");
      main.className = "hint-main";
      main.innerHTML =
        "<span class='hint-who'>" + STREAM_LABELS[h.stream] + "</span>" +
        "<span>" + escapeHtml(h.metric || "") + "：" + escapeHtml(h.text || "") + "</span>" +
        "<span class='hint-z'>z = " + Number(h.z).toFixed(1) + "</span>";
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn ghost small";
      var adopted = Math.abs(cur - sw) < 1e-9;
      btn.textContent = adopted ? "已采纳（" + suggestLabel(h.suggestion) + "）" : "采纳建议：" + suggestLabel(h.suggestion);
      btn.disabled = adopted;
      btn.addEventListener("click", function () {
        state.baseline_choice.weights[h.stream] = sw;
        syncHistoryWeights();
        persist();
        renderAll();
      });
      item.appendChild(main);
      item.appendChild(btn);
      list.appendChild(item);
    });
  }

  function renderBaseline() {
    var st = baselineStats();
    $("baselineCount").textContent = "当前 " + st.n + " 样本";
    $("bMedian").textContent = st.median == null ? "—" : hhmm(st.median);
    $("bBand").textContent = st.iqr == null ? "" : "± " + (st.iqr / 2).toFixed(2) + " h（IQR " + st.iqr.toFixed(2) + " h）";
    $("bN").textContent = st.n ? st.n + " 个（权重和 " + st.weightSum.toFixed(1) + "）" : "0";
    $("baselineWeightsText").textContent = STREAMS.map(function (k) {
      return STREAM_LABELS[k] + " " + Number(state.baseline_choice.weights[k]).toFixed(1);
    }).join(" · ");
    renderTable();
    renderChart(st);
  }

  function renderTable() {
    var t = $("baselineTable");
    var html = "<thead><tr><th>日期</th>";
    STREAMS.forEach(function (k) { html += "<th>" + STREAM_LABELS[k] + "（h）</th>"; });
    html += "</tr></thead><tbody>";
    DATA.baseline.days.forEach(function (d, i) {
      html += "<tr><td>" + d + "</td>";
      STREAMS.forEach(function (k) {
        var v = DATA.baseline.streams[k][i];
        var excluded = Number(state.baseline_choice.weights[k]) <= 0;
        html += "<td class='num'>" + Number(v).toFixed(2) + (excluded ? " <span class='muted'>（不计入）</span>" : "") + "</td>";
      });
      html += "</tr>";
    });
    html += "</tbody>";
    t.innerHTML = html;
  }

  function renderChart(st) {
    var svg = $("baselineChart");
    var W = 900, H = 280, L = 58, R = 18, T = 20, B = 40;
    var days = DATA.baseline.days, n = days.length;
    var all = [];
    STREAMS.forEach(function (k) { DATA.baseline.streams[k].forEach(function (v) { all.push(Number(v)); }); });
    var lo = Math.min.apply(null, all) - 0.3, hi = Math.max.apply(null, all) + 0.3;
    if (hi - lo < 1) { var mid = (hi + lo) / 2; lo = mid - 0.5; hi = mid + 0.5; }
    function x(i) { return L + (W - L - R) * (n === 1 ? 0.5 : i / (n - 1)); }
    function y(v) { return T + (H - T - B) * (1 - (v - lo) / (hi - lo)); }
    var out = [], g;
    for (g = 0; g <= 4; g++) {
      var gv = lo + (hi - lo) * g / 4;
      out.push("<line x1='" + L + "' y1='" + y(gv).toFixed(1) + "' x2='" + (W - R) + "' y2='" + y(gv).toFixed(1) + "' stroke='#1d2735'/>");
      out.push("<text x='" + (L - 8) + "' y='" + (y(gv) + 4).toFixed(1) + "' text-anchor='end' fill='#7b8592' font-size='11'>" + hhmm(gv) + "</text>");
    }
    if (st.median != null) {
      var bLo = st.median - st.iqr / 2, bHi = st.median + st.iqr / 2;
      out.push("<rect x='" + L + "' y='" + y(bHi).toFixed(1) + "' width='" + (W - L - R) + "' height='" + Math.max(1, y(bLo) - y(bHi)).toFixed(1) + "' fill='rgba(224,162,80,0.10)'/>");
      out.push("<line x1='" + L + "' y1='" + y(st.median).toFixed(1) + "' x2='" + (W - R) + "' y2='" + y(st.median).toFixed(1) + "' stroke='#e0a250' stroke-dasharray='5 4' stroke-width='1.5'/>");
      out.push("<text x='" + (W - R) + "' y='" + (y(st.median) - 6).toFixed(1) + "' text-anchor='end' fill='#e0a250' font-size='11'>加权中位数 " + hhmm(st.median) + "</text>");
    }
    days.forEach(function (d, i) {
      if (i % 2 === 0) {
        out.push("<text x='" + x(i).toFixed(1) + "' y='" + (H - B + 18) + "' text-anchor='middle' fill='#7b8592' font-size='11'>" + d + "</text>");
      }
    });
    var colors = { sleep: "#e0a250", thermal: "#b28ae0", activity: "#6aa6e0" };
    STREAMS.forEach(function (k) {
      var w = Number(state.baseline_choice.weights[k]);
      var op = w > 0 ? (w >= 1 ? 1 : 0.55) : 0.25;
      DATA.baseline.streams[k].forEach(function (v, i) {
        var last = i === n - 1;
        out.push("<circle cx='" + x(i).toFixed(1) + "' cy='" + y(v).toFixed(1) + "' r='" + (last ? 4.5 : 3) + "' fill='" + colors[k] + "' fill-opacity='" + op + "'><title>" + STREAM_LABELS[k] + " " + days[i] + " · " + Number(v).toFixed(2) + " h（" + hhmm(v) + "）</title></circle>");
      });
    });
    svg.innerHTML = out.join("");
  }

  function fmtW(v) {
    var n = Number(v);
    return isNaN(n) ? "—" : n.toFixed(1);
  }

  function renderHistory() {
    var box = $("historyList");
    if (!state.history.length) {
      box.innerHTML = "<p class='muted'>还没有记录。在「今日」做一次确认后会出现在这里。</p>";
      return;
    }
    var items = state.history.slice().sort(function (a, b) { return String(b.date).localeCompare(String(a.date)); });
    box.innerHTML = "";
    items.forEach(function (h) {
      var a = h.accepted;
      var w = h.weights || {};
      var div = document.createElement("div");
      div.className = "history-item";
      div.innerHTML =
        "<div><span class='h-date'>" + escapeHtml(h.date) + "</span> " +
        "<span class='h-status " + (a === true ? "ok" : "bad") + "'>" +
        (a === true ? "已确认：执行" : a === false ? "已确认：不执行" : "未确认") + "</span>" +
        (h.reason ? "<div class='h-meta'>原因：" + escapeHtml(h.reason) + "</div>" : "") +
        "</div>" +
        "<div class='h-meta'>权重 睡眠 " + fmtW(w.sleep) + " · 皮温 " + fmtW(w.thermal) + " · 活动 " + fmtW(w.activity) + "</div>";
      box.appendChild(div);
    });
  }

  function buildExportRecord() {
    var pc = state.plan_confirmation;
    var w = state.baseline_choice.weights;
    return {
      schema: "adlight.caregiver-input/2",
      subject: { pid: DATA.patient.pid, date: DATA.patient.date },
      plan: {
        give_light: !!DATA.plan.give_light,
        clock: { start: DATA.plan.start, end: DATA.plan.end, midpoint: DATA.plan.midpoint },
        dose_kedi_h: DATA.plan.dose_kedi_h,
        mode: DATA.plan.mode,
        state: DATA.plan.state,
        reason: DATA.plan.reason
      },
      plan_confirmation: {
        accepted: pc.accepted === true ? true : (pc.accepted === false ? false : null),
        reason: pc.reason || null
      },
      normality_hints: (DATA.hints || []).map(function (h) {
        return { date: h.date, stream: h.stream, metric: h.metric, z: h.z, suggestion: h.suggestion };
      }),
      baseline_choice: { weights: { sleep: w.sleep, thermal: w.thermal, activity: w.activity } },
      history: state.history
    };
  }

  function renderSettings() {
    $("exportPreview").textContent = JSON.stringify(buildExportRecord(), null, 2);
  }

  function renderAll() {
    renderPlan();
    paintConfirm();
    renderStreams();
    renderHints();
    renderBaseline();
    renderHistory();
    renderSettings();
  }

  /* ---------------- 历史记录同步 ---------------- */
  function copyWeights() {
    return {
      sleep: state.baseline_choice.weights.sleep,
      thermal: state.baseline_choice.weights.thermal,
      activity: state.baseline_choice.weights.activity
    };
  }

  function ensureTodayRecord() {
    var date = DATA.patient.date;
    var entry = null;
    state.history.forEach(function (h) { if (h.date === date) entry = h; });
    if (!entry) { entry = { date: date }; state.history.push(entry); }
    entry.accepted = state.plan_confirmation.accepted;
    entry.reason = state.plan_confirmation.reason || null;
    entry.weights = copyWeights();
    entry.at = new Date().toISOString();
    return entry;
  }

  function syncHistoryWeights() {
    var date = DATA.patient.date;
    state.history.forEach(function (h) {
      if (h.date === date) h.weights = copyWeights();
    });
  }

  /* ---------------- 事件 ---------------- */
  $("btnAccept").addEventListener("click", function () {
    state.plan_confirmation = { accepted: true, reason: null };
    ensureTodayRecord();
    persist();
    renderAll();
  });

  $("btnDecline").addEventListener("click", function () {
    state.plan_confirmation = { accepted: false, reason: $("declineReason").value || null };
    ensureTodayRecord();
    persist();
    renderAll();
    $("declineReason").focus();
  });

  $("declineReason").addEventListener("input", function () {
    if (state.plan_confirmation.accepted === false) {
      state.plan_confirmation.reason = this.value || null;
      ensureTodayRecord();
      persist();
      paintConfirm();
      renderHistory();
      renderSettings();
    }
  });

  $("btnHistoryClear").addEventListener("click", function () {
    state.history = [];
    persist();
    renderAll();
  });

  $("btnExport").addEventListener("click", function () {
    var blob = new Blob([JSON.stringify(buildExportRecord(), null, 2)], { type: "application/json" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = "caregiver-input-" + DATA.patient.pid + "-" + DATA.patient.date + ".json";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  });

  $("importFile").addEventListener("change", function () {
    var f = this.files && this.files[0];
    if (!f) return;
    var reader = new FileReader();
    reader.onload = function () {
      try {
        var d = JSON.parse(String(reader.result));
        if (!d || d.schema !== "adlight.caregiver-input/2") {
          alert("不是 adlight.caregiver-input/2 记录");
          return;
        }
        if (d.plan_confirmation) {
          var a = d.plan_confirmation.accepted;
          state.plan_confirmation = {
            accepted: a === true ? true : (a === false ? false : null),
            reason: d.plan_confirmation.reason || null
          };
        }
        if (d.baseline_choice && d.baseline_choice.weights) {
          STREAMS.forEach(function (k) {
            var v = Number(d.baseline_choice.weights[k]);
            state.baseline_choice.weights[k] = isNaN(v) ? 1 : v;
          });
        }
        if (Array.isArray(d.history)) state.history = d.history;
        persist();
        renderAll();
        showView("today");
      } catch (e) {
        alert("导入失败：JSON 解析错误");
      }
    };
    reader.readAsText(f, "utf-8");
    this.value = "";
  });

  $("btnReset").addEventListener("click", function () {
    state = defaultState();
    persist();
    renderAll();
  });

  function showView(v) {
    Array.prototype.forEach.call(document.querySelectorAll(".tab"), function (b) {
      var on = b.getAttribute("data-view") === v;
      b.classList.toggle("is-active", on);
      b.setAttribute("aria-selected", on ? "true" : "false");
    });
    Array.prototype.forEach.call(document.querySelectorAll(".view"), function (sec) {
      sec.hidden = sec.id !== "view-" + v;
    });
  }

  Array.prototype.forEach.call(document.querySelectorAll(".tab"), function (btn) {
    btn.addEventListener("click", function () {
      showView(btn.getAttribute("data-view"));
      renderAll();
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  });

  renderAll();
})();
