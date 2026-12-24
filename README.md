# RailSBOM

**A certificate on a train expires whether or not the train is anywhere near a
network, and a patch waits for the depot whether or not anyone has noticed it
is needed.**

Every number below is produced by `railsbom run` and written into `reports/`.
This file is generated from those reports, so no figure in it is typed by
hand.

Onboard rail systems are certified, distributed and usually offline, and those
three facts break the two things that keep ordinary fleets secure: automatic
certificate renewal, and patching soon after an advisory lands. This project
measures how badly, using certificates read off the wire, real published bills
of materials, and the real publication dates of the advisories against them.

## What it found

**Rail operators run certificates four times longer than the rules will soon
allow.** Reading 13 public hosts, the median issued lifetime is 198 days, and
7 of them are over 100 days. The CA/Browser Forum's agreed schedule caps a
public certificate at 47 days from March 2029. Nothing here is a criticism of
the operators: 198 days is normal practice today, which is precisely why the
change is a problem worth planning for.

**That cut shrinks the tolerable connectivity gap from 10 days to 3.** With a
198 day certificate a unit can be out of contact for 10 days and the fleet
still spends under a thousandth of its days unable to authenticate. At 47 days
that falls to 3 days, and a unit reachable only weekly puts 68.8% of the fleet
out of certificate at some point in a year. The engineering problem the change
creates is not a better renewal client. It is a guarantee about how often
every unit is reachable.

**Renewing earlier is worth more than any of it.** At a 47 day certificate and
a weekly connectivity gap, renewing when a third of the life remains, which is
what the common clients do, leaves 68.8% of units out of certificate at some
point. Renewing at three quarters remaining takes that to 11.0%. The same
code, the same network, one constant.

**89.3% of the advisories against these components were published after the
bill of materials was issued.** That is 1,173 advisories out of the dated
ones, across 1,376 components in five real published bills. A bill is a
snapshot and the advisories keep arriving for years, which is the whole
argument for a pipeline that keeps asking over a scan that runs once at
release.

**Noticing faster fixes a third of the problem and no more.** With a pipeline
that notices in a day, the mean time a known fault stays in service is 55 days
against 83 by hand, so the pipeline is worth having. But noticing accounts for
only 1.8% of that remaining wait. The rest is the maintenance window and the
certification evidence a change to a safety function needs, and no amount of
monitoring shortens either.

**246 of 1,376 components carry an advisory, and the worst of them carry
dozens.** The median computed severity is 7.2, and the counts by band are 280
high, 270 medium, 149 unscored, 65 critical, 41 low, 1 none. One component in
the identity server bill carries 98 on its own. A list that long is not a work
queue, which is why the exposure model below is about when a fix may be
installed and not about how many there are.

## The certificates

Read over an ordinary handshake from public hosts, no private key and nothing
that is not already served to any browser. One host, raib.gov.uk, could not be
read: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: Hostname
mismatch, certificate is not valid for 'raib.gov.uk. That is reported rather
than dropped, because a certificate that does not match its own host is the
failure mode this project is about.

| host | issuer | issued for, days | remaining, days |
| --- | --- | --- | --- |
| scotrail.co.uk | DigiCert Inc | 199 | 84 |
| southeasternrailway.co.uk | DigiCert Inc | 199 | 149 |
| gov.uk | GlobalSign nv-sa | 199 | 196 |
| orr.gov.uk | GlobalSign nv-sa | 199 | 136 |
| nationalrail.co.uk | Amazon | 198 | 108 |
| avantiwestcoast.co.uk | Amazon | 198 | 181 |
| thetrainline.com | Amazon | 198 | 182 |
| sectigo.com | Sectigo Limited | 91 | 47 |
| networkrail.co.uk | Let's Encrypt | 90 | 35 |
| tfl.gov.uk | Google Trust Services | 90 | 65 |
| lner.co.uk | Let's Encrypt | 90 | 61 |
| letsencrypt.org | Let's Encrypt | 90 | 73 |
| digicert.com | DigiCert | 46 | 33 |

The agreed maximum lifetime falls in steps: 200 days from 2026-03-15, 100 days
from 2027-03-15, 47 days from 2029-03-15.

## The fleet

