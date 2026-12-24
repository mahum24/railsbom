"""The wait for a fix is arithmetic over real publication dates."""
from __future__ import annotations

import pytest

from railsbom import patching

DETAILS = {
    "A": {"published": "2024-01-01T00:00:00Z", "severity": 9.8},
    "B": {"published": "2024-06-15T00:00:00Z", "severity": 5.0},
    "C": {"published": "2025-02-02T00:00:00Z", "severity": None},
    "D": {"modified": "2025-02-02T00:00:00Z"},
    "E": {"published": "not a date"},
}


def test_an_advisory_with_no_publication_date_is_left_out():
    out = patching.exposure(DETAILS, safety_share=0.0)
    assert out.advisories == 3


def test_nothing_to_measure_reports_nothing():
    out = patching.exposure({}, safety_share=0.0)
    assert out.advisories == 0
    assert out.median_days == 0


def test_with_no_safety_changes_the_wait_is_the_maintenance_window():
    out = patching.exposure(DETAILS, maintenance_days=28.0, detection_days=1.0, safety_share=0.0)
    assert out.median_days == pytest.approx(28.0)


def test_a_change_needing_certification_waits_for_it():
    without = patching.exposure(DETAILS, safety_share=0.0).mean_days
    everything = patching.exposure(DETAILS, safety_share=1.0).mean_days
    assert everything > without


def test_noticing_faster_cannot_make_the_wait_longer():
    fast = patching.exposure(DETAILS, detection_days=1.0, safety_share=0.0).mean_days
    slow = patching.exposure(DETAILS, detection_days=30.0, safety_share=0.0).mean_days
    assert fast <= slow


def test_the_wait_is_never_shorter_than_noticing_it():
    out = patching.exposure(DETAILS, maintenance_days=7.0, detection_days=90.0, safety_share=0.0)
    assert out.median_days >= 90.0


def test_the_detection_share_is_the_part_noticing_accounts_for():
    out = patching.exposure(DETAILS, maintenance_days=28.0, detection_days=1.0, safety_share=0.0)
    assert out.detection_share_of_exposure == pytest.approx(1.0 / out.mean_days)
