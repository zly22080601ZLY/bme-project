/* 流程展示（v2）：清洗 → 基线 → 相位 → 反解 → 过滤 → 给光方案 + 照护者两次确认。
 * 纯前端、零依赖；PRC 与硬约束为 config.py / planner.py 的同口径 JS 实现，供演示交互。 */
(function () {
  "use strict";

  var D = window.PIPELINE_DATA;
  if (!D) return;

  var $ = function (id) { return document.getElementById(id); };
  var P = D.prc, PL = D.planner;
  var STREAMS = ["sleep", "thermal", "activity"];
  var STREAM_LABELS = { sleep: "睡眠", thermal: "皮温", activity: "活动" };
  var STORE_KEY = "adlight:pipeline:" + D.patient.pid;

  /* ---------------- 基础工具 ---------------- */
  function wrap24(t) { return ((t % 24) + 24) % 24; }
  function circDist(a, b) {
    var d = Math.abs(wrap24(a - b));
    return Math.min(d, 24 - d);
  }
  function hhmm(h) {
    if (h == null || isNaN(h)) return "—";
    var m = Math.round((((h % 24) + 24) % 24) * 60) % 1440;
    var hh = Math.floor(m / 60), mm = m % 60;
    return (hh < 10 ? "0" : "") + hh + ":" + (mm < 10 ? "0" : "") + mm;
  }
  function fmt(v, d) { return v == null || isNaN(v) ? "—" : Number(v).toFixed(d == null ? 2 : d); }
  function signed(v, d) { return (v >= 0 ? "+" : "") + fmt(v, d == null ? 2 : d); }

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

  /* ---------------- 1 数据清洗 ---------------- */
  var validNights = D.nights.filter(function (n) { return !n.excluded; });

  function renderClean() {
    var stats = $("cleanStats");
    var excluded = D.nights.length - validNights.length;
    stats.innerHTML =
      "<span class='stat'>观测 <b>" + D.nights.length + "</b> 夜</span>" +
      "<span class='stat bad'>整夜剔除 <b>" + excluded + "</b> 夜</span>" +
      "<span class='stat ok'>有效 <b>" + validNights.length + "</b> 夜</span>" +
      "<span class='stat'>阈值 <b>HR 20–250 bpm · 皮温 20–45 °C · 尖峰 5 °C/60 bpm · 零方差 30</b></span>";

    var html = "<thead><tr><th>日期</th><th>静息心率</th><th>皮温 (°C)</th><th>活动</th><th>睡眠中点</th><th>CBTmin 估计</th><th>判定</th></tr></thead><tbody>";
    D.nights.forEach(function (n) {
      var verdict;
      if (n.excluded) {
        verdict = "<span class='bad-tag'>剔除</span> <span class='muted'>" + n.flags.join("；") + "</span>";
      } else if (n.channelFlags && n.channelFlags.length) {
        verdict = "<span class='warn-tag'>标记</span> <span class='muted'>" + n.channelFlags.join("；") + "</span>";
      } else {
        verdict = "<span class='ok-tag'>通过</span>";
      }
      html += "<tr" + (n.excluded ? " style='opacity:.55'" : "") + ">" +
        "<td>" + n.date + "</td>" +
        "<td class='num'>" + n.hr + (n.hr > 250 || n.hr < 20 ? " ✗" : "") + "</td>" +
        "<td class='num'>" + fmt(n.temp, 1) + (n.temp > 45 || n.temp < 20 ? " ✗" : "") + "</td>" +
        "<td class='num'>" + n.act + "</td>" +
        "<td class='num'>" + hhmm(n.sleepMid) + "</td>" +
        "<td class='num'>" + hhmm(n.cbt) + "</td>" +
        "<td>" + verdict + "</td></tr>";
    });
    html += "</tbody>";
    $("cleanTable").innerHTML = html;
    $("cleanResult").innerHTML =
      "清洗结果：<b>" + validNights.length + "</b> 个有效夜（≥7 夜，可建基线）；" +
      "被剔除/标记的夜不会进入基线统计，但保留原始记录供追溯。";
  }

  /* ---------------- 2 基线绘制 ---------------- */
  function quantile(values, q) {
    var s = values.slice().sort(function (a, b) { return a - b; });
    if (!s.length) return null;
    var pos = (s.length - 1) * q, lo = Math.floor(pos), hi = Math.min(lo + 1, s.length - 1), f = pos - lo;
    return s[lo] * (1 - f) + s[hi] * f;
  }

  function renderBaseline() {
    var vals = validNights.map(function (n) { return n.cbt; });
    var q25 = quantile(vals, 0.25), med = quantile(vals, 0.5), q75 = quantile(vals, 0.75);
    var iqr = q75 - q25;

    var stats = $("baselineStats");
    stats.innerHTML =
      "<span class='stat'>有效夜 <b>" + vals.length + "</b></span>" +
      "<span class='stat warn'>中位数 <b>" + hhmm(med) + "</b></span>" +
      "<span class='stat'>IQR <b>" + fmt(iqr, 2) + " h（" + hhmm(q25) + " – " + hhmm(q75) + "）</b></span>" +
      "<span class='stat'>剔除夜 <b>" + (D.nights.length - vals.length) + "</b></span>";

    var W = 900, H = 300, L = 60, R = 20, T = 24, B = 44;
    var lo = Math.min.apply(null, vals.concat(D.nights.map(function (n) { return n.cbt; }))) - 0.25;
    var hi = Math.max.apply(null, vals.concat(D.nights.map(function (n) { return n.cbt; }))) + 0.25;
    var n = D.nights.length;
    function x(i) { return L + (W - L - R) * (n === 1 ? 0.5 : i / (n - 1)); }
    function y(v) { return T + (H - T - B) * (1 - (v - lo) / (hi - lo)); }
    var out = [], g;
    for (g = 0; g <= 4; g++) {
      var gv = lo + (hi - lo) * g / 4;
      out.push("<line x1='" + L + "' y1='" + y(gv).toFixed(1) + "' x2='" + (W - R) + "' y2='" + y(gv).toFixed(1) + "' stroke='#1d2735'/>");
      out.push("<text x='" + (L - 8) + "' y='" + (y(gv) + 4).toFixed(1) + "' text-anchor='end' fill='#7b8592' font-size='11'>" + hhmm(gv) + "</text>");
    }
    out.push("<rect x='" + L + "' y='" + y(q75).toFixed(1) + "' width='" + (W - L - R) + "' height='" + Math.max(1, y(q25) - y(q75)).toFixed(1) + "' fill='rgba(224,162,80,0.12)'/>");
    out.push("<line x1='" + L + "' y1='" + y(med).toFixed(1) + "' x2='" + (W - R) + "' y2='" + y(med).toFixed(1) + "' stroke='#e0a250' stroke-dasharray='5 4' stroke-width='1.5'/>");
    out.push("<text x='" + (W - R) + "' y='" + (y(med) - 6).toFixed(1) + "' text-anchor='end' fill='#e0a250' font-size='11'>中位数 " + hhmm(med) + "</text>");

    D.nights.forEach(function (nn, i) {
      if (i % 2 === 0) {
        out.push("<text x='" + x(i).toFixed(1) + "' y='" + (H - B + 20) + "' text-anchor='middle' fill='#7b8592' font-size='11'>" + nn.date + "</text>");
      }
      if (nn.excluded) {
        out.push("<text x='" + x(i).toFixed(1) + "' y='" + (y(nn.cbt) + 4).toFixed(1) + "' text-anchor='middle' fill='#5c6674' font-size='12'>✕</text>");
        out.push("<title>" + nn.date + " 已剔除：" + nn.flags.join("；") + "</title>");
      } else {
        out.push("<circle cx='" + x(i).toFixed(1) + "' cy='" + y(nn.cbt).toFixed(1) + "' r='4' fill='#e0a250'><title>" + nn.date + " · " + hhmm(nn.cbt) + "</title></circle>");
      }
    });
    $("baselineChart").innerHTML = out.join("");
  }

  /* ---------------- 3 相位输出 ---------------- */
  function renderAnchors() {
    var A = D.anchors;
    function card(title, value, sigma, method, cls) {
      return "<div class='anchor " + (cls || "") + "'>" +
        "<div class='a-k'>" + title + "</div>" +
        "<div class='a-v'>" + value + "</div>" +
        "<div class='a-s'>σ = " + sigma + " h</div>" +
        "<ul><li>" + method + "</li></ul></div>";
    }
    var html = "";
    html += card("行为族（睡眠）", hhmm(A.behavioral.clock), fmt(A.behavioral.sigma, 2), A.behavioral.method);
    A.thermal.forEach(function (t, i) {
      html += card("温度族 " + (i + 1), hhmm(t.clock), fmt(t.sigma, 2), t.method);
    });
    html += "<div class='anchor fused'><div class='a-k'>融合输出 · CBTmin</div>" +
      "<div class='a-v'>" + hhmm(A.fused.clock) + "</div>" +
      "<div class='a-s'>σ_tau = " + fmt(A.fused.sigma, 3) + " h</div>" +
      "<ul><li>" + A.fused.note + "</li><li>按 1/σ² 加权融合，跨族不一致时会进人工/弃权</li></ul></div>";
    $("anchorGrid").innerHTML = html;
  }

  /* ---------------- 4 反解 ---------------- */
  var target = D.targetShift;

  function renderPrcChart() {
    var W = 620, H = 300, L = 48, R = 14, T = 18, B = 40;
    var taus = [], shapes = [], i;
    for (i = 0; i <= 96; i++) {
      var tau = i * 0.25;
      taus.push(tau);
      shapes.push(prcShape(tau));
    }
    var maxAbs = Math.max.apply(null, shapes.map(Math.abs)) * 1.15 || 1;
    var yMin = -maxAbs, yMax = maxAbs;
    function x(t) { return L + (W - L - R) * (t / 24); }
    function y(v) { return T + (H - T - B) * (1 - (v - yMin) / (yMax - yMin)); }
    var out = [], g;

    // 无治疗窗
    out.push("<rect x='" + x(PL.deadZone[0]).toFixed(1) + "' y='" + T + "' width='" + (x(PL.deadZone[1]) - x(PL.deadZone[0])).toFixed(1) + "' height='" + (H - T - B) + "' fill='rgba(255,255,255,0.05)'/>");
    // CBTmin 邻域
    out.push("<rect x='" + x(0).toFixed(1) + "' y='" + T + "' width='" + (x(PL.safetyZone) - x(0)).toFixed(1) + "' height='" + (H - T - B) + "' fill='rgba(106,166,224,0.14)'/>");
    out.push("<rect x='" + x(24 - PL.safetyZone).toFixed(1) + "' y='" + T + "' width='" + (x(24) - x(24 - PL.safetyZone)).toFixed(1) + "' height='" + (H - T - B) + "' fill='rgba(106,166,224,0.14)'/>");

    for (g = 0; g <= 4; g++) {
      var gv = yMin + (yMax - yMin) * g / 4;
      out.push("<line x1='" + L + "' y1='" + y(gv).toFixed(1) + "' x2='" + (W - R) + "' y2='" + y(gv).toFixed(1) + "' stroke='#1d2735'/>");
      out.push("<text x='" + (L - 6) + "' y='" + (y(gv) + 4).toFixed(1) + "' text-anchor='end' fill='#7b8592' font-size='11'>" + signed(gv, 2) + "</text>");
    }
    // 0 线
    out.push("<line x1='" + L + "' y1='" + y(0).toFixed(1) + "' x2='" + (W - R) + "' y2='" + y(0).toFixed(1) + "' stroke='#3a4658'/>");
    // 目标线
    out.push("<line x1='" + L + "' y1='" + y(target).toFixed(1) + "' x2='" + (W - R) + "' y2='" + y(target).toFixed(1) + "' stroke='#6fbf8b' stroke-dasharray='3 3'/>");
    // 曲线
    var pts = taus.map(function (t, j) { return x(t).toFixed(1) + "," + y(shapes[j]).toFixed(1); }).join(" ");
    out.push("<polyline points='" + pts + "' fill='none' stroke='#e0a250' stroke-width='2'/>");

    // 峰与当前方案时点
    var midTau = wrap24(planMidT - D.cbtmin_t);
    out.push("<circle cx='" + x(P.advancePeak).toFixed(1) + "' cy='" + y(prcShape(P.advancePeak)).toFixed(1) + "' r='4' fill='#e0a250'/>");
    out.push("<text x='" + x(P.advancePeak).toFixed(1) + "' y='" + (y(prcShape(P.advancePeak)) - 9).toFixed(1) + "' text-anchor='middle' fill='#e0a250' font-size='11'>前移峰 4.05</text>");
    out.push("<circle cx='" + x(P.delayPeak).toFixed(1) + "' cy='" + y(prcShape(P.delayPeak)).toFixed(1) + "' r='4' fill='#b28ae0'/>");
    out.push("<text x='" + x(P.delayPeak).toFixed(1) + "' y='" + (y(prcShape(P.delayPeak)) - 9).toFixed(1) + "' text-anchor='middle' fill='#b28ae0' font-size='11'>后移峰 19.38</text>");
    out.push("<circle cx='" + x(midTau).toFixed(1) + "' cy='" + y(prcShape(midTau)).toFixed(1) + "' r='5' fill='none' stroke='#6fbf8b' stroke-width='2'/>");
    out.push("<text x='" + x(midTau).toFixed(1) + "' y='" + (y(prcShape(midTau)) + 16).toFixed(1) + "' text-anchor='middle' fill='#6fbf8b' font-size='11'>方案 τ=" + midTau.toFixed(2) + "</text>");
    // x 轴标签
    [0, 4, 8, 12, 16, 20, 24].forEach(function (t) {
      out.push("<text x='" + x(t).toFixed(1) + "' y='" + (H - B + 18) + "' text-anchor='middle' fill='#7b8592' font-size='11'>" + t + " h</text>");
    });
    out.push("<text x='" + (W - R) + "' y='" + (H - 4) + "' text-anchor='end' fill='#7b8592' font-size='11'>τ（距 CBTmin 小时）</text>");
    $("prcChart").innerHTML = out.join("");
  }

  var planMidT = (function () {
    // 方案中点换算回「自就寝起的小时」
    return wrap24(clockToH(D.plan.midpoint) - (PL.bedtimeNext - 24));
  })();
  function clockToH(hhmmStr) {
    var p = String(hhmmStr).split(":");
    return Number(p[0]) + Number(p[1]) / 60;
  }

  function renderInvert() {
    var tau = wrap24(planMidT - D.cbtmin_t);
    var s = prcShape(tau);
    var out = "";
    function row(k, v) { out += "<tr><td>" + k + "</td><td><b>" + v + "</b></td></tr>"; }
    out += "<table>";
    row("取 τ（方案中点）", tau.toFixed(2) + " h");
    row("该点最大相移（形状）", signed(s, 3) + " h");
    row("目标相移", signed(target, 2) + " h");
    if ((s > 0) !== (target > 0) && target !== 0) {
      row("反解", "方向相反 → 该点不可达");
    } else if (target === 0) {
      row("反解", "目标为 0 → 不需要给光");
    } else {
      var k = Math.abs(target) / Math.abs(s);
      var dose = prcInverseDose(tau, target);
      if (dose == null || dose > PL.maxExecutableDose) {
        row("反解", "所需剂量超出可执行上限 → 截断为 " + fmt(PL.maxExecutableDose, 1) + " kEDI·h");
      } else {
        row("所需饱和比 K", fmt(k, 3));
        row("反解剂量 D", fmt(dose, 3) + " kEDI·h");
        row("30 min 对应照度", fmt(dose / 0.5, 2) + " kEDI");
        row("预测相移", signed(prcShift(tau, dose), 2) + " h");
      }
    }
    out += "</table>";
    $("invReadout").innerHTML = out;
    $("targetVal").textContent = signed(target, 2) + " h";
  }

  /* ---------------- 5 排除不合理的 ---------------- */
  function renderFilter() {
    // 简化：bed 钟点 22.0 → 自就寝起 mid 的钟点 = (22 + mid) % 24
    var bedClock = D.sleepBedClock;
    var total = 0, rejected = [], passed = [];
    var step = PL.gridStepMin / 60;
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
      var tau = wrap24(mid - D.cbtmin_t);
      PL.durationsMin.forEach(function (dur) {
        total++;
        var start = mid - dur / 120, end = mid + dur / 120;
        var reasons = [];
        if (circDist(tau, 0) < PL.safetyZone) reasons.push("CBTmin 邻域禁光");
        if (tau >= PL.deadZone[0] && tau <= PL.deadZone[1]) reasons.push("无治疗窗");
        if (overlapsSleep(start, end)) reasons.push("与睡眠重叠");
        var lSleep = PL.bedtimeNext - end;
        if (tau > PL.deadZone[1] && lSleep < PL.delayToBedtime) reasons.push("后移段距就寝 < 3 h");
        if (Math.abs(prcShape(tau)) < 1e-4) reasons.push("该时点相移量可忽略");
        if (reasons.length) {
          rejected.push({ clock: hhmm(wrap24(bedClock + mid)), dur: dur, reasons: reasons });
          return;
        }
        var sMax = prcShape(tau);
        var want = ((sMax > 0) === (target > 0)) ? target : 0;
        var dose = want !== 0 ? prcInverseDose(tau, want) : 0;
        if (dose == null || dose > PL.maxExecutableDose) dose = PL.maxExecutableDose;
        var shift = prcShift(tau, dose);
        var penalty = PL.mu * Math.max(0, PL.delayToBedtime - lSleep);
        var cost = Math.abs(shift - target) + PL.lam * dose + penalty;
        passed.push({
          clock: hhmm(wrap24(bedClock + mid)),
          startClock: hhmm(wrap24(bedClock + start)),
          endClock: hhmm(wrap24(bedClock + end)),
          tau: tau, dur: dur, dose: dose, shift: shift, cost: cost, lSleep: lSleep
        });
      });
    }
    passed.sort(function (a, b) { return a.cost - b.cost; });

    var byReason = {};
    rejected.forEach(function (r) {
      r.reasons.forEach(function (x) { byReason[x] = (byReason[x] || 0) + 1; });
    });
    var order = Object.keys(byReason).sort(function (a, b) { return byReason[b] - byReason[a]; });
    var rhtml = "";
    order.forEach(function (k) {
      rhtml += "<div class='reject-row'><span>" + k + "</span><b>" + byReason[k] + " 个候选</b></div>";
    });
    if (!rhtml) rhtml = "<p class='muted'>没有候选被剔除。</p>";
    $("rejectBreakdown").innerHTML = rhtml;

    $("filterStats").innerHTML =
      "<span class='stat'>候选总数 <b>" + total + "</b></span>" +
      "<span class='stat bad'>硬约束剔除 <b>" + rejected.length + "</b></span>" +
      "<span class='stat ok'>剩余 <b>" + passed.length + "</b></span>" +
      "<span class='stat'>代价 = |shift−target| + 0.01·D + 0.2·距就寝罚项</span>";

    var top = passed.slice(0, 5);
    var th = "<thead><tr><th>时刻</th><th>τ (h)</th><th>时长</th><th>剂量 (kEDI·h)</th><th>预测相移 (h)</th><th>代价</th></tr></thead><tbody>";
    top.forEach(function (c, i) {
      th += "<tr" + (i === 0 ? " style='background:rgba(224,162,80,.10)'" : "") + ">" +
        "<td>" + c.startClock + "–" + c.endClock + "</td><td class='num'>" + fmt(c.tau, 2) + "</td><td class='num'>" + c.dur + " min</td>" +
        "<td class='num'>" + fmt(c.dose, 3) + "</td><td class='num'>" + signed(c.shift, 2) + "</td><td class='num'>" + fmt(c.cost, 4) + "</td></tr>";
    });
    th += "</tbody>";
    $("candidateTable").innerHTML = th;

    // 方案对照（07:15–07:45，30 min）是否在列表中
    var chosen = passed.filter(function (c) {
      return c.startClock === D.plan.start && c.endClock === D.plan.end && c.dur === D.plan.duration_min;
    })[0];
    $("filterNote").innerHTML = "示例方案 <b>07:15–07:45 · 30 min</b> 在代价排序中" +
      (chosen ? "位于第 <b>" + (passed.indexOf(chosen) + 1) + "</b> 位（代价 " + fmt(chosen.cost, 4) + "）" : "未进入前 5 名") +
      "；若最优候选不比「不给光」好 0.05 h 以上、或偏倚区间内不稳定，则弃权不给光。";
  }

  /* ---------------- 6 输出给光方案 + 照护者确认 ---------------- */
  function defaultState() {
    return {
      plan_confirmation: { accepted: null, reason: null },
      baseline_choice: { weights: { sleep: 1, thermal: 1, activity: 1 } }
    };
  }
  var state = (function () {
    var s = defaultState();
    try {
      var raw = localStorage.getItem(STORE_KEY);
      if (raw) {
        var d = JSON.parse(raw);
        if (d && d.plan_confirmation) {
          var a = d.plan_confirmation.accepted;
          s.plan_confirmation = { accepted: a === true ? true : (a === false ? false : null), reason: d.plan_confirmation.reason || null };
        }
        if (d && d.baseline_choice && d.baseline_choice.weights) {
          STREAMS.forEach(function (k) {
            var v = Number(d.baseline_choice.weights[k]);
            s.baseline_choice.weights[k] = isNaN(v) ? 1 : v;
          });
        }
      }
    } catch (e) { /* ignore */ }
    return s;
  })();

  function persist() {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(state)); } catch (e) { /* ignore */ }
  }

  function renderPlan() {
    var p = D.plan;
    $("planModePill").textContent = p.modeLabel;
    $("planClock").textContent = p.start + " – " + p.end;
    $("planSub").textContent = "中点 " + p.midpoint + " · 预测相移 " + signed(p.predicted_shift, 2) + " h";
    $("fDur").textContent = p.duration_min + " min";
    $("fIllum").textContent = fmt(p.illuminance_kedi, 2) + " kEDI";
    $("fDose").textContent = fmt(p.dose_kedi_h, 2) + " kEDI·h";
    $("fShift").textContent = signed(p.predicted_shift, 2) + " h";
    $("planReason").textContent = p.reason;
  }

  function paintConfirm() {
    var a = state.plan_confirmation.accepted;
    var pill = $("confirmPill");
    pill.className = "pill" + (a === true ? " ok" : a === false ? " bad" : "");
    pill.textContent = a === true ? "已确认：执行" : a === false ? "已确认：不执行" : "尚未确认";
    var note = $("confirmNote");
    if (a === true) { note.className = "note ok"; note.textContent = "今天按方案给光。"; }
    else if (a === false) {
      note.className = "note warn";
      note.textContent = "今日不给光" + (state.plan_confirmation.reason ? "：" + state.plan_confirmation.reason : "（未写原因）");
    } else { note.className = "note"; note.textContent = ""; }
    $("declineReason").disabled = a !== false;
    if ($("declineReason").value !== (state.plan_confirmation.reason || "")) {
      $("declineReason").value = state.plan_confirmation.reason || "";
    }
  }

  var WEIGHT_OPTS = [{ v: 1, label: "纳入 1.0" }, { v: 0.5, label: "降权 0.5" }, { v: 0, label: "不纳入 0" }];

  function renderWeights() {
    var box = $("weightGrid");
    box.innerHTML = "";
    STREAMS.forEach(function (k) {
      var cur = Number(state.baseline_choice.weights[k]);
      var wrap = document.createElement("div");
      wrap.className = "weight-box";
      var head = document.createElement("div");
      head.className = "w-head";
      head.innerHTML = "<b>" + STREAM_LABELS[k] + "</b><span>" + cur.toFixed(1) + "</span>";
      wrap.appendChild(head);
      var seg = document.createElement("div");
      seg.className = "seg";
      WEIGHT_OPTS.forEach(function (opt) {
        var b = document.createElement("button");
        b.type = "button";
        b.textContent = opt.label;
        if (Math.abs(cur - opt.v) < 1e-9) b.className = "is-on";
        b.addEventListener("click", function () {
          state.baseline_choice.weights[k] = opt.v;
          persist();
          renderWeights();
          renderBaselineNote();
        });
        seg.appendChild(b);
      });
      wrap.appendChild(seg);
      box.appendChild(wrap);
    });
  }

  function renderBaselineNote() {
    var w = state.baseline_choice.weights;
    $("baselineNote").className = "note";
    $("baselineNote").textContent = "当前权重：" +
      STREAMS.map(function (k) { return STREAM_LABELS[k] + " " + Number(w[k]).toFixed(1); }).join(" · ") +
      "（只影响基线更新，不影响当日执行；权重 0 保留数据但不进基线）";
  }

  function buildRecord() {
    var pc = state.plan_confirmation, w = state.baseline_choice.weights;
    return {
      schema: "adlight.caregiver-input/2",
      subject: { pid: D.patient.pid, date: D.patient.date },
      plan: {
        give_light: !!D.plan.give_light,
        clock: { start: D.plan.start, end: D.plan.end, midpoint: D.plan.midpoint },
        dose_kedi_h: D.plan.dose_kedi_h,
        mode: D.mode,
        state: D.state,
        reason: D.plan.reason
      },
      plan_confirmation: {
        accepted: pc.accepted === true ? true : (pc.accepted === false ? false : null),
        reason: pc.reason || null
      },
      normality_hints: [],
      baseline_choice: { weights: { sleep: w.sleep, thermal: w.thermal, activity: w.activity } }
    };
  }

  $("btnAccept").addEventListener("click", function () {
    state.plan_confirmation = { accepted: true, reason: null };
    persist(); paintConfirm();
  });
  $("btnDecline").addEventListener("click", function () {
    state.plan_confirmation = { accepted: false, reason: $("declineReason").value || null };
    persist(); paintConfirm(); $("declineReason").focus();
  });
  $("declineReason").addEventListener("input", function () {
    if (state.plan_confirmation.accepted === false) {
      state.plan_confirmation.reason = this.value || null;
      persist(); paintConfirm();
    }
  });
  $("btnReset").addEventListener("click", function () {
    state = defaultState();
    persist(); paintConfirm(); renderWeights(); renderBaselineNote();
  });
  $("btnExport").addEventListener("click", function () {
    var blob = new Blob([JSON.stringify(buildRecord(), null, 2)], { type: "application/json" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = "caregiver-input-" + D.patient.pid + "-" + D.patient.date + ".json";
    document.body.appendChild(a); a.click(); document.body.removeChild(a);
    URL.revokeObjectURL(url);
  });
  $("targetSlider").addEventListener("input", function () {
    target = Number(this.value);
    renderPrcChart();
    renderInvert();
    renderFilter();
  });

  /* ---------------- 初始化 ---------------- */
  D.sleepBedClock = PL.bedtimeNext - 24; // 22.0
  renderClean();
  renderBaseline();
  renderAnchors();
  renderPrcChart();
  renderInvert();
  renderFilter();
  renderPlan();
  renderWeights();
  paintConfirm();
  renderBaselineNote();
})();
