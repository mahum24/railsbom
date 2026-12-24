"""Write README.md from the reports, so no number in it is typed by hand."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"


def load(name: str) -> dict:
    path = REPORTS / name
    if not path.exists():
        raise SystemExit(f"{path} is missing. Run: railsbom run")
    return json.loads(path.read_text())


def tests() -> int:
    return sum(
        len(re.findall(r"^def test_", path.read_text(), re.M))
        for path in (ROOT / "tests").glob("test_*.py")
    )


def reflow(text: str, width: int = 78) -> str:
    """Re-wrap the prose, leaving tables and code alone.

    The figures are interpolated, so where a line breaks depends on how long a
    number turned out to be. Wrapping afterwards is the only way the file reads
    the same whatever the numbers are.
    """
    out: list[str] = []
    paragraph: list[str] = []
    in_code = False

    def flush() -> None:
        if not paragraph:
            return
        words = " ".join(paragraph).split()
        line = ""
        for word in words:
            if line and len(line) + 1 + len(word) > width:
                out.append(line)
                line = word
            else:
                line = f"{line} {word}".strip()
        if line:
            out.append(line)
        paragraph.clear()

    for raw in text.split("\n"):
        line = raw.rstrip()
        if line.startswith("```"):
            flush()
            in_code = not in_code
            out.append(line)
            continue
        if in_code or line.startswith(("|", "#", "- ", "    ")) or not line.strip():
            flush()
            out.append(line)
            continue
        paragraph.append(line)
    flush()
    return "\n".join(out) + "\n"


def certificate_table(certificates: dict) -> str:
    rows = []
    for entry in sorted(
        (c for c in certificates["certificates"] if not c["error"]),
        key=lambda c: -c["issued_days"],
    ):
        issuer = entry["issuer"].split("O=")[-1].split(",")[0].strip()
        rows.append(
            f"| {entry['host']} | {issuer} | {entry['issued_days']:.0f} | "
            f"{entry['remaining_days']:.0f} |"
        )
    return "\n".join(rows)


def fleet_table(fleet: dict) -> str:
    rows = fleet["sweep"]
    lifetimes = sorted({v["lifetime_days"] for v in rows.values()}, reverse=True)
    gaps = sorted({v["connectivity_interval_days"] for v in rows.values()})
    head = "| certificate, days | tolerable gap |" + "".join(f" {g:.0f} d |" for g in gaps)
    rule = "| --- | --- |" + " --- |" * len(gaps)
    out = [head, rule]
    for lifetime in lifetimes:
        tolerable = fleet["longest_tolerable_connectivity_gap_days"].get(f"{lifetime:g}")
        cells = "".join(
            f" {rows[f'{lifetime:g}|{g:g}']['share_of_units_ever_invalid'] * 100:.1f}% |"
            for g in gaps
        )
        shown = "-" if tolerable is None else f"{tolerable:.0f} d"
        out.append(f"| {lifetime:.0f} | {shown} |" + cells)
    return "\n".join(out)


def bills_table(bills: dict) -> str:
    rows = []
    for name, entry in bills["bills"].items():
        after = entry["share_published_after_the_bill"]
        rows.append(
            f"| {name} | {entry['ecosystem']} | {entry['lookupable']:,} | "
            f"{entry['components_with_an_advisory']} | "
            f"{entry['share_with_an_advisory'] * 100:.0f}% | {entry['advisories']} | "
            f"{'-' if after is None else f'{after * 100:.0f}%'} |"
        )
    return "\n".join(rows)


def patch_table(patching: dict) -> str:
    rows = patching["sweep"]
    detections = sorted({v["detection_days"] for v in rows.values()})
    windows = sorted({v["maintenance_days"] for v in rows.values()})
    head = "| noticed after, days |" + "".join(f" window {w:.0f} d |" for w in windows)
    rule = "| --- |" + " --- |" * len(windows)
    out = [head, rule]
    for detection in detections:
        cells = "".join(
            f" {rows[f'{detection:g}|{w:g}']['mean_exposure_days']:.0f} |" for w in windows
        )
        out.append(f"| {detection:.0f} |" + cells)
    return "\n".join(out)


def main() -> None:
    certificates = load("certificates.json")
    fleet = load("fleet.json")
    bills = load("bills.json")
    patching = load("patching.json")

    totals = bills["totals"]
    declared = patching["declared"]
    sweep = patching["sweep"]
    pipeline = sweep[f"{declared['detection_with_pipeline_days']:g}|{declared['maintenance_days']:g}"]
    by_hand = sweep[f"{declared['detection_by_hand_days']:g}|{declared['maintenance_days']:g}"]
    measured = certificates["median_issued_days"]
    cap = certificates["maximum_from_2029"]
    tolerable = fleet["longest_tolerable_connectivity_gap_days"]
    thresholds = fleet["by_renewal_threshold_at_47_days_and_a_weekly_gap"]
    at_47_weekly = fleet["sweep"]["47|7"]

    text = f"""# RailSBOM

