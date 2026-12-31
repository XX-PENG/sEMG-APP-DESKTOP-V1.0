"""电池 mV → 电量百分比映射。

固件只还原到电芯端电压（分压链 250/150，见传感器 app_task_adc.c 的
battery_sample_finish），不换算百分比：百分比依赖电芯型号和放电电流，放在桌面侧
才能改配置而不重刷传感器固件。

电压法 SoC 在 LiPo 中段平台区很钝——默认曲线下 3.70→3.85 V 这 150 mV 只占 30→55%
共 25 个点，即约 0.17 个百分点/mV，30 mV 的分压误差就能挪动 5 个点。因此界面同时保留
mV 原值，百分比只作趋势指示，不当作剩余容量读数。
"""

from __future__ import annotations

# (电芯电压 mV, 电量 %)，必须按电压升序；端点之外按端点截断。
DEFAULT_CURVE_MV: tuple[tuple[int, int], ...] = (
    (3200, 0),
    (3500, 5),
    (3600, 15),
    (3700, 30),
    (3850, 55),
    (4000, 80),
    (4200, 100),
)

# 与传感器固件 app_task_test.c 的 BATTERY_LOW_THRESHOLD_MV 对齐：
# 板子红灯闪的同时界面也变黄，不会出现两处读数互相矛盾。
LOW_MV = 3500
CRIT_MV = 3300

LEVEL_HIGH = "high"
LEVEL_OK = "ok"
LEVEL_LOW = "low"
LEVEL_CRIT = "crit"


def percent_from_mv(mv: int | None, curve: tuple[tuple[int, int], ...] = DEFAULT_CURVE_MV) -> int | None:
    if mv is None or mv <= 0:
        return None
    if mv <= curve[0][0]:
        return curve[0][1]
    if mv >= curve[-1][0]:
        return curve[-1][1]
    for (lo_v, lo_p), (hi_v, hi_p) in zip(curve, curve[1:]):
        if lo_v <= mv <= hi_v:
            span = hi_v - lo_v
            if span <= 0:
                return hi_p
            return lo_p + round((mv - lo_v) * (hi_p - lo_p) / span)
    return None


def level_from_mv(mv: int | None) -> str | None:
    if mv is None or mv <= 0:
        return None
    if mv < CRIT_MV:
        return LEVEL_CRIT
    if mv < LOW_MV:
        return LEVEL_LOW
    if mv < 3900:
        return LEVEL_OK
    return LEVEL_HIGH


def format_battery(mv: int | None, curve: tuple[tuple[int, int], ...] = DEFAULT_CURVE_MV) -> str:
    """表格用文本：未知一律显示「—」，绝不显示 0%。"""
    pct = percent_from_mv(mv, curve)
    if pct is None:
        return "—"
    return f"{pct}% {mv / 1000.0:.2f}V"
