/* 流程展示演示数据（SYN-001，合成）——展示「清洗 → 基线 → 相位 → 反解 → 过滤 → 给光方案」全链。
 * 仅用于成果展示，不构成任何精度或疗效结论。 */
window.PIPELINE_DATA = {
  patient: { pid: "SYN-001", date: "2026-12-15", label: "示例患者（合成数据）" },

  /* 14 夜原始夜间记录；excluded=true 表示整夜剔除，flags 记原因；channelFlags 表示单通道不计 */
  nights: [
    { date: "12-02", hr: 62, temp: 35.8, act: 820, sleepMid: 2.35, cbt: 3.62, excluded: false, flags: [], channelFlags: [] },
    { date: "12-03", hr: 60, temp: 35.9, act: 790, sleepMid: 2.28, cbt: 3.55, excluded: false, flags: [], channelFlags: [] },
    { date: "12-04", hr: 64, temp: 35.7, act: 860, sleepMid: 2.45, cbt: 3.70, excluded: false, flags: [], channelFlags: [] },
    { date: "12-05", hr: 61, temp: 35.8, act: 810, sleepMid: 2.30, cbt: 3.58, excluded: false, flags: [], channelFlags: [] },
    { date: "12-06", hr: 320, temp: 35.9, act: 800, sleepMid: 2.40, cbt: 3.66, excluded: true, flags: ["静息心率 320 bpm > 250，整夜剔除"], channelFlags: [] },
    { date: "12-07", hr: 63, temp: 36.0, act: 830, sleepMid: 2.22, cbt: 3.52, excluded: false, flags: [], channelFlags: [] },
    { date: "12-08", hr: 65, temp: 35.6, act: 780, sleepMid: 2.34, cbt: 3.61, excluded: false, flags: [], channelFlags: [] },
    { date: "12-09", hr: 62, temp: 35.8, act: 900, sleepMid: 2.20, cbt: 3.48, excluded: false, flags: [], channelFlags: [] },
    { date: "12-10", hr: 64, temp: 48.9, act: 850, sleepMid: 2.38, cbt: 3.64, excluded: true, flags: ["皮温 48.9 °C > 45，整夜剔除"], channelFlags: [] },
    { date: "12-11", hr: 61, temp: 35.8, act: 870, sleepMid: 2.26, cbt: 3.57, excluded: false, flags: [], channelFlags: [] },
    { date: "12-12", hr: 66, temp: 35.9, act: 840, sleepMid: 2.44, cbt: 3.69, excluded: false, flags: [], channelFlags: ["皮温 5 min 跳变 +6.1 °C（尖峰），该夜皮温不计入基线"] },
    { date: "12-13", hr: 62, temp: 35.7, act: 810, sleepMid: 2.33, cbt: 3.60, excluded: false, flags: [], channelFlags: [] },
    { date: "12-14", hr: 63, temp: 35.8, act: 830, sleepMid: 2.27, cbt: 3.55, excluded: false, flags: [], channelFlags: [] },
    { date: "12-15", hr: 62, temp: 35.8, act: 820, sleepMid: 2.22, cbt: 3.54, excluded: false, flags: [], channelFlags: [] }
  ],

  /* 相位输出（取自示例 payload） */
  anchors: {
    behavioral: { clock: 4.446, sigma: 1.45, method: "睡眠中点 2.22 h + 段型修正 ≈ 4.45 h" },
    thermal: [
      { clock: 3.667, sigma: 1.0, method: "DPG 峰 + Δ1 换算" },
      { clock: 3.5, sigma: 0.75, method: "DPG 晨降 − Δ2 换算" }
    ],
    fused: { clock: 3.5, sigma: 0.823, family: "fused", consistent: true, note: "跨族一致性通过（差值 0.95 h ≤ 1.5 h）" }
  },

  /* 反解 / 过滤参数（与 config.py 一致） */
  prc: {
    advancePeak: 4.05, delayPeak: 19.38, sigma: 2.0, windowSigma: 1.0,
    measuredAdvance: 2.32, measuredDelay: 2.70, advanceScale: 0.65, delayScale: 0.44,
    adDiscount: 0.6, d50: 1.0
  },
  planner: {
    gridStepMin: 15,
    durationsMin: [30, 45, 60, 90],
    safetyZone: 1.7,
    deadZone: [6.7, 12.7],
    sleepPadding: 0.5,
    delayToBedtime: 3.0,
    maxExecutableDose: 1.5,
    maxShiftPerDay: 0.5,
    maintenanceCap: 0.25,
    lam: 0.01,
    mu: 0.2,
    ambiguityMargin: 0.05,
    bedtimeNext: 22.0,
    sleepStart: 22.0,
    sleepEnd: 6.0
  },
  cbtmin: 3.5,
  cbtmin_t: 5.5,
  targetShift: -0.25,
  mode: "maintenance",
  state: "S2",
  stateName: "维持",
  phenotype: "延迟型",

  /* 最终方案（由 planner 在裁决后给出） */
  plan: {
    give_light: true,
    start: "07:15",
    end: "07:45",
    midpoint: "07:30",
    duration_min: 30,
    illuminance_kedi: 0.76,
    dose_kedi_h: 0.382,
    predicted_shift: -0.25,
    target_shift: -0.25,
    modeLabel: "维持档",
    reason: "三参照加权：d1=−0.75 d2=+0.00 d3=+1.50 → 目标相移 −0.50 h；维持档上限 0.25 h，候选按代价排序取最优"
  }
};
