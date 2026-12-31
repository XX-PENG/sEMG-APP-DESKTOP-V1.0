from semg_desktop.battery import (
    CRIT_MV,
    DEFAULT_CURVE_MV,
    LEVEL_CRIT,
    LEVEL_HIGH,
    LEVEL_LOW,
    LEVEL_OK,
    LOW_MV,
    format_battery,
    level_from_mv,
    percent_from_mv,
)


def test_unknown_never_reads_as_zero_percent():
    assert percent_from_mv(None) is None
    assert percent_from_mv(0) is None
    assert format_battery(None) == "—"
    assert format_battery(0) == "—"


def test_curve_anchors_are_exact():
    for mv, pct in DEFAULT_CURVE_MV:
        assert percent_from_mv(mv) == pct


def test_clipped_outside_curve():
    assert percent_from_mv(2900) == 0
    assert percent_from_mv(4600) == 100


def test_interpolation_matches_curve_segment_slope():
    # 3600→15%、3700→30%：3640 落在该段 40/100 处 → 15 + 0.4*15 = 21
    assert percent_from_mv(3640) == 21
    # 3700→30%、3850→55%：3760 落在 60/150 处 → 30 + 0.4*25 = 40
    assert percent_from_mv(3760) == 40


def test_percent_monotonic_over_full_range():
    series = [percent_from_mv(mv) for mv in range(3000, 4400, 5)]
    known = [p for p in series if p is not None]
    assert all(b >= a for a, b in zip(known, known[1:]))


def test_levels_line_up_with_firmware_low_battery_threshold():
    assert LOW_MV == 3500  # 传感器 app_task_test.c 的 BATTERY_LOW_THRESHOLD_MV
    assert level_from_mv(CRIT_MV - 1) == LEVEL_CRIT
    assert level_from_mv(CRIT_MV) == LEVEL_LOW
    assert level_from_mv(LOW_MV - 1) == LEVEL_LOW
    assert level_from_mv(LOW_MV) == LEVEL_OK
    assert level_from_mv(3899) == LEVEL_OK
    assert level_from_mv(3900) == LEVEL_HIGH
    assert level_from_mv(None) is None


def test_format_shows_percent_and_voltage():
    assert format_battery(3850) == "55% 3.85V"
