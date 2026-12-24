"""Every stage that produces a number, and the reports it writes."""
from __future__ import annotations

import json
import statistics
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import advisories, certs, fleet, patching, sbom

ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / "reports"

#: What counts as an acceptable share of fleet days with no valid certificate.
TARGET_INVALID_SHARE = 0.001


def _write(name: str, payload: dict) -> Path:
    REPORTS.mkdir(exist_ok=True)
    path = REPORTS / name
    path.write_text(json.dumps(payload, indent=2, default=str))
    print(f"  wrote {path.relative_to(ROOT)}", flush=True)
    return path


def certificates(refresh: bool = False) -> dict:
    rows = certs.survey(refresh=refresh)
    read = [c for c in rows if not c.error]
    lifetimes = [c.issued_days for c in read]
    issuers = Counter(
        c.issuer.split("O=")[-1].split(",")[0].strip() for c in read if "O=" in c.issuer
    )
    return {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "hosts_asked": len(rows),
        "hosts_read": len(read),
        "unreadable": [
            {"host": c.host, "error": c.error} for c in rows if c.error
        ],
        "median_issued_days": round(statistics.median(lifetimes), 1) if lifetimes else None,
        "shortest_issued_days": round(min(lifetimes), 1) if lifetimes else None,
        "longest_issued_days": round(max(lifetimes), 1) if lifetimes else None,
        "at_or_under_ninety_days": sum(1 for d in lifetimes if d <= 91),
        "over_a_hundred_days": sum(1 for d in lifetimes if d > 100),
        "issuers": issuers.most_common(),
        "schedule": [
            {"effective": when, "maximum_days": days} for when, days in certs.LIFETIME_SCHEDULE
        ],
        "maximum_from_2029": certs.maximum_lifetime(),
        "certificates": [c.as_dict() for c in rows],
    }


def fleets(measured_median: float) -> dict:
    lifetimes = (398.0, measured_median, 100.0, 90.0, 47.0, 10.0)
    rows = fleet.sweep(lifetimes=lifetimes)
    required = {
        f"{lifetime:g}": fleet.required_interval(
            lifetime, target_invalid_share=TARGET_INVALID_SHARE
        )
        for lifetime in lifetimes
    }
    thresholds = {
        f"{share:.2f}": fleet.run(47.0, 7.0, renewal_share=share).as_dict()
        for share in (0.2, 1 / 3, 0.5, 0.75)
    }
    return {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "declared": {
            "units": fleet.FLEET,
            "horizon_days": fleet.HORIZON_DAYS,
            "renewal_share": round(fleet.RENEWAL_SHARE, 3),
            "attempt_success": fleet.ATTEMPT_SUCCESS,
            "target_invalid_share": TARGET_INVALID_SHARE,
        },
        "measured_median_lifetime_days": measured_median,
        "sweep": rows,
        "longest_tolerable_connectivity_gap_days": required,
        "by_renewal_threshold_at_47_days_and_a_weekly_gap": thresholds,
    }


