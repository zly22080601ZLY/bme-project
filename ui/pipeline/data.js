/* 流程展示演示数据（SYN-001，合成）——按「原始数据 → sensing 基线 → PRC 反解 → 给光方案 → 执行」的演示链组织。
 * 仅用于成果展示，不构成任何精度或疗效结论。 */
window.PIPELINE_DATA = {
  patient: { pid: "SYN-001", date: "2026-12-15", label: "示例患者（合成数据）" },

  /* 多日历史（12-02 ~ 12-14），用于基线；含 2 夜被有效性门整夜剔除 */
  history: [
    { date: "12-02", hr: 62, temp: 35.8, act: 820, sleepMid: 4.20, missing: 0.02, cbt: 4.20, excluded: false, flags: [] },
    { date: "12-03", hr: 60, temp: 35.9, act: 790, sleepMid: 4.22, missing: 0.02, cbt: 4.22, excluded: false, flags: [] },
    { date: "12-04", hr: 64, temp: 35.7, act: 860, sleepMid: 4.24, missing: 0.03, cbt: 4.24, excluded: false, flags: [] },
    { date: "12-05", hr: 61, temp: 35.8, act: 810, sleepMid: 4.25, missing: 0.02, cbt: 4.25, excluded: false, flags: [] },
    { date: "12-06", hr: 320, temp: 35.9, act: 800, sleepMid: 4.50, missing: 0.04, cbt: 4.50, excluded: true, flags: ["静息心率 320 bpm > 250，整夜剔除"] },
    { date: "12-07", hr: 63, temp: 36.0, act: 830, sleepMid: 4.26, missing: 0.02, cbt: 4.26, excluded: false, flags: [] },
    { date: "12-08", hr: 65, temp: 35.6, act: 780, sleepMid: 4.28, missing: 0.03, cbt: 4.28, excluded: false, flags: [] },
    { date: "12-09", hr: 62, temp: 35.8, act: 900, sleepMid: 4.30, missing: 0.02, cbt: 4.30, excluded: false, flags: [] },
    { date: "12-10", hr: 64, temp: 48.9, act: 850, sleepMid: 4.00, missing: 0.02, cbt: 4.00, excluded: true, flags: ["皮温 48.9 °C > 45，整夜剔除"] },
    { date: "12-11", hr: 61, temp: 35.8, act: 870, sleepMid: 4.18, missing: 0.03, cbt: 4.18, excluded: false, flags: [] },
    { date: "12-12", hr: 66, temp: 35.9, act: 840, sleepMid: 4.23, missing: 0.02, cbt: 4.23, excluded: false, flags: ["皮温 5 min 跳变 +6.1 °C（尖峰，该段剔除）"] },
    { date: "12-13", hr: 62, temp: 35.7, act: 810, sleepMid: 4.27, missing: 0.02, cbt: 4.27, excluded: false, flags: [] },
    { date: "12-14", hr: 63, temp: 35.8, act: 830, sleepMid: 4.29, missing: 0.02, cbt: 4.29, excluded: false, flags: [] }
  ],

  /* 昨日（12-15）三路估计 + 有效性门问题 */
  yesterday: {
    date: "12-15",
    hr: 63,
    temp: 38.9,
    act: 0,
    sleepMid: 3.54,
    missing: 0.18,
    streams: { sleep: 4.25, thermal: 4.20, activity: 4.30 },
    flags: [
      { stream: "sleep", level: "warn", label: "睡眠缺失率 18%", detail: "14 夜窗口缺失率 18%（< 30%，标记不剔除）" },
      { stream: "thermal", level: "bad", label: "皮温尖峰 +6.1 °C", detail: "5 min 跳变 +6.1 °C（> 5 °C/60 min 阈值），该段剔除" },
      { stream: "activity", level: "bad", label: "活动 3 h 零方差", detail: "活动 3 h 零方差（≥ 30 min 判据），该段剔除" }
    ]
  },

  /* 相位输出与参照 */
  phase: {
    est: 3.5,               /* 今日融合估计 CBTmin（钟点 h）：03:30 */
    estSigma: 0.823,
    sigmaTau: 1.517,        /* 锚点总不确定度（维持档判据） */
    targetBaseline: 2.75,   /* 目标基线：02:45（干预前偏早） */
    targetLabel: "目标基线 02:45（早倾向）"
  },
  threeRef: { fluct: 0.15, drift: 0.30, target: 0.55 },
  state: { code: "S2", name: "维持", modeLabel: "维持档", cap: 0.25, maxShift: 0.5 },

  /* PRC 与规划器参数（与 config.py 一致） */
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
    bedClock: 22.0,
    cbtminT: 5.5,
    sleepEnd: 8.46,
    bedtimeNext: 24.0
  }
};
