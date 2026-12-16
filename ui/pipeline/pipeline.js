/* 流程展示（v2）分步向导：
 *   1 原始数据 → [运行 sensing] → 2 三张基线（多日 / 昨日+有效性门标注 / 目标）
 *   → 照护者基线纳入权重 → 三参照加权目标相移 → 3 PRC 反解 + 候选 cost 降序
 *   → 4 给光方案 + 照护者确认 → 5 执行层（实际给光方案 / executed / deferred）
 * 纯前端、零依赖；PRC 与硬约束与 config.py / decision/*.py 同口径（演示用）。
 */
(function () {
  "use strict";

  var D = window.PIPELINE_DATA;
  if (!D) return;

  var $ = function (id) { return document.getElementById(id); };
  var P = D.prc, PL = D.planner;
  var STREAMS = ["sleep", "thermal", "activity"];
  var STREAM_LABELS = { sleep: "睡眠", thermal: "皮温", activity: "活动" };
  var WEIGHT_OPTS = [{ v: 1, label: "纳入 1.0" }, { v: 0.5, label: "降权 0.5" }, { v: 0, label: "不纳入 0" }];
  var STORE_KEY = "adlight:pipeline:" + D.patient.pid;
  var MODE_LABELS = { maintenance: "维持档", normal: "正常档", frozen: "冻结（不给光）", observe: "观察（不给光）" };

  /* ---------------- 基础工具 ---------------- */
  function wrap24(t) { return ((t % 24) + 24) % 24; }
  function wrapPm(x) { return ((x + 12) % 24 + 24) % 24 - 12; }
  function circDist(a, b) {
    var d = Math.abs(wrap24(a - b));
    return Math.min(d, 24 - d);
  }
  function clamp(x, lo, hi) { return Math.max(lo, Math.min(hi, x)); }
  function hhmm(h) {
    if (h == null || isNaN(h)) return "—";
    var m = Math.round((((h % 24) + 24) % 24) * 60) % 1440;
    var hh = Math.floor(m / 60), mm = m % 60;
    return (hh < 10 ? "0" : "") + hh + ":" + (mm < 10 ? "0" : "") + mm;
  }
  function fmt(v, d) { return v == null || isNaN(v) ? "—" : Number(v).toFixed(d == null ? 2 : d); }
  function signed(v, d) { return (v == null || isNaN(v)) ? "—" : (v >= 0 ? "+" : "") + Number(v).toFixed(d == null ? 2 : d); }
  function clockToH(s) { var p = String(s).split(":"); return Number(p[0]) + Number(p[1]) / 60; }

  /* ---------------- PRC（与 prc_model.py 同口径） ---------------- */
  function prcShape(tau) {
    tau = wrap24(tau);
    var aa = P.measuredAdvance * P.advanceScale * P.adDiscount;
    var ad = P.measuredDelay * P.delayScale * P.adDiscount;
    var adv = aa * Math.exp(-Math.pow(tau - P.advancePeak, 2) / (2 * P.sigma * P.sigma));
    var del = ad * Math.exp(-Math.pow(tau - P.delayPeak, 2) / (2 * P.sigma * P.sigma));
    var d = circDist(tau, 0);
    var w = 1 - Math.exp(-(d * d) / (2 * P.windowSigma * P.windowSigma));
    return (del - adv) * w;
  }
  function prcShift(tau, dose) {
    if (dose <= 0) return 0;
    return (dose / (dose + P.d50)) * prcShape(tau);
  }
  function prcInverseDose(tau, target) {
    var s = prcShape(tau);
    if (s === 0) return null;
    if ((s > 0) !== (target > 0)) return null;
    var k = Math.abs(target) / Math.abs(s);
    if (k <= 0) return 0;
    if (k >= 1) return null;
    return k * P.d50 / (1 - k);
  }

  /* ---------------- 状态（权重 + 确认，本机保存） ---------------- */
  function defaultState() {
    return {
      weights: { sleep: 1, thermal: 1, activity: 1 },
      accepted: null,
      reason: null
    };
  }
  var state = (function () {
    var s = defaultState();
    try {
      var raw = localStorage.getItem(STORE_KEY);
      if (raw) {
        var d = JSON.parse(raw);
        if (d && d.weights) {
          STREAMS.forEach(function (k) {
            var v = Number(d.weights[k]);
            s.weights[k] = isNaN(v) ? 1 : v;
          });
        }
        if (d && d.accepted === true) s.accepted = true;
        else if (d && d.accepted === false) s.accepted = false;
        if (d && d.reason) s.reason = d.reason;
      }
    } catch (e) { /* ignore */ }
    return s;
  })();

  function persist() {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(state)); } catch (e) { /* ignore */ }
  }

  var sensed = false;
  var currentStep = 1;

  /* ---------------- 统计 ---------------- */
  function weightedQuantile(pairs, q) {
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

  function baselineLong() {
    var valid = D.history.filter(function (n) { return !n.excluded; });
    var pairs = valid.map(function (n) { return [Number(n.cbt), 1]; });
    var q25 = weightedQuantile(pairs, 0.25), q50 = weightedQuantile(pairs, 0.5), q75 = weightedQuantile(pairs, 0.75);
    return {
      n: valid.length,
      excluded: D.history.length - valid.length,
      median: q50,
      q25: q25,
      q75: q75,
      iqr: q75 - q25
    };
  }

  function yesterdayShort() {
    var pairs = [];
    STREAMS.forEach(function (k) {
      var w = Number(state.weights[k]);
      if (w > 0) pairs.push([D.yesterday.streams[k], w]);
    });
    return pairs.length ? weightedQuantile(pairs, 0.5) : null;
  }

  /* ---------------- 反解与硬过滤 ---------------- */
  function solve() {
    var bl = baselineLong();
    var bs = yesterdayShort();
    var res = { bl: bl, bs: bs, phi: D.phase.est, T: D.phase.targetBaseline, ok: false, target: null, passed: [], rejected: [], total: 0, best: null, give_light: false, give_reason: "" };
    if (bs == null) {
      res.give_reason = "基线纳入为空（三路权重均为 0）：无法计算昨日基线";
      return res;
    }
    res.d1 = wrapPm(D.phase.est - bs);
    res.d2 = wrapPm(bs - bl.median);
    res.d3 = wrapPm(bl.median - D.phase.targetBaseline);
    res.raw = -(D.threeRef.fluct * res.d1 + D.threeRef.drift * res.d2 + D.threeRef.target * res.d3);
    res.clampDay = clamp(res.raw, -D.state.maxShift, D.state.maxShift);
    res.target = clamp(res.clampDay, -D.state.cap, D.state.cap);
    res.ok = true;

    // 枚举候选
    var step = PL.gridStepMin / 60;
    var bedClock = PL.bedClock;
    function overlapsSleep(start, end) {
      var s0 = 0 - PL.sleepPadding, s1 = PL.sleepEnd + PL.sleepPadding;
      var shifts = [0, 24, -24];
      for (var i = 0; i < shifts.length; i++) {
        if (!(end + shifts[i] <= s0 || start + shifts[i] >= s1)) return true;
      }
      return false;
    }
    for (var gi = 0; gi < Math.round(24 / step); gi++) {
      var mid = gi * step;
      var tau = wrap24(mid - PL.cbtminT);
      (function (mid, tau) {
        PL.durationsMin.forEach(function (dur) {
          res.total++;
          var start = mid - dur / 120, end = mid + dur / 120;
          var reasons = [];
          if (circDist(tau, 0) < PL.safetyZone) reasons.push("CBTmin 邻域禁光");
          if (tau >= PL.deadZone[0] && tau <= PL.deadZone[1]) reasons.push("无治疗窗");
          if (overlapsSleep(start, end)) reasons.push("与睡眠重叠");
          var lSleep = PL.bedtimeNext - end;
          if (tau > PL.deadZone[1] && lSleep < PL.delayToBedtime) reasons.push("后移段距就寝 < 3 h");
          if (Math.abs(prcShape(tau)) < 1e-4) reasons.push("该时点相移量可忽略");
          if (reasons.length) {
            res.rejected.push({ clock: hhmm(wrap24(bedClock + mid)), dur: dur, reasons: reasons });
            return;
          }
          var sMax = prcShape(tau);
          var want = ((sMax > 0) === (res.target > 0)) ? res.target : 0;
          var dose = want !== 0 ? prcInverseDose(tau, want) : 0;
          if (dose == null || dose > PL.maxExecutableDose) dose = PL.maxExecutableDose;
          var shift = prcShift(tau, dose);
          var penalty = PL.mu * Math.max(0, PL.delayToBedtime - lSleep);
          var cost = Math.abs(shift - res.target) + PL.lam * dose + penalty;
          res.passed.push({
            clock: hhmm(wrap24(bedClock + mid)),
            startClock: hhmm(wrap24(bedClock + start)),
            endClock: hhmm(wrap24(bedClock + end)),
            tau: tau, dur: dur, dose: dose,
            illum: dose > 0 ? dose / (dur / 60) : 0,
            shift: shift, cost: cost, lSleep: lSleep
          });
        });
      })(mid, tau);
    }
    res.passed.sort(function (a, b) { return a.cost - b.cost; });

    if (res.target === 0) {
      res.give_light = false;
      res.give_reason = "目标相移为 0：今日不给光（维持节律即可）";
    } else if (!res.passed.length) {
      res.give_light = false;
      res.give_reason = "无可行候选（全部被硬约束过滤）";
    } else {
      var best = res.passed[0];
      if (Math.abs(res.target) - best.cost < PL.ambiguityMargin) {
        res.give_light = false;
        res.give_reason = "今日不给光：最优候选仅比不给光好 " + fmt(Math.abs(res.target) - best.cost, 3) + " h（< " + PL.ambiguityMargin + "）";
      } else {
        res.give_light = true;
        res.best = best;
      }
    }
    return res;
  }

  /* ---------------- 图表工具 ---------------- */
  function svgText(x, y, txt, fill, anchor, size) {
    return "<text x='" + x.toFixed(1) + "' y='" + y.toFixed(1) + "' fill='" + (fill || "#7b8592") + "' font-size='" + (size || 11) + "' text-anchor='" + (anchor || "middle") + "'>" + txt + "</text>";
  }

  /* ---------------- 1 原始数据 ---------------- */
  function renderRaw() {
    var all = D.history.concat([{
      date: D.yesterday.date, hr: D.yesterday.hr, temp: D.yesterday.temp, act: D.yesterday.act,
      sleepMid: D.yesterday.sleepMid, missing: D.yesterday.missing, raw: true
    }]);
    $("rawMeta").textContent = D.patient.label + " · " + D.patient.date + " · 14 夜原始记录（13 夜历史 + 昨日）";
    $("rawStats").innerHTML =
      "<span class='stat'>夜数 <b>" + all.length + "</b></span>" +
      "<span class='stat'>通道 <b>心率 / 皮温 / 活动 / 睡眠中点</b></span>" +
      "<span class='stat warn'>昨日缺失率 <b>" + Math.round(D.yesterday.missing * 100) + "%</b></span>" +
      "<span class='stat'>状态 <b>未清洗</b></span>";

    var html = "<thead><tr><th>日期</th><th>静息心率 (bpm)</th><th>皮温 (°C)</th><th>活动</th><th>睡眠中点</th><th>缺失率</th></tr></thead><tbody>";
    all.forEach(function (n) {
      html += "<tr>" +
        "<td>" + n.date + (n.raw ? " <span class='muted'>（昨日）</span>" : "") + "</td>" +
        "<td class='num'>" + n.hr + "</td>" +
        "<td class='num'>" + fmt(n.temp, 1) + "</td>" +
        "<td class='num'>" + n.act + "</td>" +
        "<td class='num'>" + hhmm(n.sleepMid) + "</td>" +
        "<td class='num'>" + Math.round(n.missing * 100) + "%</td></tr>";
    });
    html += "</tbody>";
    $("rawTable").innerHTML = html;
  }

  function runSensing() {
    var valid = D.history.filter(function (n) { return !n.excluded; }).length;
    var excl = D.history.length - valid;
    var bl = baselineLong();
    var msg = "sensing 层运行完成：有效性门 → 剔除 " + excl + " 夜（心率 320、皮温 48.9）、有效 " + valid +
      " 夜；多日基线 " + hhmm(bl.median) + "；昨日 3 项问题已标注。";
    $("runLog").textContent = "正在运行 sensing 层…";
    $("runLog").className = "note";
    setTimeout(function () {
      $("runLog").textContent = msg;
      $("runLog").className = "note ok";
      sensed = true;
      unlockSteps();
      renderAll();
      showStep(2);
    }, 420);
  }

  /* ---------------- 2 三张基线 ---------------- */
  function chartMulti() {
    var W = 420, H = 220, L = 46, R = 12, T = 16, B = 36;
    var nights = D.history;
    var bl = baselineLong();
    var all = nights.map(function (n) { return Number(n.cbt); });
    var lo = Math.min.apply(null, all) - 0.12, hi = Math.max.apply(null, all) + 0.12;
    var n = nights.length;
    function x(i) { return L + (W - L - R) * (n === 1 ? 0.5 : i / (n - 1)); }
    function y(v) { return T + (H - T - B) * (1 - (v - lo) / (hi - lo)); }
    var out = [], g;
    for (g = 0; g <= 3; g++) {
      var gv = lo + (hi - lo) * g / 3;
      out.push("<line x1='" + L + "' y1='" + y(gv).toFixed(1) + "' x2='" + (W - R) + "' y2='" + y(gv).toFixed(1) + "' stroke='#1d2735'/>");
      out.push(svgText(L - 6, y(gv) + 3, hhmm(gv), "#7b8592", "end", 10));
    }
    // IQR 带 + 中位数
    out.push("<rect x='" + L + "' y='" + y(bl.q75).toFixed(1) + "' width='" + (W - L - R) + "' height='" + Math.max(1, y(bl.q25) - y(bl.q75)).toFixed(1) + "' fill='rgba(224,162,80,0.12)'/>");
    out.push("<line x1='" + L + "' y1='" + y(bl.median).toFixed(1) + "' x2='" + (W - R) + "' y2='" + y(bl.median).toFixed(1) + "' stroke='#e0a250' stroke-dasharray='5 4' stroke-width='1.5'/>");
    out.push(svgText(W - R, y(bl.median) - 5, "多日基线 " + hhmm(bl.median), "#e0a250", "end", 10));
    nights.forEach(function (nn, i) {
      if (i % 2 === 0) out.push(svgText(x(i), H - B + 15, nn.date, "#7b8592", "middle", 9.5));
      if (nn.excluded) {
        out.push(svgText(x(i), y(nn.cbt) + 4, "✕", "#5c6674", "middle", 12));
      } else {
        out.push("<circle cx='" + x(i).toFixed(1) + "' cy='" + y(nn.cbt).toFixed(1) + "' r='3.2' fill='#e0a250'><title>" + nn.date + " · " + hhmm(nn.cbt) + "</title></circle>");
      }
    });
    $("chartMulti").innerHTML = out.join("");
    $("multiPill").textContent = bl.n + " 有效夜 · 剔除 " + bl.excluded;
    $("multiNote").textContent = "多日基线 " + hhmm(bl.median) + " · IQR " + fmt(bl.iqr, 2) + " h（" + hhmm(bl.q25) + "–" + hhmm(bl.q75) + "）· 被剔除的夜（灰 ✕）不进统计";
  }

  function chartYesterday(res) {
    var W = 420, H = 220, L = 46, R = 12, T = 16, B = 46;
    var vals = STREAMS.map(function (k) { return Number(D.yesterday.streams[k]); });
    if (res.bs != null) vals.push(res.bs);
    vals.push(D.yesterday.streams.thermal);
    var lo = Math.min.apply(null, vals) - 0.15, hi = Math.max.apply(null, vals) + 0.15;
    function x(i) { return L + (W - L - R) * (0.22 + 0.56 * i / 2); }
    function y(v) { return T + (H - T - B) * (1 - (v - lo) / (hi - lo)); }
    var colors = { sleep: "#e0a250", thermal: "#b28ae0", activity: "#6aa6e0" };
    var out = [], g;
    for (g = 0; g <= 3; g++) {
      var gv = lo + (hi - lo) * g / 3;
      out.push("<line x1='" + L + "' y1='" + y(gv).toFixed(1) + "' x2='" + (W - R) + "' y2='" + y(gv).toFixed(1) + "' stroke='#1d2735'/>");
      out.push(svgText(L - 6, y(gv) + 3, hhmm(gv), "#7b8592", "end", 10));
    }
    // 有效性门问题标注（红/黄）
    var flagsBy = {};
    D.yesterday.flags.forEach(function (f) { flagsBy[f.stream] = f; });
    STREAMS.forEach(function (k, i) {
      var w = Number(state.weights[k]);
      var op = w > 0 ? (w >= 1 ? 1 : 0.6) : 0.25;
      var v = Number(D.yesterday.streams[k]);
      out.push("<circle cx='" + x(i).toFixed(1) + "' cy='" + y(v).toFixed(1) + "' r='5' fill='" + colors[k] + "' fill-opacity='" + op + "'><title>" + STREAM_LABELS[k] + " " + hhmm(v) + " · 权重 " + w + "</title></circle>");
      out.push(svgText(x(i), y(v) - 10, hhmm(v), colors[k], "middle", 10));
      out.push(svgText(x(i), H - B + 15, STREAM_LABELS[k] + " " + w.toFixed(1), "#7b8592", "middle", 10));
      var f = flagsBy[k];
      if (f) {
        out.push(svgText(x(i), y(v) + 20, f.level === "bad" ? "✕ " + f.label : "⚠ " + f.label, f.level === "bad" ? "#e57070" : "#e0a250", "middle", 9.5));
      }
    });
    if (res.bs != null) {
      out.push("<line x1='" + L + "' y1='" + y(res.bs).toFixed(1) + "' x2='" + (W - R) + "' y2='" + y(res.bs).toFixed(1) + "' stroke='#6fbf8b' stroke-dasharray='4 3'/>");
      out.push(svgText(W - R, y(res.bs) - 5, "昨日基线 B_s " + hhmm(res.bs), "#6fbf8b", "end", 10));
    }
    $("chartYesterday").innerHTML = out.join("");
    $("yesterdayNote").textContent = res.bs == null ? "三路均不纳入：无法得到昨日基线" :
      "昨日基线（加权中位数）B_s = " + hhmm(res.bs) + " · 权重 睡眠 " + state.weights.sleep.toFixed(1) + " / 皮温 " + state.weights.thermal.toFixed(1) + " / 活动 " + state.weights.activity.toFixed(1);
  }

  function chartTarget(res) {
    var W = 420, H = 220, L = 46, R = 12, T = 16, B = 36;
    var bl = res.bl.median, bs = res.bs;
    var vals = [bl, bs].filter(function (v) { return v != null; });
    var lo = Math.min.apply(null, vals) - 0.25, hi = Math.max.apply(null, vals) + 0.25;
    function y(v) { return T + (H - T - B) * (1 - (v - lo) / (hi - lo)); }
    var out = [], g;
    for (g = 0; g <= 3; g++) {
      var gv = lo + (hi - lo) * g / 3;
      out.push("<line x1='" + L + "' y1='" + y(gv).toFixed(1) + "' x2='" + (W - R) + "' y2='" + y(gv).toFixed(1) + "' stroke='#1d2735'/>");
      out.push(svgText(L - 6, y(gv) + 3, hhmm(gv), "#7b8592", "end", 10));
    }
    function line(v, color, label) {
      out.push("<line x1='" + L + "' y1='" + y(v).toFixed(1) + "' x2='" + (W - R) + "' y2='" + y(v).toFixed(1) + "' stroke='" + color + "' stroke-dasharray='5 4'/>");
      out.push(svgText(W - R, y(v) - 4, label, color, "end", 10));
    }
    if (bs != null) line(bs, "#6fbf8b", "今日基线 B_s " + hhmm(bs));
    line(bl, "#b28ae0", "过去多日基线 B_l " + hhmm(bl));
    $("chartTarget").innerHTML = out.join("");
    $("cmpPill").textContent = bs == null ? "无法比较" : "d2 = " + signed(wrapPm(bs - bl), 2) + " h";
    $("targetNote").textContent = bs == null ? "三路均不纳入：无法得到今日基线" :
      "今日基线 = 昨日三路加权中位数 B_s = " + hhmm(bs) + "；过去 = 多日基线 B_l = " + hhmm(bl) +
      "（" + res.bl.n + " 有效夜）→ 短期漂移 d2 = B_s − B_l = " + signed(wrapPm(bs - bl), 2) + " h";
  }

  function renderStep2() {
    var res = solve();
    $("weightPill").textContent = "睡眠 " + state.weights.sleep.toFixed(1) + " · 皮温 " + state.weights.thermal.toFixed(1) + " · 活动 " + state.weights.activity.toFixed(1);
    // 权重控件
    var grid = $("weightGrid");
    grid.innerHTML = "";
    STREAMS.forEach(function (k) {
      var cur = Number(state.weights[k]);
      var box = document.createElement("div");
      box.className = "weight-box";
      var head = document.createElement("div");
      head.className = "w-head";
      head.innerHTML = "<b>" + STREAM_LABELS[k] + "</b><span>当前 " + cur.toFixed(1) + "</span>";
      box.appendChild(head);
      var seg = document.createElement("div");
      seg.className = "seg";
      WEIGHT_OPTS.forEach(function (opt) {
        var b = document.createElement("button");
        b.type = "button";
        b.textContent = opt.label;
        if (Math.abs(cur - opt.v) < 1e-9) b.className = "is-on";
        b.addEventListener("click", function () {
          state.weights[k] = opt.v;
          persist();
          renderAll();
        });
        seg.appendChild(b);
      });
      box.appendChild(seg);
      grid.appendChild(box);
    });

    chartMulti();
    chartYesterday(res);
    chartTarget(res);

    // 有效性门问题
    var gl = $("gateList");
    gl.innerHTML = "";
    D.yesterday.flags.forEach(function (f) {
      var item = document.createElement("div");
      item.className = "gate-item " + (f.level === "bad" ? "bad" : "warn");
      item.innerHTML =
        "<span class='g-who'>" + STREAM_LABELS[f.stream] + "</span>" +
        "<div><div>" + f.label + "</div><div class='g-detail'>" + f.detail + "</div></div>" +
        "<span class='g-level'>" + (f.level === "bad" ? "剔除" : "标记") + "</span>";
      gl.appendChild(item);
    });

    // 目标相移计算
    var ct = $("calcTable");
    if (!res.ok) {
      ct.innerHTML = "<table><tr><td>" + res.give_reason + "</td></tr></table>";
      $("targetBig").textContent = "—";
      $("targetClamp").textContent = "至少纳入一路数据";
      $("targetPill").textContent = "—";
      return;
    }
    var rows = "";
    function row(k, v, cls) { rows += "<tr" + (cls ? " class='" + cls + "'" : "") + "><td>" + k + "</td><td>" + v + "</td></tr>"; }
    row("φ 相位输出（今日融合估计，非基线）", hhmm(D.phase.est) + " ± " + fmt(D.phase.estSigma, 2) + " h");
    row("B_s 昨日基线（照护者权重）", hhmm(res.bs));
    row("B_l 多日基线（" + res.bl.n + " 有效夜）", hhmm(res.bl.median));
    row("T 目标基线", hhmm(D.phase.targetBaseline));
    row("d1 = φ − B_s", signed(res.d1, 2) + " h");
    row("d2 = B_s − B_l", signed(res.d2, 2) + " h");
    row("d3 = B_l − T", signed(res.d3, 2) + " h");
    row("raw = −(" + D.threeRef.fluct + "·d1 + " + D.threeRef.drift + "·d2 + " + D.threeRef.target + "·d3)", signed(res.raw, 3) + " h");
    row("单日上限 clamp ±" + fmt(D.state.maxShift, 2), signed(res.clampDay, 2) + " h");
    row("S2 维持档上限 " + fmt(D.state.cap, 2), signed(res.target, 2) + " h", "final");
    ct.innerHTML = "<table>" + rows + "</table>";
    $("targetBig").textContent = signed(res.target, 2) + " h";
    $("targetClamp").textContent = "raw " + signed(res.raw, 2) + " → 单日上限 " + signed(res.clampDay, 2) + " → 维持档上限 " + signed(res.target, 2);
    $("targetPill").textContent = "S2 " + D.state.name + " · σ_tau " + fmt(D.phase.sigmaTau, 3) + " h";
    $("phaseOutput").textContent = "相位输出（sensing 今日估计，非基线）：CBTmin " + hhmm(D.phase.est) + " ± " + fmt(D.phase.estSigma, 2) +
      " h（行为族 / 温度族融合）—— 只用于 d1 = φ − B_s 与 PRC 反解。";
  }

  /* ---------------- 3 PRC 反解 + cost 降序 ---------------- */
  function prcChart(res) {
    var W = 620, H = 300, L = 48, R = 14, T = 18, B = 40;
    var shapes = [], i;
    for (i = 0; i <= 96; i++) shapes.push(prcShape(i * 0.25));
    var maxAbs = Math.max.apply(null, shapes.map(Math.abs)) * 1.15 || 1;
    var yMin = -maxAbs, yMax = maxAbs;
    function x(t) { return L + (W - L - R) * (t / 24); }
    function y(v) { return T + (H - T - B) * (1 - (v - yMin) / (yMax - yMin)); }
    var out = [], g;
    out.push("<rect x='" + x(PL.deadZone[0]).toFixed(1) + "' y='" + T + "' width='" + (x(PL.deadZone[1]) - x(PL.deadZone[0])).toFixed(1) + "' height='" + (H - T - B) + "' fill='rgba(255,255,255,0.05)'/>");
    out.push("<rect x='" + x(0).toFixed(1) + "' y='" + T + "' width='" + (x(PL.safetyZone) - x(0)).toFixed(1) + "' height='" + (H - T - B) + "' fill='rgba(106,166,224,0.14)'/>");
    out.push("<rect x='" + x(24 - PL.safetyZone).toFixed(1) + "' y='" + T + "' width='" + (x(24) - x(24 - PL.safetyZone)).toFixed(1) + "' height='" + (H - T - B) + "' fill='rgba(106,166,224,0.14)'/>");
    for (g = 0; g <= 4; g++) {
      var gv = yMin + (yMax - yMin) * g / 4;
      out.push("<line x1='" + L + "' y1='" + y(gv).toFixed(1) + "' x2='" + (W - R) + "' y2='" + y(gv).toFixed(1) + "' stroke='#1d2735'/>");
      out.push(svgText(L - 6, y(gv) + 4, signed(gv, 2), "#7b8592", "end", 11));
    }
    out.push("<line x1='" + L + "' y1='" + y(0).toFixed(1) + "' x2='" + (W - R) + "' y2='" + y(0).toFixed(1) + "' stroke='#3a4658'/>");
    var target = res.ok ? res.target : 0;
    out.push("<line x1='" + L + "' y1='" + y(target).toFixed(1) + "' x2='" + (W - R) + "' y2='" + y(target).toFixed(1) + "' stroke='#6fbf8b' stroke-dasharray='3 3'/>");
    var pts = shapes.map(function (v, j) { return x(j * 0.25).toFixed(1) + "," + y(v).toFixed(1); }).join(" ");
    out.push("<polyline points='" + pts + "' fill='none' stroke='#e0a250' stroke-width='2'/>");
    out.push("<circle cx='" + x(P.advancePeak).toFixed(1) + "' cy='" + y(prcShape(P.advancePeak)).toFixed(1) + "' r='4' fill='#e0a250'/>");
    out.push(svgText(x(P.advancePeak), y(prcShape(P.advancePeak)) - 9, "前移峰 4.05", "#e0a250", "middle", 11));
    out.push("<circle cx='" + x(P.delayPeak).toFixed(1) + "' cy='" + y(prcShape(P.delayPeak)).toFixed(1) + "' r='4' fill='#b28ae0'/>");
    out.push(svgText(x(P.delayPeak), y(prcShape(P.delayPeak)) - 9, "后移峰 19.38", "#b28ae0", "middle", 11));
    if (res.best) {
      var bt = res.best.tau;
      out.push("<circle cx='" + x(bt).toFixed(1) + "' cy='" + y(prcShape(bt)).toFixed(1) + "' r='5' fill='none' stroke='#6fbf8b' stroke-width='2'/>");
      out.push(svgText(x(bt), y(prcShape(bt)) + 16, "最优 τ=" + bt.toFixed(2), "#6fbf8b", "middle", 11));
    }
    [0, 4, 8, 12, 16, 20, 24].forEach(function (t) {
      out.push(svgText(x(t), H - B + 18, t + " h", "#7b8592", "middle", 11));
    });
    out.push(svgText(W - R, H - 4, "τ（距 CBTmin 小时）", "#7b8592", "end", 11));
    $("prcChart").innerHTML = out.join("");
  }

  function renderStep3() {
    var res = solve();
    $("prcTargetPill").textContent = res.ok ? ("目标 " + signed(res.target, 2) + " h") : "无法计算";
    prcChart(res);

    // 反解读数：取最优候选
    var out = "<table>";
    function row(k, v) { out += "<tr><td>" + k + "</td><td><b>" + v + "</b></td></tr>"; }
    row("目标相移", res.ok ? signed(res.target, 2) + " h" : "—");
    if (res.best) {
      var b = res.best;
      var k = Math.abs(res.target) / Math.abs(prcShape(b.tau));
      row("取 τ（最优候选中点）", b.tau.toFixed(2) + " h");
      row("该点最大相移（形状）", signed(prcShape(b.tau), 3) + " h");
      row("所需饱和比 K", fmt(k, 3));
      row("反解剂量 D", fmt(b.dose, 3) + " kEDI·h");
      row("时长 → 照度", b.dur + " min → " + fmt(b.illum, 2) + " kEDI");
      row("预测相移", signed(b.shift, 2) + " h");
    } else {
      row("反解", res.give_reason || "—");
    }
    out += "</table>";
    $("invReadout").innerHTML = out;
    $("invBest").innerHTML = res.best ?
      "<table><tr><td>最优候选</td><td><b>" + res.best.startClock + "–" + res.best.endClock + " · " + res.best.dur + " min</b></td></tr>" +
      "<tr><td>cost</td><td><b>" + fmt(res.best.cost, 4) + "</b></td></tr>" +
      "<tr><td>优先级</td><td><b>cost 最低 = 降序表最后一行</b></td></tr></table>" : "";

    $("prcStats").innerHTML =
      "<span class='stat'>候选总数 <b>" + res.total + "</b></span>" +
      "<span class='stat bad'>硬约束剔除 <b>" + res.rejected.length + "</b></span>" +
      "<span class='stat ok'>通过 <b>" + res.passed.length + "</b></span>" +
      "<span class='stat'>目标 <b>" + (res.ok ? signed(res.target, 2) + " h" : "—") + "</b></span>";

    $("costPill").textContent = "共 " + res.passed.length + " 行 · cost 降序 · 最优在底部";

    // cost 降序
    var desc = res.passed.slice().sort(function (a, b) { return b.cost - a.cost; });
    var th = "<thead><tr><th>#</th><th>时刻</th><th>τ (h)</th><th>时长</th><th>剂量 (kEDI·h)</th><th>照度 (kEDI)</th><th>预测相移 (h)</th><th>cost</th></tr></thead><tbody>";
    desc.forEach(function (c, i) {
      var isBest = res.best && c === res.best;
      th += "<tr" + (isBest ? " class='best'" : "") + ">" +
        "<td>" + (i + 1) + "</td>" +
        "<td>" + c.startClock + "–" + c.endClock + "</td>" +
        "<td class='num'>" + fmt(c.tau, 2) + "</td>" +
        "<td class='num'>" + c.dur + " min</td>" +
        "<td class='num'>" + fmt(c.dose, 3) + "</td>" +
        "<td class='num'>" + fmt(c.illum, 2) + "</td>" +
        "<td class='num'>" + signed(c.shift, 2) + "</td>" +
        "<td class='num'>" + fmt(c.cost, 4) + "</td></tr>";
    });
    th += "</tbody>";
    $("costTable").innerHTML = th;
    $("costNote").innerHTML = res.best ?
      "cost 降序排列：最上方最差，最下方（高亮）最优 = <b>" + res.best.startClock + "–" + res.best.endClock + " · " + res.best.dur + " min</b>，cost <b>" + fmt(res.best.cost, 4) +
      "</b>。硬约束：禁光区（|τ| &lt; 1.7）、无治疗窗（6.7–12.7）、睡眠重叠、后移段距就寝 &lt; 3 h、剂量上限 1.5 kEDI·h。" :
      (res.give_reason || "无可排序候选。");
  }

  /* ---------------- 4 给光方案 + 照护者确认 ---------------- */
  function renderStep4() {
    var res = solve();
    $("planModePill").textContent = MODE_LABELS["maintenance"] || "维持档";
    if (res.give_light && res.best) {
      var b = res.best;
      $("planClock").textContent = b.startClock + " – " + b.endClock;
      $("planSub").textContent = "中点 " + b.clock + " · 预测相移 " + signed(b.shift, 2) + " h";
      $("fDur").textContent = b.dur + " min";
      $("fIllum").textContent = fmt(b.illum, 2) + " kEDI";
      $("fDose").textContent = fmt(b.dose, 2) + " kEDI·h";
      $("fShift").textContent = signed(b.shift, 2) + " h";
      $("planReason").textContent = "三参照加权：d1=" + signed(res.d1, 2) + " d2=" + signed(res.d2, 2) + " d3=" + signed(res.d3, 2) +
        " → 目标相移 " + signed(res.raw, 2) + " h；单日上限 0.5、S2 维持档上限 0.25 → 实际目标 " + signed(res.target, 2) +
        " h；候选按代价排序取最优（" + b.startClock + "–" + b.endClock + " · " + b.dur + " min，预测 " + signed(b.shift, 2) + " h）";
      var cons = [
        "τ = " + fmt(b.tau, 2) + " h（距 CBTmin），位于前移段",
        "|Δφ̂| = " + fmt(Math.abs(b.shift), 2) + " h ≤ 单日上限 0.50 h",
        "脉冲结束距就寝 " + fmt(b.lSleep, 1) + " h ≥ 3.0 h",
        "锚点不确定度 σ_tau = " + fmt(D.phase.sigmaTau, 3) + " h（维持档）",
        "剂量 " + fmt(b.dose, 2) + " kEDI·h ≤ 可执行上限 1.5 kEDI·h"
      ];
      var ol = $("planConstraints");
      ol.innerHTML = "";
      cons.forEach(function (c) { var li = document.createElement("li"); li.textContent = c; ol.appendChild(li); });
    } else {
      $("planClock").textContent = "今日不给光";
      $("planSub").textContent = res.give_reason || "";
      $("fDur").textContent = "—";
      $("fIllum").textContent = "—";
      $("fDose").textContent = "—";
      $("fShift").textContent = "—";
      $("planReason").textContent = res.give_reason || "—";
      $("planConstraints").innerHTML = "";
    }

    $("baselineSummary").textContent = "② 基线纳入：睡眠 " + state.weights.sleep.toFixed(1) + " · 皮温 " + state.weights.thermal.toFixed(1) + " · 活动 " + state.weights.activity.toFixed(1) + "（第 2 步确认）";

    var a = state.accepted;
    var pill = $("confirmPill");
    pill.className = "pill" + (a === true ? " ok" : a === false ? " bad" : "");
    pill.textContent = a === true ? "已确认：执行" : a === false ? "已确认：不执行" : "尚未确认";
    var note = $("confirmNote");
    if (a === true) { note.className = "note ok"; note.textContent = "今天按方案给光。"; }
    else if (a === false) {
      note.className = "note warn";
      note.textContent = "今日不给光" + (state.reason ? "：" + state.reason : "（未写原因）");
    } else { note.className = "note"; note.textContent = ""; }
    $("declineReason").disabled = a !== false;
    if ($("declineReason").value !== (state.reason || "")) $("declineReason").value = state.reason || "";
    $("btnToExec").disabled = a === null;
  }

  /* ---------------- 5 执行层 ---------------- */
  function execCommandHtml(res) {
    if (!res.give_light || !res.best) return "<p class='muted'>不下发指令：今日无给光方案。</p>";
    var b = res.best;
    if (state.accepted !== true) return "<p class='muted'>不下发指令：照护者" + (state.accepted === false ? "选择不执行" : "尚未确认") + "。</p>";
    var autoOff = b.dur + 5;
    return "<div>" + b.startClock + " 起，<b>" + b.dur + " min</b>，<b>" + fmt(b.illum, 2) + " kEDI</b>（晨间：短波富集，含 480 nm 峰）</div>" +
      "<div>60 s 爬坡 → " + b.startClock + "–" + b.endClock + " → " + hhmm(clockToH(b.endClock) + 5 / 60) + " 自动熄灭，冷却 5 min</div>" +
      "<div class='muted'>参数：start_clock=" + b.startClock + " · duration_min=" + b.dur + " · illuminance_kedi=" + fmt(b.illum, 2) +
      " · ramp_seconds=60 · auto_off_min=" + autoOff + " · cooldown_min=5</div>";
  }

  function renderStep5() {
    var res = solve();
    var status, label, cls, note;
    if (!res.give_light) {
      status = "nothing"; label = "无给光方案"; cls = "bad";
      note = res.give_reason || "今日不给光。";
    } else if (state.accepted === true) {
      status = "executed"; label = "已执行"; cls = "ok";
      note = "已按处方给光；时点、剂量与处方一致。";
    } else if (state.accepted === false) {
      status = "deferred"; label = "顺延（不给光）"; cls = "warn";
      note = "今日不给光：照护者选择不执行" + (state.reason ? "（" + state.reason + "）" : "") + "。保持监测，明日复评。";
    } else {
      status = "deferred"; label = "待确认"; cls = "warn";
      note = "照护者尚未确认执行；执行层不下发指令。";
    }
    $("execStatus").className = "exec-status " + cls;
    $("execStatus").innerHTML = "<div class='big'>" + label + "</div><div class='muted'>execution.status = <code>" + status + "</code></div>";
    $("execPill").textContent = status;
    $("execCommand").innerHTML = execCommandHtml(res);
    $("execNote").textContent = note;
    $("exStatus").textContent = status;
    if (res.give_light && res.best) {
      $("exStart").textContent = res.best.startClock;
      $("exDur").textContent = res.best.dur + " min";
      $("exIllum").textContent = fmt(res.best.illum, 2) + " kEDI";
    } else {
      $("exStart").textContent = "—"; $("exDur").textContent = "—"; $("exIllum").textContent = "—";
    }
    $("execPath").textContent = "原始数据 → sensing 基线 → 目标相移 " + (res.ok ? signed(res.target, 2) + " h" : "—") +
      " → PRC 反解" + (res.best ? "（最优 " + res.best.startClock + "–" + res.best.endClock + "）" : "") +
      " → 照护者确认" + (state.accepted === true ? "执行" : state.accepted === false ? "不执行" : "未确认") +
      " → 执行 " + status;
  }

  /* ---------------- 导航 ---------------- */
  function showStep(n) {
    currentStep = n;
    Array.prototype.forEach.call(document.querySelectorAll(".view"), function (sec) {
      sec.hidden = sec.id !== "view-" + ["raw", "baseline", "prc", "plan", "exec"][n - 1];
    });
    Array.prototype.forEach.call(document.querySelectorAll(".sstep"), function (el) {
      var step = Number(el.getAttribute("data-step"));
      el.classList.toggle("is-on", step === n);
      el.classList.toggle("is-done", step < n);
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function unlockSteps() {
    Array.prototype.forEach.call(document.querySelectorAll(".sstep"), function (el) {
      el.classList.remove("is-locked");
    });
  }

  function renderAll() {
    renderRaw();
    renderStep2();
    renderStep3();
    renderStep4();
    renderStep5();
  }

  /* ---------------- 事件 ---------------- */
  $("btnRunSensing").addEventListener("click", runSensing);
  $("btnBackRaw").addEventListener("click", function () { showStep(1); });
  $("btnToPrc").addEventListener("click", function () { sensed = true; renderAll(); showStep(3); });
  $("btnBackBase").addEventListener("click", function () { showStep(2); });
  $("btnToPlan").addEventListener("click", function () { sensed = true; renderAll(); showStep(4); });
  $("btnBackPrc").addEventListener("click", function () { showStep(3); });
  $("btnToExec").addEventListener("click", function () { renderAll(); showStep(5); });
  $("btnBackPlan").addEventListener("click", function () { showStep(4); });
  $("btnRestart").addEventListener("click", function () {
    state = defaultState();
    persist();
    sensed = false;
    renderAll();
    showStep(1);
  });

  $("btnAccept").addEventListener("click", function () {
    state.accepted = true;
    state.reason = null;
    persist();
    renderAll();
  });
  $("btnDecline").addEventListener("click", function () {
    state.accepted = false;
    state.reason = $("declineReason").value || null;
    persist();
    renderAll();
    $("declineReason").focus();
  });
  $("declineReason").addEventListener("input", function () {
    if (state.accepted === false) {
      state.reason = this.value || null;
      persist();
      renderStep4();
      renderStep5();
    }
  });

  $("btnExport").addEventListener("click", function () {
    var res = solve();
    var pc = { accepted: state.accepted === true ? true : (state.accepted === false ? false : null), reason: state.reason || null };
    var rec = {
      schema: "adlight.caregiver-input/2",
      subject: { pid: D.patient.pid, date: D.patient.date },
      plan: res.give_light && res.best ? {
        give_light: true,
        clock: { start: res.best.startClock, end: res.best.endClock, midpoint: res.best.clock },
        dose_kedi_h: Number(fmt(res.best.dose, 3)),
        illuminance_kedi: Number(fmt(res.best.illum, 2)),
        duration_min: res.best.dur,
        target_shift: res.target,
        predicted_shift: res.best.shift,
        mode: "maintenance",
        state: D.state.code,
        reason: $("planReason").textContent
      } : { give_light: false, reason: res.give_reason, state: D.state.code, mode: "maintenance" },
      plan_confirmation: pc,
      normality_hints: D.yesterday.flags.map(function (f) {
        return { date: D.yesterday.date, stream: f.stream, metric: f.label, hint: f.detail, level: f.level };
      }),
      baseline_choice: { weights: { sleep: state.weights.sleep, thermal: state.weights.thermal, activity: state.weights.activity } }
    };
    var blob = new Blob([JSON.stringify(rec, null, 2)], { type: "application/json" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = "caregiver-input-" + D.patient.pid + "-" + D.patient.date + ".json";
    document.body.appendChild(a); a.click(); document.body.removeChild(a);
    URL.revokeObjectURL(url);
  });

  Array.prototype.forEach.call(document.querySelectorAll(".sstep"), function (el) {
    el.addEventListener("click", function () {
      var step = Number(el.getAttribute("data-step"));
      if (step === 1 || sensed) showStep(step);
      else { $("runLog").textContent = "请先点击「运行 sensing 层 → 生成基线」。"; $("runLog").className = "note warn"; }
    });
    el.classList.add("is-locked");
  });

  renderAll();
  showStep(1);
})();
