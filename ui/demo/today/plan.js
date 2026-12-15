// 由 scripts/export_ui.py 生成，勿手改
// 生成命令：uv run python scripts/export_ui.py --target demo --tendency early --scenario delayed
// 生成日期：2026-12-15
window.TODAY_PLAN = {
  "meta": {
    "version": "0.2.0",
    "generated": "2026-12-15",
    "pid": "SYN-001",
    "nights": 7,
    "use_thermal": true,
    "bed_clock": 22.0,
    "true_cbtmin_clock": 3.5,
    "note": "合成数据仅作管线与下限验证，不得用于精度数字"
  },
  "target": {
    "tendency": "early",
    "requested": "early",
    "cbtmin_clock": 2.75,
    "offset_hours": 0.75,
    "note": "目标基线为 SET 参照（老年常态 03:30），相位差 = 估计 − 基线"
  },
  "anchors": {
    "behavioral": {
      "cbtmin_clock": 4.446,
      "sigma_h": 1.45,
      "family": "behavioral",
      "method": "睡眠中点 2.22 h + (时长/2 − 2) = +2.23 h",
      "notes": [
        "逐夜中点 SD = 0.25 h",
        "固定换算未标定，误差与表型相关"
      ]
    },
    "thermal": [
      {
        "cbtmin_clock": 3.667,
        "sigma_h": 1.0,
        "family": "thermal",
        "method": "DPG 峰 4.17 h + Δ1 1.50 h",
        "notes": [
          "远端 ≥ 25 °C 的可信样本占比 100%",
          "夜间-日间 DPG 差 +4.20 °C（门槛 +0.4）",
          "参考量：12 h 平移相关 r = 0.21，谐波相位差 8.25 h",
          "DPG 峰谷差 6.41 °C"
        ]
      },
      {
        "cbtmin_clock": 3.5,
        "sigma_h": 0.75,
        "family": "thermal",
        "method": "DPG 晨降 6.50 h - Δ2 1.00 h",
        "notes": [
          "晨降沿标志夜间散热窗结束"
        ]
      }
    ],
    "fused": {
      "cbtmin_clock": 3.5,
      "sigma_h": 0.823,
      "family": "fused",
      "consistent": true,
      "notes": [
        "跨族一致性通过（差值 0.95 h ≤ 1.5 h）"
      ]
    }
  },
  "phenotype": {
    "key": "delayed",
    "label": "延迟型",
    "offset_hours": 0.75,
    "reasons": [
      "睡眠效率较本人基线降 ≥ 1 SD 量级",
      "入睡后觉醒超本人 90 分位",
      "昼夜活动振幅较本人基线降 ≥ 1 SD 量级",
      "方向维同时成立，记合并碎片化型"
    ],
    "strategy": "前移：晨间前移窗给光，单日 ≤ 0.5 h"
  },
  "state": {
    "code": "S2",
    "note": "maintenance"
  },
  "degradation": {
    "level": "reduced",
    "note": "σ_tau = 1.517 h，维持档：上限压到 0.25 h，缺失率 18%（仅记录，不触发降级）",
    "factor": 0.5
  },
  "plan": {
    "give_light": true,
    "reason": "三参照加权：d1=+23.25 d2=+0.00 d3=+1.50 → 目标相移 -0.50 h；候选按代价排序取最优（实际目标 -0.25 h，maintenance 模式）",
    "clock": {
      "start": "07:15",
      "end": "07:45",
      "midpoint": "07:30"
    },
    "tau": 4.0,
    "dose_kedi_h": 0.382,
    "duration_min": 30,
    "illuminance_kedi": 0.76,
    "predicted_shift": -0.25,
    "target_shift": -0.25,
    "confidence": 0.962,
    "mode": "maintenance",
    "constraints": [
      "τ = 4.00 h（距 CBTmin），位于前移段",
      "|Δφ̂| = 0.25 h ≤ 单日上限 0.50 h",
      "脉冲结束距就寝 14.2 h ≥ 3.0 h",
      "锚点不确定度 σ_tau = 1.517 h",
      "剂量 0.38 kEDI·h ≤ 可执行上限 1.5 kEDI·h"
    ],
    "alternatives": [
      {
        "clock": "07:30",
        "duration_min": 45,
        "tau": 4.0,
        "dose": 0.38,
        "shift": -0.25,
        "cost": 0.004
      },
      {
        "clock": "07:30",
        "duration_min": 60,
        "tau": 4.0,
        "dose": 0.38,
        "shift": -0.25,
        "cost": 0.004
      },
      {
        "clock": "07:45",
        "duration_min": 30,
        "tau": 4.25,
        "dose": 0.38,
        "shift": -0.25,
        "cost": 0.004
      }
    ]
  },
  "bias_sensitivity": [
    {
      "bias_h": -3.0,
      "give_light": true,
      "clock": "10:30",
      "shift": -0.25,
      "mode": "maintenance"
    },
    {
      "bias_h": -2.0,
      "give_light": true,
      "clock": "09:30",
      "shift": -0.25,
      "mode": "maintenance"
    },
    {
      "bias_h": -1.5,
      "give_light": true,
      "clock": "09:00",
      "shift": -0.25,
      "mode": "maintenance"
    },
    {
      "bias_h": -1.0,
      "give_light": true,
      "clock": "08:30",
      "shift": -0.25,
      "mode": "maintenance"
    },
    {
      "bias_h": -0.5,
      "give_light": true,
      "clock": "08:00",
      "shift": -0.25,
      "mode": "maintenance"
    },
    {
      "bias_h": 0.0,
      "give_light": true,
      "clock": "07:30",
      "shift": -0.25,
      "mode": "maintenance"
    },
    {
      "bias_h": 0.5,
      "give_light": true,
      "clock": "07:15",
      "shift": -0.25,
      "mode": "maintenance"
    },
    {
      "bias_h": 1.0,
      "give_light": true,
      "clock": "07:15",
      "shift": -0.25,
      "mode": "maintenance"
    },
    {
      "bias_h": 1.5,
      "give_light": false,
      "clock": null,
      "shift": null,
      "mode": "maintenance"
    },
    {
      "bias_h": 2.0,
      "give_light": false,
      "clock": null,
      "shift": null,
      "mode": "maintenance"
    },
    {
      "bias_h": 3.0,
      "give_light": false,
      "clock": null,
      "shift": null,
      "mode": "maintenance"
    }
  ],
  "caregiver": {
    "plan_confirmation": {
      "accepted": true,
      "reason": null
    },
    "baseline_choice": {
      "weights": {
        "sleep": 1.0,
        "thermal": 1.0,
        "activity": 1.0
      }
    }
  },
  "execution": {
    "status": "executed",
    "reason": null,
    "command": {
      "start_clock": "07:30",
      "duration_min": 30,
      "illuminance_kedi": 0.76,
      "spectrum": "晨间：短波富集，含 480 nm 峰（黄光滤除）",
      "ramp_seconds": 60,
      "auto_off_min": 35,
      "cooldown_min": 5
    }
  },
  "budget": {
    "bias_h": 1.5,
    "sigma_night_h": 0.82,
    "table": [
      {
        "nights": 1,
        "sigma": 1.711,
        "loss": 0.3065
      },
      {
        "nights": 3,
        "sigma": 1.573,
        "loss": 0.2662
      },
      {
        "nights": 7,
        "sigma": 1.532,
        "loss": 0.2542
      },
      {
        "nights": 14,
        "sigma": 1.516,
        "loss": 0.2497
      },
      {
        "nights": 30,
        "sigma": 1.508,
        "loss": 0.2473
      }
    ],
    "message": "偏倚 1.5 h 已超过 10% 幅度损失的容差（e_max ≈ 0.92 h）：任何夜数都达不到该精度，必须外部标定或换用不共享该偏倚的观测。"
  },
  "curve": [
    {
      "tau": 0.0,
      "clock": 3.5,
      "shift": -0.0,
      "dead": false,
      "safety": true
    },
    {
      "tau": 0.25,
      "clock": 3.75,
      "shift": -0.0046,
      "dead": false,
      "safety": true
    },
    {
      "tau": 0.5,
      "clock": 4.0,
      "shift": -0.022,
      "dead": false,
      "safety": true
    },
    {
      "tau": 0.75,
      "clock": 4.25,
      "shift": -0.0569,
      "dead": false,
      "safety": true
    },
    {
      "tau": 1.0,
      "clock": 4.5,
      "shift": -0.1113,
      "dead": false,
      "safety": true
    },
    {
      "tau": 1.25,
      "clock": 4.75,
      "shift": -0.1841,
      "dead": false,
      "safety": true
    },
    {
      "tau": 1.5,
      "clock": 5.0,
      "shift": -0.2711,
      "dead": false,
      "safety": true
    },
    {
      "tau": 1.75,
      "clock": 5.25,
      "shift": -0.3661,
      "dead": false,
      "safety": false
    },
    {
      "tau": 2.0,
      "clock": 5.5,
      "shift": -0.4627,
      "dead": false,
      "safety": false
    },
    {
      "tau": 2.25,
      "clock": 5.75,
      "shift": -0.5555,
      "dead": false,
      "safety": false
    },
    {
      "tau": 2.5,
      "clock": 6.0,
      "shift": -0.6406,
      "dead": false,
      "safety": false
    },
    {
      "tau": 2.75,
      "clock": 6.25,
      "shift": -0.7158,
      "dead": false,
      "safety": false
    },
    {
      "tau": 3.0,
      "clock": 6.5,
      "shift": -0.7796,
      "dead": false,
      "safety": false
    },
    {
      "tau": 3.25,
      "clock": 6.75,
      "shift": -0.831,
      "dead": false,
      "safety": false
    },
    {
      "tau": 3.5,
      "clock": 7.0,
      "shift": -0.8693,
      "dead": false,
      "safety": false
    },
    {
      "tau": 3.75,
      "clock": 7.25,
      "shift": -0.8939,
      "dead": false,
      "safety": false
    },
    {
      "tau": 4.0,
      "clock": 7.5,
      "shift": -0.9042,
      "dead": false,
      "safety": false
    },
    {
      "tau": 4.25,
      "clock": 7.75,
      "shift": -0.9002,
      "dead": false,
      "safety": false
    },
    {
      "tau": 4.5,
      "clock": 8.0,
      "shift": -0.8821,
      "dead": false,
      "safety": false
    },
    {
      "tau": 4.75,
      "clock": 8.25,
      "shift": -0.851,
      "dead": false,
      "safety": false
    },
    {
      "tau": 5.0,
      "clock": 8.5,
      "shift": -0.8083,
      "dead": false,
      "safety": false
    },
    {
      "tau": 5.25,
      "clock": 8.75,
      "shift": -0.7558,
      "dead": false,
      "safety": false
    },
    {
      "tau": 5.5,
      "clock": 9.0,
      "shift": -0.6957,
      "dead": false,
      "safety": false
    },
    {
      "tau": 5.75,
      "clock": 9.25,
      "shift": -0.6305,
      "dead": false,
      "safety": false
    },
    {
      "tau": 6.0,
      "clock": 9.5,
      "shift": -0.5625,
      "dead": false,
      "safety": false
    },
    {
      "tau": 6.25,
      "clock": 9.75,
      "shift": -0.4941,
      "dead": false,
      "safety": false
    },
    {
      "tau": 6.5,
      "clock": 10.0,
      "shift": -0.4273,
      "dead": false,
      "safety": false
    },
    {
      "tau": 6.75,
      "clock": 10.25,
      "shift": -0.3637,
      "dead": true,
      "safety": false
    },
    {
      "tau": 7.0,
      "clock": 10.5,
      "shift": -0.3049,
      "dead": true,
      "safety": false
    },
    {
      "tau": 7.25,
      "clock": 10.75,
      "shift": -0.2516,
      "dead": true,
      "safety": false
    },
    {
      "tau": 7.5,
      "clock": 11.0,
      "shift": -0.2044,
      "dead": true,
      "safety": false
    },
    {
      "tau": 7.75,
      "clock": 11.25,
      "shift": -0.1634,
      "dead": true,
      "safety": false
    },
    {
      "tau": 8.0,
      "clock": 11.5,
      "shift": -0.1287,
      "dead": true,
      "safety": false
    },
    {
      "tau": 8.25,
      "clock": 11.75,
      "shift": -0.0998,
      "dead": true,
      "safety": false
    },
    {
      "tau": 8.5,
      "clock": 12.0,
      "shift": -0.0761,
      "dead": true,
      "safety": false
    },
    {
      "tau": 8.75,
      "clock": 12.25,
      "shift": -0.0572,
      "dead": true,
      "safety": false
    },
    {
      "tau": 9.0,
      "clock": 12.5,
      "shift": -0.0423,
      "dead": true,
      "safety": false
    },
    {
      "tau": 9.25,
      "clock": 12.75,
      "shift": -0.0308,
      "dead": true,
      "safety": false
    },
    {
      "tau": 9.5,
      "clock": 13.0,
      "shift": -0.0221,
      "dead": true,
      "safety": false
    },
    {
      "tau": 9.75,
      "clock": 13.25,
      "shift": -0.0156,
      "dead": true,
      "safety": false
    },
    {
      "tau": 10.0,
      "clock": 13.5,
      "shift": -0.0108,
      "dead": true,
      "safety": false
    },
    {
      "tau": 10.25,
      "clock": 13.75,
      "shift": -0.0074,
      "dead": true,
      "safety": false
    },
    {
      "tau": 10.5,
      "clock": 14.0,
      "shift": -0.005,
      "dead": true,
      "safety": false
    },
    {
      "tau": 10.75,
      "clock": 14.25,
      "shift": -0.0032,
      "dead": true,
      "safety": false
    },
    {
      "tau": 11.0,
      "clock": 14.5,
      "shift": -0.002,
      "dead": true,
      "safety": false
    },
    {
      "tau": 11.25,
      "clock": 14.75,
      "shift": -0.0012,
      "dead": true,
      "safety": false
    },
    {
      "tau": 11.5,
      "clock": 15.0,
      "shift": -0.0006,
      "dead": true,
      "safety": false
    },
    {
      "tau": 11.75,
      "clock": 15.25,
      "shift": -0.0001,
      "dead": true,
      "safety": false
    },
    {
      "tau": 12.0,
      "clock": 15.5,
      "shift": 0.0005,
      "dead": true,
      "safety": false
    },
    {
      "tau": 12.25,
      "clock": 15.75,
      "shift": 0.001,
      "dead": true,
      "safety": false
    },
    {
      "tau": 12.5,
      "clock": 16.0,
      "shift": 0.0018,
      "dead": true,
      "safety": false
    },
    {
      "tau": 12.75,
      "clock": 16.25,
      "shift": 0.0029,
      "dead": false,
      "safety": false
    },
    {
      "tau": 13.0,
      "clock": 16.5,
      "shift": 0.0044,
      "dead": false,
      "safety": false
    },
    {
      "tau": 13.25,
      "clock": 16.75,
      "shift": 0.0065,
      "dead": false,
      "safety": false
    },
    {
      "tau": 13.5,
      "clock": 17.0,
      "shift": 0.0095,
      "dead": false,
      "safety": false
    },
    {
      "tau": 13.75,
      "clock": 17.25,
      "shift": 0.0136,
      "dead": false,
      "safety": false
    },
    {
      "tau": 14.0,
      "clock": 17.5,
      "shift": 0.0191,
      "dead": false,
      "safety": false
    },
    {
      "tau": 14.25,
      "clock": 17.75,
      "shift": 0.0266,
      "dead": false,
      "safety": false
    },
    {
      "tau": 14.5,
      "clock": 18.0,
      "shift": 0.0363,
      "dead": false,
      "safety": false
    },
    {
      "tau": 14.75,
      "clock": 18.25,
      "shift": 0.0489,
      "dead": false,
      "safety": false
    },
    {
      "tau": 15.0,
      "clock": 18.5,
      "shift": 0.0648,
      "dead": false,
      "safety": false
    },
    {
      "tau": 15.25,
      "clock": 18.75,
      "shift": 0.0845,
      "dead": false,
      "safety": false
    },
    {
      "tau": 15.5,
      "clock": 19.0,
      "shift": 0.1086,
      "dead": false,
      "safety": false
    },
    {
      "tau": 15.75,
      "clock": 19.25,
      "shift": 0.1373,
      "dead": false,
      "safety": false
    },
    {
      "tau": 16.0,
      "clock": 19.5,
      "shift": 0.1709,
      "dead": false,
      "safety": false
    },
    {
      "tau": 16.25,
      "clock": 19.75,
      "shift": 0.2095,
      "dead": false,
      "safety": false
    },
    {
      "tau": 16.5,
      "clock": 20.0,
      "shift": 0.2528,
      "dead": false,
      "safety": false
    },
    {
      "tau": 16.75,
      "clock": 20.25,
      "shift": 0.3002,
      "dead": false,
      "safety": false
    },
    {
      "tau": 17.0,
      "clock": 20.5,
      "shift": 0.3511,
      "dead": false,
      "safety": false
    },
    {
      "tau": 17.25,
      "clock": 20.75,
      "shift": 0.4043,
      "dead": false,
      "safety": false
    },
    {
      "tau": 17.5,
      "clock": 21.0,
      "shift": 0.4582,
      "dead": false,
      "safety": false
    },
    {
      "tau": 17.75,
      "clock": 21.25,
      "shift": 0.5114,
      "dead": false,
      "safety": false
    },
    {
      "tau": 18.0,
      "clock": 21.5,
      "shift": 0.5618,
      "dead": false,
      "safety": false
    },
    {
      "tau": 18.25,
      "clock": 21.75,
      "shift": 0.6076,
      "dead": false,
      "safety": false
    },
    {
      "tau": 18.5,
      "clock": 22.0,
      "shift": 0.647,
      "dead": false,
      "safety": false
    },
    {
      "tau": 18.75,
      "clock": 22.25,
      "shift": 0.6783,
      "dead": false,
      "safety": false
    },
    {
      "tau": 19.0,
      "clock": 22.5,
      "shift": 0.7,
      "dead": false,
      "safety": false
    },
    {
      "tau": 19.25,
      "clock": 22.75,
      "shift": 0.7113,
      "dead": false,
      "safety": false
    },
    {
      "tau": 19.5,
      "clock": 23.0,
      "shift": 0.7115,
      "dead": false,
      "safety": false
    },
    {
      "tau": 19.75,
      "clock": 23.25,
      "shift": 0.7006,
      "dead": false,
      "safety": false
    },
    {
      "tau": 20.0,
      "clock": 23.5,
      "shift": 0.6791,
      "dead": false,
      "safety": false
    },
    {
      "tau": 20.25,
      "clock": 23.75,
      "shift": 0.6479,
      "dead": false,
      "safety": false
    },
    {
      "tau": 20.5,
      "clock": 0.0,
      "shift": 0.608,
      "dead": false,
      "safety": false
    },
    {
      "tau": 20.75,
      "clock": 0.25,
      "shift": 0.5609,
      "dead": false,
      "safety": false
    },
    {
      "tau": 21.0,
      "clock": 0.5,
      "shift": 0.5077,
      "dead": false,
      "safety": false
    },
    {
      "tau": 21.25,
      "clock": 0.75,
      "shift": 0.4499,
      "dead": false,
      "safety": false
    },
    {
      "tau": 21.5,
      "clock": 1.0,
      "shift": 0.3886,
      "dead": false,
      "safety": false
    },
    {
      "tau": 21.75,
      "clock": 1.25,
      "shift": 0.3251,
      "dead": false,
      "safety": false
    },
    {
      "tau": 22.0,
      "clock": 1.5,
      "shift": 0.2613,
      "dead": false,
      "safety": false
    },
    {
      "tau": 22.25,
      "clock": 1.75,
      "shift": 0.1995,
      "dead": false,
      "safety": false
    },
    {
      "tau": 22.5,
      "clock": 2.0,
      "shift": 0.1426,
      "dead": false,
      "safety": true
    },
    {
      "tau": 22.75,
      "clock": 2.25,
      "shift": 0.0934,
      "dead": false,
      "safety": true
    },
    {
      "tau": 23.0,
      "clock": 2.5,
      "shift": 0.0545,
      "dead": false,
      "safety": true
    },
    {
      "tau": 23.25,
      "clock": 2.75,
      "shift": 0.0269,
      "dead": false,
      "safety": true
    },
    {
      "tau": 23.5,
      "clock": 3.0,
      "shift": 0.01,
      "dead": false,
      "safety": true
    },
    {
      "tau": 23.75,
      "clock": 3.25,
      "shift": 0.002,
      "dead": false,
      "safety": true
    }
  ],
  "context": {
    "cbtmin_t": 5.5,
    "sleep_end_t": 8.46,
    "dead_zone": [
      6.7,
      12.7
    ],
    "safety_zone": 1.7,
    "peaks": {
      "advance": 4.05,
      "delay": 19.38
    }
  },
  "config": {
    "prc": {
      "advance_peak": 4.05,
      "delay_peak": 19.38,
      "sigma": 2.0,
      "window_sigma": 1.0,
      "measured_advance": 2.32,
      "measured_delay": 2.7,
      "advance_scale": 0.65,
      "delay_scale": 0.44,
      "ad_discount": 0.6,
      "d50": 1.0
    },
    "anchor": {
      "sigma_behavioral": 1.45,
      "sigma_thermal": 0.6,
      "lag_peak": 1.5,
      "lag_peak_sd": 1.0,
      "lag_fall": 1.0,
      "lag_fall_sd": 0.75,
      "consistency_gap": 1.5,
      "amplitude_gate": 0.8,
      "distal_saturation": 25.0,
      "thermal_direction_gate": 0.4,
      "morning_fall_drop": 0.5,
      "branch_weight": 0.5
    },
    "planner": {
      "grid_step_min": 15,
      "durations_min": [
        30,
        45,
        60,
        90
      ],
      "safety_zone": 1.7,
      "dead_zone": [
        6.7,
        12.7
      ],
      "delay_to_bedtime": 3.0,
      "sleep_padding": 0.5,
      "max_shift_per_day": 0.5,
      "maintenance_cap": 0.25,
      "max_executable_dose": 1.5,
      "lam": 0.01,
      "mu": 0.2,
      "ambiguity_margin": 0.05,
      "bias_robust_width": 1.2,
      "w_fluct": 0.15,
      "w_drift": 0.3,
      "w_target": 0.55,
      "observe_min_nights": 7,
      "drift_threshold_se": 1.0
    },
    "target": {
      "cbtmin_clock_typical": 3.5,
      "cbtmin_clock_early": 2.75,
      "cbtmin_clock_late": 4.25,
      "tendency_tolerance": 0.5
    },
    "safety": {
      "no_data_stop_days": 3,
      "icnirp_note": "光生物安全依赖灯具 IEC 62471 认证；本系统不实现 ICNIRP 2013 逐波长加权计算（已知缺口 4），此字段仅作提醒，不构成数值安全上限。",
      "night_illuminance_cap": 10.0
    },
    "confidence": {
      "bias_upper_by_phenotype": {
        "stable": 1.0,
        "delayed": 1.5,
        "advanced": 1.5,
        "fragmented": 3.0,
        "mixed": 3.0,
        "low_amplitude": 2.0
      },
      "sigma_floor": 0.3
    },
    "ekf": {
      "q_theta": 0.01,
      "q_amp": 1e-05,
      "q_base": 1e-05,
      "r_obs": 0.05,
      "p0_theta": 0.25,
      "p0_amp": 1e-06,
      "p0_base": 1e-06
    }
  },
  "demo": true,
  "schema": "adlight.plan.ui/1",
  "metrics": {
    "sleepMidpointHours": 2.23,
    "sleepEfficiency": null,
    "wasoMinutes": null,
    "napMinutes": null,
    "amplitudeStepsPerHour": null,
    "missingRate": null,
    "baseline": {
      "sleepMidpointHours": null,
      "sleepEfficiency": null
    },
    "nights": 7,
    "note": "仅睡眠中点由 payload 推导（bed_clock + sleep_end_t/2）；其余六指标 assemble 不产出，前端按演示默认值展示并标注「演示」"
  }
};