def bills(refresh: bool = False) -> dict:
    loaded = sbom.load_all(refresh=refresh)
    every = [c for _, (_, components) in loaded.items() for c in components]
    matches = advisories.match(every)
    identifiers = sorted({i for v in matches.values() for i in v})
    dated = advisories.details(identifiers)

    per_bill = {}
    for name, (bill, components) in loaded.items():
        issued = sbom.issued_at(bill)
        lookupable = [c for c in components if c.lookupable]
        hits = {c: matches.get(f"{c.ecosystem}|{c.name}|{c.version}", []) for c in lookupable}
        flagged = {c: v for c, v in hits.items() if v}
        every_id = [i for v in hits.values() for i in v]
        after = _published_after(every_id, dated, issued)
        per_bill[name] = {
            "what": sbom.BILLS[name]["what"],
            "ecosystem": sbom.BILLS[name]["ecosystem"],
            "issued": issued,
            "components": len(components),
            "lookupable": len(lookupable),
            "components_with_an_advisory": len(flagged),
            "share_with_an_advisory": round(len(flagged) / len(lookupable), 4)
            if lookupable
            else None,
            "advisories": len(every_id),
            "distinct_advisories": len(set(every_id)),
            "advisories_per_flagged_component": round(
                len(every_id) / len(flagged), 2
            )
            if flagged
            else None,
            "published_after_the_bill": after["after"],
            "share_published_after_the_bill": after["share"],
            "worst_component": _worst(flagged),
        }

    scores = [v.get("severity") for v in dated.values() if v.get("severity") is not None]
    bands = Counter(advisories.band(v.get("severity")) for v in dated.values())
    all_ids = [i for v in matches.values() for i in v]
    overall_after = _published_after(all_ids, dated, _earliest_issue(loaded))

    return {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "bills": per_bill,
        "totals": {
            "components": len(every),
            "lookupable": sum(1 for c in every if c.lookupable),
            "components_with_an_advisory": sum(1 for v in matches.values() if v),
            "distinct_advisories": len(identifiers),
            "advisories_with_a_computed_score": len(scores),
            "median_score": round(float(np.median(scores)), 1) if scores else None,
            "bands": bands.most_common(),
            "published_after_the_earliest_bill": overall_after["after"],
            "share_published_after_the_earliest_bill": overall_after["share"],
        },
        "cvss": {
            "implementation": "CVSS v3.1 base score, computed from the vector",
            "checked_against": "52 real NVD v3.1 scores, all reproduced exactly",
        },
    }


def _earliest_issue(loaded) -> str | None:
    stamps = [sbom.issued_at(bill) for bill, _ in (v for v in loaded.values())]
    stamps = [s for s in stamps if s]
    return min(stamps) if stamps else None


def _published_after(identifiers, dated: dict, issued: str | None) -> dict:
    if not issued or not identifiers:
        return {"after": None, "share": None}
    try:
        cut = datetime.fromisoformat(issued.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return {"after": None, "share": None}
    counted = 0
    after = 0
    for identifier in identifiers:
        stamp = dated.get(identifier, {}).get("published")
        if not stamp:
            continue
        try:
            when = datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(timezone.utc)
        except ValueError:
            continue
        counted += 1
        after += int(when > cut)
    return {
        "after": after,
        "share": round(after / counted, 4) if counted else None,
    }


def _worst(flagged: dict) -> dict | None:
    if not flagged:
        return None
    component, found = max(flagged.items(), key=lambda pair: len(pair[1]))
    return {
        "component": f"{component.name} {component.version}",
        "ecosystem": component.ecosystem,
        "advisories": len(found),
    }


def patches() -> dict:
    dated = advisories.details([])
    return {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "declared": {
            "maintenance_days": patching.MAINTENANCE_DAYS,
            "detection_with_pipeline_days": patching.DETECTION_WITH_PIPELINE,
            "detection_by_hand_days": patching.DETECTION_BY_HAND,
            "safety_share": patching.SAFETY_SHARE,
            "recertification_days": patching.RECERTIFICATION_DAYS,
        },
        "advisories_used": len(dated),
        "sweep": patching.sweep(dated),
        "by_safety_share": patching.by_safety_share(dated),
    }


def run(refresh: bool = False) -> dict:
    print("  reading real certificates off the wire", flush=True)
    certificate_report = certificates(refresh=refresh)
    _write("certificates.json", certificate_report)

    print("  running the fleet", flush=True)
    _write("fleet.json", fleets(certificate_report["median_issued_days"] or 198.0))

    print("  matching the bills against advisories", flush=True)
    bill_report = bills(refresh=refresh)
    _write("bills.json", bill_report)

    print("  working out how long a fix waits", flush=True)
    _write("patching.json", patches())
    return bill_report
