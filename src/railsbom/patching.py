"""How long a known fault stays on the train, which is not the same as how long
it stays unknown.

Two delays sit between an advisory being published and a fix being in service.
The first is finding out, and a pipeline against the bill of materials shortens
it. The second is being allowed to install, and nothing in a pipeline shortens
that at all: a function certified to a safety integrity level cannot be changed
in service, so its patches wait for a maintenance window, and a change that
touches the certified partition waits for the certification evidence as well.

Which of the two dominates is a measurement and not an opinion. The arrivals
here are the real publication dates of the real advisories matched against the
real bills, so the arrival process is not invented; the windows and the
re-certification share are declared and swept.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np

#: How often the fleet is in a depot where software may be changed, in days.
MAINTENANCE_DAYS = 28

#: Days from an advisory being published to it being noticed, with and without
#: a pipeline watching the bill.
DETECTION_WITH_PIPELINE = 1.0
DETECTION_BY_HAND = 30.0

#: Share of changes that touch the certified safety partition and therefore
#: need certification evidence before they may be installed, and how long that
#: takes. Declared, and swept.
SAFETY_SHARE = 0.25
RECERTIFICATION_DAYS = 120.0


@dataclass
class Exposure:
    advisories: int
    maintenance_days: float
    detection_days: float
    safety_share: float
    median_days: float
    mean_days: float
    worst_days: float
    median_critical_days: float | None
    share_over_a_year: float
    detection_share_of_exposure: float

    def as_dict(self) -> dict:
        return {
            "advisories": self.advisories,
            "maintenance_days": self.maintenance_days,
            "detection_days": self.detection_days,
            "safety_share": self.safety_share,
            "median_exposure_days": round(self.median_days, 1),
            "mean_exposure_days": round(self.mean_days, 1),
            "worst_exposure_days": round(self.worst_days, 1),
            "median_critical_exposure_days": None
            if self.median_critical_days is None
            else round(self.median_critical_days, 1),
            "share_exposed_over_a_year": round(self.share_over_a_year, 4),
            "detection_share_of_exposure": round(self.detection_share_of_exposure, 4),
        }


def _published(details: dict) -> list[tuple[str, datetime, float | None]]:
    rows = []
    for identifier, entry in details.items():
        stamp = entry.get("published")
        if not stamp:
            continue
        try:
            when = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        except ValueError:
            continue
        rows.append((identifier, when.astimezone(timezone.utc), entry.get("severity")))
    return rows


def exposure(
    details: dict,
    maintenance_days: float = MAINTENANCE_DAYS,
    detection_days: float = DETECTION_WITH_PIPELINE,
    safety_share: float = SAFETY_SHARE,
    recertification_days: float = RECERTIFICATION_DAYS,
    seed: int = 0,
) -> Exposure:
    """Days each real advisory would sit on the fleet before it could be fixed.

    The day an advisory is published is taken from the advisory. The day the
    fleet could install the fix is the first maintenance window after it has
    been noticed, plus certification time if the change touches the certified
    partition. Which changes do is drawn with a fixed seed, because no public
    source says which of these advisories would.
    """
    rows = _published(details)
    if not rows:
        return Exposure(0, maintenance_days, detection_days, safety_share, 0, 0, 0, None, 0, 0)

    rng = np.random.default_rng(seed)
    touches_safety = rng.random(size=len(rows)) < safety_share

    days: list[float] = []
    critical: list[float] = []
    for (identifier, when, severity), safety in zip(rows, touches_safety):
        ready = detection_days + (recertification_days if safety else 0.0)
        # The next maintenance window after the fix is ready. Windows are a
        # fixed cadence counted from the advisory's own publication day, which
        # is the memoryless assumption and the one that favours nobody.
        waited = maintenance_days * np.ceil(ready / maintenance_days)
        total = float(max(waited, ready))
        days.append(total)
        if severity is not None and severity >= 9.0:
            critical.append(total)

    array = np.array(days)
    return Exposure(
        advisories=len(days),
        maintenance_days=maintenance_days,
        detection_days=detection_days,
        safety_share=safety_share,
        median_days=float(np.median(array)),
        mean_days=float(array.mean()),
        worst_days=float(array.max()),
        median_critical_days=float(np.median(critical)) if critical else None,
        share_over_a_year=float(np.mean(array > 365.0)),
        detection_share_of_exposure=float(detection_days / array.mean()) if array.mean() else 0.0,
    )


def sweep(details: dict) -> dict:
    """Every combination of how fast it is noticed and how often it can be fixed."""
    out: dict[str, dict] = {}
    for detection in (DETECTION_WITH_PIPELINE, 7.0, DETECTION_BY_HAND, 90.0):
        for window in (7.0, 28.0, 90.0, 180.0):
            out[f"{detection:g}|{window:g}"] = exposure(
                details, maintenance_days=window, detection_days=detection
            ).as_dict()
    return out


def by_safety_share(details: dict) -> dict:
    return {
        f"{share:g}": exposure(details, safety_share=share).as_dict()
        for share in (0.0, 0.1, 0.25, 0.5, 1.0)
    }