400 units over 365 days, each starting at a random point in its certificate's
life, each renewing once 33% or less of the life remains, each with an
independent chance of being reachable on any given day and a 5% chance that a
renewal that reaches the authority still fails. One certificate lifetime is
run before counting starts, so a unit that happens to begin nearly expired is
not counted as a failure before it has had a chance.

Connectivity is declared, not measured: no public dataset carries a rail
fleet's link availability. The table is the sweep, so the answer can be read
at whatever the real figure turns out to be. The cell is the share of units
that spend at least one day with no valid certificate.

| certificate, days | tolerable gap | 1 d | 3 d | 7 d | 14 d | 30 d |
| --- | --- | --- | --- | --- | --- | --- |
| 398 | 21 d | 0.0% | 0.0% | 0.0% | 0.0% | 2.2% |
| 198 | 10 d | 0.0% | 0.0% | 0.0% | 2.5% | 28.7% |
| 100 | 7 d | 0.0% | 0.0% | 3.0% | 37.4% | 86.2% |
| 90 | 5 d | 0.0% | 0.0% | 6.2% | 50.7% | 90.6% |
| 47 | 3 d | 0.0% | 3.2% | 68.8% | 99.2% | 100.0% |
| 10 | 1 d | 0.4% | 100.0% | 100.0% | 100.0% | 100.0% |

The tolerable gap column is the longest gap that keeps invalid unit days under
0.1% of all unit days.

## The bills of materials

Five real bills, published by the CycloneDX project for real software across
four package ecosystems. No rail operator publishes the bill for its onboard
software, so these stand in for it, and what is measured is how bills behave.
Components are matched by package URL, so a match is resolved by ecosystem,
name and version, not by a name that happens to collide.

| bill | ecosystem | components | with an advisory | share | advisories | published after the bill |
| --- | --- | --- | --- | --- | --- | --- |
| keycloak-10.0.2 | Maven | 903 | 185 | 20% | 964 | 88% |
| dropwizard-1.3.15 | Maven | 167 | 28 | 17% | 130 | 81% |
| proton-bridge-1.8.0 | Go | 201 | 17 | 8% | 138 | 97% |
| laravel-7.12.0 | Packagist | 62 | 13 | 21% | 71 | - |
| cern-lhc-vdm-editor | npm | 43 | 7 | 16% | 22 | 86% |

One of the five carries no timestamp in its metadata at all, so its advisories
cannot be aged against it. A bill without a date cannot answer the only
question that makes a bill useful later.

Severity is computed from the CVSS v3.1 vector rather than taken as a word,
because databases round the word differently. The implementation was checked
against 52 real NVD v3.1 scores, all reproduced exactly.

## How long a fix waits

Arrivals are the real publication dates of the real advisories above. The
maintenance cadence, the time to notice, the share of changes that touch the
certified safety partition (25%) and the 120 days that certification evidence
takes are declared, and swept. Mean days a known fault stays in service:

| noticed after, days | window 7 d | window 28 d | window 90 d | window 180 d |
| --- | --- | --- | --- | --- |
| 1 | 35 | 55 | 111 | 180 |
| 7 | 37 | 55 | 111 | 180 |
| 30 | 63 | 83 | 111 | 180 |
| 90 | 119 | 139 | 133 | 223 |

## What this does not claim

The bills are not a rail operator's bills, and the components in them are not
the components on a train; what transfers is the behaviour of bills and
advisories, not the inventory. Connectivity, maintenance cadence,
certification time and the share of changes touching a certified partition are
declared and swept, and the report says so wherever they are used. Which
advisories would touch the safety partition is drawn with a fixed seed,
because no public source says. What is measured is the certificate lifetimes
actually in use, the advisories actually published against real components,
and the dates on both.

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

Downloads are cached under `data/raw`, so a rerun asks the network for
nothing.

## Tests

29 tests, aimed at the places where being wrong would be quiet: that the CVSS
score matches the specification including its rounding up, that a vector with
a field missing scores nothing in place of guessing, that a package URL keeps
its Maven group, its npm scope and its Go path, that a component with no
version is not looked up, that a unit always online never goes invalid and one
never online always does, that renewing earlier leaves fewer units invalid,
that an advisory with no publication date is left out, and that noticing
faster can never make the wait longer.

```
.venv/bin/python -m pytest
```