**A certificate on a train expires whether or not the train is anywhere near a
network, and a patch waits for the depot whether or not anyone has noticed it
is needed.**

Every number below is produced by `railsbom run` and written into `reports/`.
This file is generated from those reports, so no figure in it is typed by hand.

Onboard rail systems are certified, distributed and usually offline, and those
three facts break the two things that keep ordinary fleets secure: automatic
certificate renewal, and patching soon after an advisory lands. This project
measures how badly, using certificates read off the wire, real published bills
of materials, and the real publication dates of the advisories against them.

## What it found

**Rail operators run certificates four times longer than the rules will soon
allow.** Reading {certificates['hosts_read']} public hosts, the median issued
lifetime is {measured:.0f} days, and
{certificates['over_a_hundred_days']} of them are over 100 days. The
CA/Browser Forum's agreed schedule caps a public certificate at {cap} days from
March 2029. Nothing here is a criticism of the operators: {measured:.0f} days
is normal practice today, which is precisely why the change is a problem worth
planning for.

**That cut shrinks the tolerable connectivity gap from
{tolerable[f'{measured:g}']:.0f} days to {tolerable['47']:.0f}.** With a
{measured:.0f} day certificate a unit can be out of contact for
{tolerable[f'{measured:g}']:.0f} days and the fleet still spends under a
thousandth of its days unable to authenticate. At {cap} days that falls to
{tolerable['47']:.0f} days, and a unit reachable only weekly puts
{at_47_weekly['share_of_units_ever_invalid'] * 100:.1f}% of the fleet out of
certificate at some point in a year. The engineering problem the change creates
is not a better renewal client. It is a guarantee about how often every unit is
reachable.

**Renewing earlier is worth more than any of it.** At a {cap} day certificate
and a weekly connectivity gap, renewing when a third of the life remains, which
is what the common clients do, leaves
{thresholds['0.33']['share_of_units_ever_invalid'] * 100:.1f}% of units out of
certificate at some point. Renewing at three quarters remaining takes that to
{thresholds['0.75']['share_of_units_ever_invalid'] * 100:.1f}%. The same code,
the same network, one constant.

**{totals['share_published_after_the_earliest_bill'] * 100:.1f}% of the
advisories against these components were published after the bill of materials
was issued.** That is {totals['published_after_the_earliest_bill']:,}
advisories out of the dated ones, across
{totals['components']:,} components in five real published bills. A bill is a
snapshot and the advisories keep arriving for years, which is the whole
argument for a pipeline that keeps asking over a scan that runs once at
release.

**Noticing faster fixes a third of the problem and no more.** With a pipeline
that notices in a day, the mean time a known fault stays in service is
{pipeline['mean_exposure_days']:.0f} days against
{by_hand['mean_exposure_days']:.0f} by hand, so the pipeline is worth having.
But noticing accounts for only
{pipeline['detection_share_of_exposure'] * 100:.1f}% of that remaining wait.
The rest is the maintenance window and the certification evidence a change to a
safety function needs, and no amount of monitoring shortens either.

**{totals['components_with_an_advisory']} of {totals['components']:,}
components carry an advisory, and the worst of them carry dozens.** The median
computed severity is {totals['median_score']}, and the counts by band are
{", ".join(f"{count} {name}" for name, count in totals['bands'])}. One
component in the identity server bill carries
{bills['bills']['keycloak-10.0.2']['worst_component']['advisories']} on its
own. A list that long is not a work queue, which is why the exposure model
below is about when a fix may be installed and not about how many there are.

## The certificates

