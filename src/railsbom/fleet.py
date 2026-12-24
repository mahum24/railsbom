"""A fleet that is usually offline, and certificates that keep expiring.

A certificate renews itself only if the thing holding it can reach the
authority before the certificate runs out. On a server that is a solved problem
and nobody thinks about it. On a train it is the whole problem: a unit in a
depot siding, a tunnel, or a region with no coverage is simply not there, and
the certificate does not care.

So the quantity that matters is not the certificate lifetime and not the
connectivity interval. It is the two together: how much slack a unit has
between deciding to renew and running out. This model gives each unit a
certificate, a renewal threshold and its own connectivity process, runs a year,
and counts the days the fleet spends unable to authenticate.

Certificate lifetimes come from the survey of real hosts and from the agreed
reduction schedule. Everything about connectivity is declared, because no public
dataset carries a rail fleet's link availability, and every declared number is
swept.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

#: A year of operation, in days.
HORIZON_DAYS = 365

#: Renewal is attempted once the remaining validity falls below this share of
#: the certificate's lifetime. A third is what the common ACME clients use.
RENEWAL_SHARE = 1.0 / 3.0

#: An attempt that reaches the authority still fails sometimes: rate limits,
#: a partial window, a authority outage.
ATTEMPT_SUCCESS = 0.95

#: Units in the modelled fleet.
FLEET = 400


@dataclass
class Outcome:
    lifetime_days: float
    connectivity_interval_days: float
    renewal_share: float
    units: int
    invalid_unit_days: int
    unit_days: int
    units_ever_invalid: int
    worst_unit_invalid_days: int
    mean_renewals_per_unit: float
    mean_slack_days: float
    failed_attempts: int

    @property
    def invalid_share(self) -> float:
        return self.invalid_unit_days / self.unit_days if self.unit_days else 0.0

    @property
    def share_ever_invalid(self) -> float:
        return self.units_ever_invalid / self.units if self.units else 0.0

    def as_dict(self) -> dict:
        return {
            "lifetime_days": self.lifetime_days,
            "connectivity_interval_days": self.connectivity_interval_days,
            "renewal_share": round(self.renewal_share, 3),
            "units": self.units,
            "invalid_share_of_unit_days": round(self.invalid_share, 5),
            "share_of_units_ever_invalid": round(self.share_ever_invalid, 4),
            "worst_unit_invalid_days": self.worst_unit_invalid_days,
            "mean_renewals_per_unit": round(self.mean_renewals_per_unit, 2),
            "mean_slack_days": round(self.mean_slack_days, 2),
            "failed_attempts": self.failed_attempts,
        }


def run(
    lifetime_days: float,
    connectivity_interval_days: float,
    units: int = FLEET,
    horizon_days: int = HORIZON_DAYS,
    renewal_share: float = RENEWAL_SHARE,
    attempt_success: float = ATTEMPT_SUCCESS,
    seed: int = 0,
) -> Outcome:
    """Run the fleet for a year, a day at a time, and count the bad days.

    Each unit starts with its certificate at a uniformly random point in its
    life, because a fleet is not commissioned on one afternoon. Connectivity is
    a Bernoulli day with probability one over the interval, which is the
    memoryless case and the one that gives a renewal scheme the least help.

    One certificate lifetime is run before counting starts. Without it a unit
    that happens to begin with half a day of validity left is counted as a
    failure before it has had a single chance to renew, which measures the
    first line of the simulation and not the renewal scheme.
    """
    rng = np.random.default_rng(seed)
    threshold = lifetime_days * renewal_share
    remaining = rng.uniform(0.0, lifetime_days, size=units)
    invalid_days = np.zeros(units, dtype=int)
    renewals = np.zeros(units, dtype=int)
    slack: list[float] = []
    failed = 0
    chance = min(1.0, 1.0 / max(connectivity_interval_days, 1e-9))

    for day in range(int(lifetime_days) + horizon_days):
        counting = day >= int(lifetime_days)
        remaining -= 1.0
        if counting:
            invalid_days += (remaining <= 0).astype(int)

        wants = remaining <= threshold
        online = rng.random(size=units) < chance
        trying = wants & online
        succeeds = trying & (rng.random(size=units) < attempt_success)
        failed += int(np.sum(trying & ~succeeds))

        if counting:
            for index in np.flatnonzero(succeeds):
                slack.append(float(remaining[index]))
            renewals += succeeds.astype(int)
        remaining = np.where(succeeds, lifetime_days, remaining)

    return Outcome(
        lifetime_days=lifetime_days,
        connectivity_interval_days=connectivity_interval_days,
        renewal_share=renewal_share,
        units=units,
        invalid_unit_days=int(invalid_days.sum()),
        unit_days=units * horizon_days,
        units_ever_invalid=int(np.sum(invalid_days > 0)),
        worst_unit_invalid_days=int(invalid_days.max()) if units else 0,
        mean_renewals_per_unit=float(renewals.mean()) if units else 0.0,
        mean_slack_days=float(np.mean(slack)) if slack else 0.0,
        failed_attempts=failed,
    )


def required_interval(
    lifetime_days: float,
    target_invalid_share: float = 0.001,
    intervals=(1, 2, 3, 5, 7, 10, 14, 21, 30, 45, 60),
    seeds=(0, 1, 2),
    **settings,
) -> float | None:
    """The longest connectivity gap a lifetime can tolerate at a given target.

    This is the number a fleet operator can act on: not how good the renewal
    client is, but how often a unit has to be reachable for the certificate
    regime to hold at all.
    """
    worst_ok = None
    for interval in intervals:
        shares = [
            run(lifetime_days, float(interval), seed=seed, **settings).invalid_share
            for seed in seeds
        ]
        if max(shares) <= target_invalid_share:
            worst_ok = float(interval)
    return worst_ok


def sweep(
    lifetimes=(398.0, 198.0, 100.0, 90.0, 47.0, 10.0),
    intervals=(1.0, 3.0, 7.0, 14.0, 30.0),
    seeds=(0, 1, 2),
    **settings,
) -> dict:
    out: dict[str, dict] = {}
    for lifetime in lifetimes:
        for interval in intervals:
            runs = [run(lifetime, interval, seed=seed, **settings) for seed in seeds]
            shares = [r.invalid_share for r in runs]
            row = runs[0].as_dict()
            row["invalid_share_of_unit_days"] = round(float(np.mean(shares)), 5)
            row["invalid_share_spread"] = round(float(np.std(shares)), 5)
            row["share_of_units_ever_invalid"] = round(
                float(np.mean([r.share_ever_invalid for r in runs])), 4
            )
            out[f"{lifetime:g}|{interval:g}"] = row
    return out
