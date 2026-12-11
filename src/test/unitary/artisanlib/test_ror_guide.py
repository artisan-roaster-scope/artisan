"""Unit tests for the RoR guide ("training wheels") closest point computation.

These tests verify closestRoRGuidePoint() in artisanlib.util: given the current roast
state (time since CHARGE, RoR, BT) and First Crack targets (time, RoR, expected BT
temperature), the function returns the achievable FC entry point (t*, r*) closest to the
target under a weighted Euclidean metric, where achievability means that the BT gain up
to FC equals the trapezoid area below a linearly declining (Rao) RoR trajectory.
"""

import pytest

from artisanlib.util import closestRoRGuidePoint


class TestClosestRoRGuidePoint:

    # reference scenario: 5:00 into the roast at 170C with RoR 12 C/min, FC expected at
    # 196C; achievable FC entry points lie on (12 + r*)/2 * u/60 = 26 with u = t* - 300
    T0 = 300.0
    ROR0 = 12.0
    TEMP0 = 170.0
    TEMP_FC = 196.0

    def objective(self, res, t_fc, ror_fc, time_tolerance, ror_tolerance):
        t_star, ror_star = res
        return ((t_star - t_fc)/time_tolerance)**2 + ((ror_star - ror_fc)/ror_tolerance)**2

    def grid_minimum(self, t_fc, ror_fc, time_tolerance, ror_tolerance, points = 500):
        B = 120.0*(self.TEMP_FC - self.TEMP0)
        u_min = B/(2.0*self.ROR0)
        u_max = B/self.ROR0
        us = [u_min + (u_max - u_min)*i/(points-1) for i in range(points)]
        best = None
        for u in us:
            res = (self.T0 + u, B/u - self.ROR0)
            f = self.objective(res, t_fc, ror_fc, time_tolerance, ror_tolerance)
            if best is None or f < best:
                best = f
        return best

    def assert_on_curve(self, res):
        t_star, ror_star = res
        assert t_star > self.T0
        assert 0.0 <= ror_star <= self.ROR0 + 1e-9
        # the BT gain up to FC equals the trapezoid area below the linearly declining RoR
        assert self.TEMP_FC - self.TEMP0 == pytest.approx((self.ROR0 + ror_star)/2.0*(t_star - self.T0)/60.0, rel = 1e-6)

    def test_reachable_target_is_hit_exactly(self):
        # RoR declining linearly from 12 to 16/3 over 180s delivers exactly 26C gain,
        # so the target (8:00, 16/3 C/min) is achievable and must be returned as is
        res = closestRoRGuidePoint(self.T0, self.ROR0, self.TEMP0, self.TEMP_FC, 480.0, 16.0/3.0, 30.0, 1.0)
        assert res is not None
        t_star, ror_star = res
        assert t_star == pytest.approx(480.0, abs = 0.5)
        assert ror_star == pytest.approx(16.0/3.0, abs = 0.01)

    def test_unreachable_early_target_stays_on_curve(self):
        # target 6:00 is too early to be achievable; the result must still be a valid
        # achievable point and (nearly) minimize the weighted distance
        res = closestRoRGuidePoint(self.T0, self.ROR0, self.TEMP0, self.TEMP_FC, 360.0, 4.0, 30.0, 1.0)
        assert res is not None
        self.assert_on_curve(res)
        assert self.objective(res, 360.0, 4.0, 30.0, 1.0) <= self.grid_minimum(360.0, 4.0, 30.0, 1.0) + 1e-6

    def test_result_ror_never_rises(self):
        # a target that would require a rising RoR must be answered with r* <= current RoR
        res = closestRoRGuidePoint(self.T0, self.ROR0, self.TEMP0, self.TEMP_FC, 330.0, 4.0, 10.0, 1.0)
        assert res is not None
        self.assert_on_curve(res)
        assert self.objective(res, 330.0, 4.0, 10.0, 1.0) <= self.grid_minimum(330.0, 4.0, 10.0, 1.0) + 1e-6

    def test_time_tolerance_dominant(self):
        # if the time target is weighted much higher than the RoR target, the returned
        # time is the achievable time closest to the (here too early) target time
        res = closestRoRGuidePoint(self.T0, self.ROR0, self.TEMP0, self.TEMP_FC, 360.0, 4.0, 1.0, 1e6)
        assert res is not None
        t_star, _ = res
        # achievable times span [430, 560]; 6:00 = 360s is before that interval
        assert t_star == pytest.approx(430.0, abs = 0.5)

    def test_ror_tolerance_dominant(self):
        # if the RoR target is weighted much higher than the time target, the returned
        # RoR matches the target RoR as closely as possible
        res = closestRoRGuidePoint(self.T0, self.ROR0, self.TEMP0, self.TEMP_FC, 360.0, 4.0, 1e6, 1.0)
        assert res is not None
        _, ror_star = res
        assert ror_star == pytest.approx(4.0, abs = 0.01)

    def test_target_time_already_passed(self):
        # even if the target time lies in the past, a valid achievable point is returned
        res = closestRoRGuidePoint(self.T0, self.ROR0, self.TEMP0, self.TEMP_FC, 200.0, 4.0, 30.0, 1.0)
        assert res is not None
        self.assert_on_curve(res)

    def test_non_positive_ror_returns_none(self):
        assert closestRoRGuidePoint(self.T0, 0.0, self.TEMP0, self.TEMP_FC, 480.0, 4.0, 30.0, 1.0) is None
        assert closestRoRGuidePoint(self.T0, -3.0, self.TEMP0, self.TEMP_FC, 480.0, 4.0, 30.0, 1.0) is None

    def test_no_temperature_headroom_returns_none(self):
        # already at (or beyond) the expected FC temperature
        assert closestRoRGuidePoint(self.T0, self.ROR0, self.TEMP0, self.TEMP0, 480.0, 4.0, 30.0, 1.0) is None
        assert closestRoRGuidePoint(self.T0, self.ROR0, 200.0, self.TEMP_FC, 480.0, 4.0, 30.0, 1.0) is None

    def test_non_positive_tolerance_returns_none(self):
        assert closestRoRGuidePoint(self.T0, self.ROR0, self.TEMP0, self.TEMP_FC, 480.0, 4.0, 0.0, 1.0) is None
        assert closestRoRGuidePoint(self.T0, self.ROR0, self.TEMP0, self.TEMP_FC, 480.0, 4.0, 30.0, 0.0) is None

    def test_nan_inputs_return_none(self):
        nan = float('nan')
        assert closestRoRGuidePoint(self.T0, nan, self.TEMP0, self.TEMP_FC, 480.0, 4.0, 30.0, 1.0) is None
        assert closestRoRGuidePoint(self.T0, self.ROR0, nan, self.TEMP_FC, 480.0, 4.0, 30.0, 1.0) is None
        assert closestRoRGuidePoint(self.T0, self.ROR0, self.TEMP0, nan, 480.0, 4.0, 30.0, 1.0) is None
        assert closestRoRGuidePoint(self.T0, self.ROR0, self.TEMP0, self.TEMP_FC, nan, 4.0, 30.0, 1.0) is None
        assert closestRoRGuidePoint(self.T0, self.ROR0, self.TEMP0, self.TEMP_FC, 480.0, nan, 30.0, 1.0) is None
        assert closestRoRGuidePoint(self.T0, self.ROR0, self.TEMP0, self.TEMP_FC, 480.0, 4.0, nan, 1.0) is None
        assert closestRoRGuidePoint(self.T0, self.ROR0, self.TEMP0, self.TEMP_FC, 480.0, 4.0, 30.0, nan) is None

    def test_units_are_caller_relative(self):
        # the computation is agnostic to the temperature unit as long as it is consistent;
        # converting everything to F must yield the corresponding F result
        def to_f(t):
            return t*9.0/5.0 + 32.0
        res_c = closestRoRGuidePoint(self.T0, self.ROR0, self.TEMP0, self.TEMP_FC, 480.0, 4.0, 30.0, 1.0)
        res_f = closestRoRGuidePoint(self.T0, self.ROR0*9.0/5.0, to_f(self.TEMP0), to_f(self.TEMP_FC), 480.0, 4.0*9.0/5.0, 30.0, 1.0*9.0/5.0)
        assert res_c is not None
        assert res_f is not None
        assert res_c[0] == pytest.approx(res_f[0], abs = 0.01)
        assert res_c[1]*9.0/5.0 == pytest.approx(res_f[1], abs = 0.01)

    def test_fahrenheit_scenario(self):
        # the reference scenario expressed entirely in F
        res = closestRoRGuidePoint(300.0, 21.6, 338.0, 384.8, 480.0, 7.2, 30.0, 1.8)
        assert res is not None
        t_star, ror_star = res
        assert t_star > 300.0
        assert 0.0 <= ror_star <= 21.6
        assert 384.8 - 338.0 == pytest.approx((21.6 + ror_star)/2.0*(t_star - 300.0)/60.0, rel = 1e-6)
