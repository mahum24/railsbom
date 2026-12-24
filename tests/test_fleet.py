"""The fleet model has to behave the way certificates do."""
from __future__ import annotations

import pytest

from railsbom import fleet


def test_a_unit_that_is_always_online_never_goes_invalid():
    out = fleet.run(90.0, connectivity_interval_days=1.0, attempt_success=1.0, units=200)
    assert out.invalid_share == 0.0
    assert out.units_ever_invalid == 0


def test_a_unit_that_is_never_online_always_goes_invalid():
    out = fleet.run(90.0, connectivity_interval_days=1e9, units=50, horizon_days=200)
    assert out.share_ever_invalid == 1.0
    assert out.mean_renewals_per_unit == 0.0


def test_a_shorter_certificate_is_renewed_more_often():
    long = fleet.run(200.0, 3.0, seed=1)
    short = fleet.run(47.0, 3.0, seed=1)
    assert short.mean_renewals_per_unit > long.mean_renewals_per_unit


def test_a_shorter_certificate_tolerates_a_shorter_gap():
    assert fleet.required_interval(200.0, seeds=(0,)) >= fleet.required_interval(47.0, seeds=(0,))


def test_renewing_earlier_leaves_fewer_units_invalid():
    late = fleet.run(47.0, 7.0, renewal_share=0.2, seed=2)
    early = fleet.run(47.0, 7.0, renewal_share=0.75, seed=2)
    assert early.invalid_share < late.invalid_share


def test_every_unit_day_is_accounted_for():
    out = fleet.run(90.0, 7.0, units=100, horizon_days=365)
    assert out.unit_days == 100 * 365
    assert 0 <= out.invalid_unit_days <= out.unit_days


def test_the_same_seed_gives_the_same_answer():
    assert fleet.run(90.0, 7.0, seed=5).as_dict() == fleet.run(90.0, 7.0, seed=5).as_dict()


def test_a_fleet_of_nobody_reports_nothing():
    out = fleet.run(90.0, 7.0, units=0)
    assert out.invalid_share == 0.0
    assert out.share_ever_invalid == 0.0
