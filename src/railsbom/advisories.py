"""Matching real components against real advisories, and dating the answers.

A bill of materials is a snapshot. The advisories against the things in it are
not: they keep arriving, for years, about versions that were already shipped.
That is the difference between scanning a bill once and running a pipeline
against it, and it is measurable, because every advisory carries the date it
was published and every bill carries the date it was made.

Queries go to OSV, which aggregates the ecosystem advisory databases and takes
a package name, an ecosystem and a version, so a match is version-resolved and
not a name collision. Answers are cached on disk, so a rerun asks nothing.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
MATCHES = RAW / "osv_matches.json"
DETAILS = RAW / "osv_vulns.json"

BATCH_URL = "https://api.osv.dev/v1/querybatch"
VULN_URL = "https://api.osv.dev/v1/vulns"
AGENT = {"User-Agent": "railsbom/1.0 (research data fetch)", "Content-Type": "application/json"}

#: Components per request. OSV takes batches; this keeps each one small enough
#: to retry cheaply.
BATCH = 80

#: Severity bands, by CVSS v3 base score, as the specification defines them.
BANDS = (("critical", 9.0), ("high", 7.0), ("medium", 4.0), ("low", 0.1))


def _key(component) -> str:
    return f"{component.ecosystem}|{component.name}|{component.version}"


def match(components, refresh: bool = False) -> dict[str, list[str]]:
    """Advisory identifiers for every component that can be looked up."""
    cached: dict[str, list[str]] = {}
    if MATCHES.exists() and not refresh:
        cached = json.loads(MATCHES.read_text())

    askable = [c for c in components if c.lookupable]
    pending = [c for c in askable if _key(c) not in cached]
    for start in range(0, len(pending), BATCH):
        chunk = pending[start : start + BATCH]
        response = requests.post(
            BATCH_URL,
            data=json.dumps({"queries": [c.query() for c in chunk]}),
            timeout=180,
            headers=AGENT,
        )
        response.raise_for_status()
        results = response.json().get("results", [])
        for component, result in zip(chunk, results):
            cached[_key(component)] = [v["id"] for v in (result or {}).get("vulns", [])]
        print(
            f"  matched {min(start + BATCH, len(pending)):,} of {len(pending):,} components",
            flush=True,
        )
        time.sleep(0.3)

    RAW.mkdir(parents=True, exist_ok=True)
    MATCHES.write_text(json.dumps(cached, indent=2))
    return {_key(c): cached.get(_key(c), []) for c in askable}


def details(ids, refresh: bool = False) -> dict[str, dict]:
    """The published date and severity of each advisory, fetched once each."""
    cached: dict[str, dict] = {}
    if DETAILS.exists() and not refresh:
        cached = json.loads(DETAILS.read_text())
    wanted = sorted({i for i in ids if i not in cached})
    for number, identifier in enumerate(wanted, start=1):
        try:
            response = requests.get(f"{VULN_URL}/{identifier}", timeout=120, headers=AGENT)
            response.raise_for_status()
            payload = response.json()
        except Exception as failure:
            cached[identifier] = {"error": str(failure)[:100]}
            continue
        cached[identifier] = {
            "published": payload.get("published"),
            "modified": payload.get("modified"),
            "severity": _score(payload),
            "aliases": payload.get("aliases", [])[:4],
            "withdrawn": payload.get("withdrawn"),
        }
        if number % 50 == 0 or number == len(wanted):
            print(f"  dated {number:,} of {len(wanted):,} advisories", flush=True)
            DETAILS.write_text(json.dumps(cached, indent=2))
        time.sleep(0.05)
    RAW.mkdir(parents=True, exist_ok=True)
    DETAILS.write_text(json.dumps(cached, indent=2))
    return cached


def _score(payload: dict) -> float | None:
    """The CVSS base score, read out of the vector rather than trusted as a word."""
    for entry in payload.get("severity", []) or []:
        vector = entry.get("score", "")
        if entry.get("type", "").startswith("CVSS_V3") and vector.startswith("CVSS:3"):
            return _from_vector(vector)
    for ecosystem in (payload.get("database_specific") or {}).get("severity", []) or []:
        return None
    return None


def _from_vector(vector: str) -> float | None:
    """Compute the CVSS v3.1 base score from its vector string.

    Taken straight from the specification's formula. A severity word is a
    rounding of this, and different databases round differently, so the number
    is computed once here and used everywhere.
    """
    weights = {
        "AV": {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2},
        "AC": {"L": 0.77, "H": 0.44},
        "PR": {"N": 0.85, "L": 0.62, "H": 0.27},
        "PR_C": {"N": 0.85, "L": 0.68, "H": 0.50},
        "UI": {"N": 0.85, "R": 0.62},
        "C": {"H": 0.56, "L": 0.22, "N": 0.0},
        "I": {"H": 0.56, "L": 0.22, "N": 0.0},
        "A": {"H": 0.56, "L": 0.22, "N": 0.0},
    }
    parts = dict(
        piece.split(":", 1) for piece in vector.split("/")[1:] if ":" in piece
    )
    try:
        scope_changed = parts["S"] == "C"
        privileges = weights["PR_C" if scope_changed else "PR"][parts["PR"]]
        exploitability = (
            8.22
            * weights["AV"][parts["AV"]]
            * weights["AC"][parts["AC"]]
            * privileges
            * weights["UI"][parts["UI"]]
        )
        impact_base = 1 - (
            (1 - weights["C"][parts["C"]])
            * (1 - weights["I"][parts["I"]])
            * (1 - weights["A"][parts["A"]])
        )
        if scope_changed:
            impact = 7.52 * (impact_base - 0.029) - 3.25 * (impact_base - 0.02) ** 15
        else:
            impact = 6.42 * impact_base
    except KeyError:
        return None
    if impact <= 0:
        return 0.0
    raw = min((1.08 if scope_changed else 1.0) * (impact + exploitability), 10.0)
    # The specification rounds up to one decimal place, which is not the same
    # as rounding to nearest and changes a band boundary.
    return float(int(raw * 10 + 0.99999) / 10)


def band(score: float | None) -> str:
    if score is None:
        return "unscored"
    for name, floor in BANDS:
        if score >= floor:
            return name
    return "none"
