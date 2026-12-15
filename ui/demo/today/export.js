/* ==========================================================================
   今日 · 导出
   · 记录：今日指标 + 建议 + 手填/光照 + 操作时间线 → JSON
   · 图表：每张图 → PNG（2×）+ 该图数据 JSON
   ========================================================================== */
(function () {
  "use strict";

  var T = window.TODAY || {};
  var $ = function (id) { return document.getElementById(id); };

  function nowIso() {
    return typeof T.now === "function" ? T.now() : new Date().toISOString();
  }

  function round(n, d) {
    var f = Math.pow(10, d == null ? 1 : d);
    return Math.round(n * f) / f;
  }

  function download(name, blob) {
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 2000);
  }

  function downloadJson(name, obj) {
    download(name, new Blob([JSON.stringify(obj, null, 2)], { type: "application/json;charset=utf-8" }));
  }

  var toastTimer = null;
  function toast(msg) {
    var el = $("toast");
    if (!el) return;
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.hidden = true; }, 2800);
  }

  function slug(s) {
    return String(s).replace(/[\\/:*?"<>|\s]+/g, "-").replace(/^-+|-+$/g, "");
  }

  /* 导出文件名用的日期：优先 plan.date，其次 meta.generated，都没有才用
     本机当前日期。此前 T.date 从未被赋值，文件名恒为 today-export.json。 */
  function planDate() {
    var P = window.TODAY_PLAN || {};
    if (P.plan && P.plan.date) return P.plan.date;
    if (P.meta && P.meta.generated) return P.meta.generated;
    var d = new Date();
    var p2 = function (n) { return (n < 10 ? "0" : "") + n; };
    return d.getFullYear() + "-" + p2(d.getMonth() + 1) + "-" + p2(d.getDate());
  }

  /* ---------------------------------------------------------- 记录 JSON（契约） */
  function buildRecord() {
    var cg = T.caregiver || {};
    var P = window.TODAY_PLAN || {};
    var pl = P.plan || {};
    var pc = cg.plan_confirmation || { accepted: null, reason: null };
    var w = (cg.baseline_choice || {}).weights || {};
    var acc = pc.accepted === true ? true : (pc.accepted === false ? false : null);

    return {
      schema: "adlight.caregiver-input/2",
      subject: { pid: (T.subject || {}).pid || "NA", date: (T.subject || {}).date || "" },
      plan: {
        give_light: !!pl.give_light,
        clock: pl.clock || null,
        dose_kedi_h: pl.dose_kedi_h == null ? null : pl.dose_kedi_h,
        reason: pl.reason || null
      },
      plan_confirmation: { accepted: acc, reason: pc.reason || null },
      normality_hints: P.normality_hints || [],
      baseline_choice: {
        weights: {
          sleep: w.sleep == null ? 1 : Number(w.sleep),
          thermal: w.thermal == null ? 1 : Number(w.thermal),
          activity: w.activity == null ? 1 : Number(w.activity)
        }
      },
      // 以下为本站扩展（契约消费方可忽略）
      _ui: {
        exportedAt: nowIso(),
        metrics: T.metrics || null,
        advice: T.advice || null,
        changes: (T.events || []).slice(0)
      }
    };
  }

  /* ---------------------------------------------------------- 图表 JSON */
  function buildChart() {
    var c = T.chart || null;
    return {
      schema: "bme1101.ops.chart.v1",
      exportedAt: nowIso(),
      title: c ? c.title : "近 15 日 · 睡眠中点",
      unit: "hours（4.15 = 04:09），本地时间",
      dates: c ? c.dates.slice(0) : [],
      series: c ? {
        sleepMidpointHours: c.valuesHours.map(function (v) { return round(v, 2); }),
        baselineHours: c.baselineHours == null ? null : round(c.baselineHours, 2),
        bandHours: c.bandHours ? [round(c.bandHours[0], 2), round(c.bandHours[1], 2)] : null
      } : null
    };
  }

  /* ---------------------------------------------------------- 导出动作 */
  function exportRecord() {
    if (typeof T.logEvent === "function") T.logEvent("export", { kind: "record" });
    var obj = buildRecord();
    var name = "today-" + planDate() + ".json";
    downloadJson(name, obj);
    toast("已导出 " + name + " · " + obj.changes.length + " 条操作记录");
  }

  function svgToPng(svg, base, scale, onReady) {
    scale = scale || 2;
    var vb = svg.viewBox && svg.viewBox.baseVal;
    var w = vb && vb.width ? vb.width : 880;
    var h = vb && vb.height ? vb.height : 360;

    var clone = svg.cloneNode(true);
    clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
    clone.setAttribute("width", w);
    clone.setAttribute("height", h);

    var bg = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    bg.setAttribute("x", vb ? vb.x : 0);
    bg.setAttribute("y", vb ? vb.y : 0);
    bg.setAttribute("width", w);
    bg.setAttribute("height", h);
    bg.setAttribute("fill", "#0a0c10");
    clone.insertBefore(bg, clone.firstChild);

    var xml = new XMLSerializer().serializeToString(clone);
    var img = new Image();
    img.onload = function () {
      var canvas = document.createElement("canvas");
      canvas.width = Math.round(w * scale);
      canvas.height = Math.round(h * scale);
      var ctx = canvas.getContext("2d");
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      canvas.toBlob(function (blob) {
        if (!blob) return;
        if (typeof onReady === "function") { onReady(blob, base); return; }
        download(base + ".png", blob);
      }, "image/png");
    };
    img.onerror = function () { toast("图片渲染失败，请改用截图"); };
    img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(xml);
  }

  function exportCharts() {
    var cards = [].slice.call(document.querySelectorAll(".chart-card"));
    if (!cards.length) { toast("这一页还没有图表"); return; }
    if (typeof T.logEvent === "function") T.logEvent("export", { kind: "charts", count: cards.length });

    cards.forEach(function (card, i) {
      var svg = card.querySelector("svg");
      if (!svg) return;
      var head = card.querySelector("h2");
      var title = head ? head.textContent.trim() : "chart-" + (i + 1);
      var base = "chart-" + (i + 1) + "-" + slug(title) + "-" + planDate();
      svgToPng(svg, base, 2);
      downloadJson(base + ".json", buildChart());
    });

    toast("已导出 " + cards.length + " 张图：PNG（2×）+ JSON");
  }

  var b1 = $("exportRecord");
  var b2 = $("exportCharts");
  if (b1) b1.addEventListener("click", exportRecord);
  if (b2) b2.addEventListener("click", exportCharts);

  window.TODAY_EXPORT = { buildRecord: buildRecord, buildChart: buildChart, svgToPng: svgToPng };
})();
