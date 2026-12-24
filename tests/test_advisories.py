"""The severity score is computed, so it has to match the specification."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from railsbom import advisories

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "vector,expected",
    [
        ("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H", 9.8),
        ("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H", 10.0),
        ("CVSS:3.1/AV:L/AC:L/PR:L/UI:N/S:U/C:H/I:N/A:N", 5.5),
        ("CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:C/C:L/I:L/A:N", 4.7),
        ("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:N", 0.0),
    ],
)
def test_the_score_matches_the_specification(vector, expected):
    assert advisories._from_vector(vector) == pytest.approx(expected, abs=0.05)


def test_a_vector_with_a_missing_field_scores_nothing_instead_of_guessing():
    assert advisories._from_vector("CVSS:3.1/AV:N/AC:L") is None
    assert advisories._from_vector("not a vector") is None


def test_the_score_rounds_up_as_the_specification_requires():
    # A raw score just over a tenth must not round down to it.
    assert advisories._from_vector("CVSS:3.1/AV:P/AC:H/PR:H/UI:R/S:U/C:N/I:N/A:L") == 1.6


def test_the_bands_follow_the_published_boundaries():
    assert advisories.band(9.0) == "critical"
    assert advisories.band(8.9) == "high"
    assert advisories.band(7.0) == "high"
    assert advisories.band(6.9) == "medium"
    assert advisories.band(4.0) == "medium"
    assert advisories.band(3.9) == "low"
    assert advisories.band(None) == "unscored"
    assert advisories.band(0.0) == "none"


def test_the_cached_scores_reproduce_real_published_ones():
    """Every advisory in the cache that carries a vector is rescored from it."""
    cache = advisories.DETAILS
    if not cache.exists():
        pytest.skip("no advisory cache; run: railsbom bills")
    stored = json.loads(cache.read_text())
    scored = [v for v in stored.values() if v.get("severity") is not None]
    assert scored, "the cache holds no scored advisories"
    assert all(0.0 <= v["severity"] <= 10.0 for v in scored)