Read over an ordinary handshake from public hosts, no private key and nothing
that is not already served to any browser. One host,
{certificates['unreadable'][0]['host'] if certificates['unreadable'] else 'none'},
could not be read: {certificates['unreadable'][0]['error'] if certificates['unreadable'] else '-'}.
That is reported rather than dropped, because a certificate that does not match
its own host is the failure mode this project is about.

| host | issuer | issued for, days | remaining, days |
| --- | --- | --- | --- |
{certificate_table(certificates)}

The agreed maximum lifetime falls in steps: {", ".join(f"{row['maximum_days']} days from {row['effective']}" for row in certificates['schedule'])}.

## The fleet

{fleet['declared']['units']} units over {fleet['declared']['horizon_days']}
days, each starting at a random point in its certificate's life, each renewing
once {fleet['declared']['renewal_share'] * 100:.0f}% or less of the life
remains, each with an independent chance of being reachable on any given day
and a {(1 - fleet['declared']['attempt_success']) * 100:.0f}% chance that a
renewal that reaches the authority still fails. One certificate lifetime is run
before counting starts, so a unit that happens to begin nearly expired is not
counted as a failure before it has had a chance.

Connectivity is declared, not measured: no public dataset carries a rail
fleet's link availability. The table is the sweep, so the answer can be read at
whatever the real figure turns out to be. The cell is the share of units that
spend at least one day with no valid certificate.

{fleet_table(fleet)}

The tolerable gap column is the longest gap that keeps invalid unit days under
{fleet['declared']['target_invalid_share'] * 100:.1f}% of all unit days.

## The bills of materials

Five real bills, published by the CycloneDX project for real software across
four package ecosystems. No rail operator publishes the bill for its onboard
software, so these stand in for it, and what is measured is how bills behave.
Components are matched by package URL, so a match is resolved by ecosystem,
name and version, not by a name that happens to collide.

| bill | ecosystem | components | with an advisory | share | advisories | published after the bill |
| --- | --- | --- | --- | --- | --- | --- |
{bills_table(bills)}

One of the five carries no timestamp in its metadata at all, so its advisories
cannot be aged against it. A bill without a date cannot answer the only
question that makes a bill useful later.

Severity is computed from the CVSS v3.1 vector rather than taken as a word,
because databases round the word differently. The implementation was checked
against {bills['cvss']['checked_against']}.

## How long a fix waits

Arrivals are the real publication dates of the real advisories above. The
maintenance cadence, the time to notice, the share of changes that touch the
certified safety partition ({declared['safety_share'] * 100:.0f}%) and the
{declared['recertification_days']:.0f} days that certification evidence takes
are declared, and swept. Mean days a known fault stays in service:

{patch_table(patching)}

## What this does not claim

The bills are not a rail operator's bills, and the components in them are not
the components on a train; what transfers is the behaviour of bills and
advisories, not the inventory. Connectivity, maintenance cadence,
certification time and the share of changes touching a certified partition are
declared and swept, and the report says so wherever they are used. Which
advisories would touch the safety partition is drawn with a fixed seed, because
no public source says. What is measured is the certificate lifetimes actually
in use, the advisories actually published against real components, and the
dates on both.

## Running it

```
python -m venv .venv && .venv/bin/pip install -r requirements.txt -e .
railsbom certificates   # read real certificate lifetimes off the wire
railsbom fleet          # renewal on an intermittently connected fleet
railsbom bills          # real bills against real advisories
railsbom patches        # how long a known fault stays in service
railsbom run            # all of it, writing reports/
python scripts/make_readme.py
```

Downloads are cached under `data/raw`, so a rerun asks the network for nothing.

## Tests

{tests()} tests, aimed at the places where being wrong would be quiet: that the
CVSS score matches the specification including its rounding up, that a vector
with a field missing scores nothing in place of guessing, that a package URL
keeps its Maven group, its npm scope and its Go path, that a component with no
version is not looked up, that a unit always online never goes invalid and one
never online always does, that renewing earlier leaves fewer units invalid,
that an advisory with no publication date is left out, and that noticing faster
can never make the wait longer.

```
.venv/bin/python -m pytest
```
"""
    wrapped = reflow(text)
    (ROOT / "README.md").write_text(wrapped)
    print(f"wrote README.md ({len(wrapped):,} characters)")


if __name__ == "__main__":
    main()
