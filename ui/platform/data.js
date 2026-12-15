/* 照护者平台演示数据（SYN-001，合成）——仅用于演示交互与流程，不构成任何精度/疗效结论。 */
window.PLATFORM_DATA = {
  patient: { pid: "SYN-001", label: "示例患者（合成数据）", date: "2026-12-15" },
  plan: {
    give_light: true,
    start: "07:15",
    end: "07:45",
    midpoint: "07:30",
    duration_min: 30,
    illuminance_kedi: 0.76,
    dose_kedi_h: 0.38,
    predicted_shift: -0.25,
    target_shift: -0.25,
    mode: "maintenance",
    state: "S2",
    state_name: "维持",
    cbtmin_h: 3.5,
    cbtmin_sigma_h: 0.823,
    phenotype: "延迟型",
    phenotype_key: "delayed",
    reason:
      "三参照加权：d1=−0.75 d2=+0.00 d3=+1.50 → 目标相移 −0.50 h；维持档上限 0.25 h，候选按代价排序取最优（实际目标 −0.25 h，maintenance 模式）",
    constraints: [
      "τ = 4.00 h（距 CBTmin），位于前移段",
      "|Δφ̂| = 0.25 h ≤ 单日上限 0.50 h",
      "脉冲结束距就寝 14.2 h ≥ 3.0 h",
      "锚点不确定度 σ_tau = 1.517 h（维持档）",
      "剂量 0.38 kEDI·h ≤ 可执行上限 1.5 kEDI·h"
    ]
  },
  baseline: {
    days: [
      "12-02", "12-03", "12-04", "12-05", "12-06", "12-07", "12-08",
      "12-09", "12-10", "12-11", "12-12", "12-13", "12-14", "12-15"
    ],
    streams: {
      sleep: [3.6, 3.5, 3.7, 3.8, 3.6, 3.9, 3.7, 3.5, 3.8, 3.6, 3.9, 3.7, 3.6, 5.4],
      thermal: [3.5, 3.6, 3.4, 3.5, 3.7, 3.5, 3.6, 3.4, 3.5, 3.6, 3.5, 3.4, 3.6, 3.5],
      activity: [3.8, 3.7, 3.9, 4.0, 3.8, 3.9, 3.7, 3.8, 4.1, 3.9, 3.8, 4.0, 3.7, 3.9]
    }
  },
  hints: [
    {
      date: "2026-12-15",
      stream: "sleep",
      metric: "睡眠效率 SE",
      z: 2.1,
      suggestion: "downweight",
      text: "昨夜睡眠效率较本人基线低 2.1 SD，建议降权"
    },
    {
      date: "2026-12-15",
      stream: "thermal",
      metric: "DPG 峰",
      z: 0.6,
      suggestion: "include",
      text: "皮温通道正常（z = 0.6），建议纳入"
    },
    {
      date: "2026-12-15",
      stream: "activity",
      metric: "日间活动",
      z: 1.4,
      suggestion: "include",
      text: "活动量偏低但未越阈（z = 1.4），建议纳入"
    }
  ]
};
