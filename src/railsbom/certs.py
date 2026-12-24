"""What certificate lifetimes actually are, read off the wire.

Every argument about certificate automation starts from how long a certificate
lasts, and that number is usually quoted from a policy document. It does not
have to be: a certificate is served by the host that uses it, so the lifetime
in use can be read rather than cited. This module reads it from a declared list
of public hosts, including rail and transport operators, and returns the issued
lifetime and how much of it is left.

Nothing here touches a private key, a private host or anything that is not
already served to any browser that asks.
"""
from __future__ import annotations

import json
import re
import socket
import ssl
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
CACHE = RAW / "certificates.json"

#: Public hosts, chosen for the sectors the question is about. Rail and
#: transport operators first, then hosts whose issuers are known to run short
#: lifetimes, so the spread in the answer is not an artefact of one issuer.
HOSTS = (
    "nationalrail.co.uk",
    "networkrail.co.uk",
    "tfl.gov.uk",
    "scotrail.co.uk",
    "avantiwestcoast.co.uk",
    "lner.co.uk",
    "southeasternrailway.co.uk",
    "thetrainline.com",
    "gov.uk",
    "orr.gov.uk",
    "raib.gov.uk",
    "letsencrypt.org",
    "digicert.com",
    "sectigo.com",
)

#: The CA/Browser Forum's agreed reduction in the maximum lifetime of a public
#: TLS certificate, in days, with the date each step takes effect. Quoted from
#: the ballot, and the point of comparison for everything the fleet model does.
LIFETIME_SCHEDULE = (
    ("2026-03-15", 200),
    ("2027-03-15", 100),
    ("2029-03-15", 47),
)

TIMEOUT = 12.0


@dataclass
class Certificate:
    host: str
    issuer: str
    not_before: str
    not_after: str
    issued_days: float
    remaining_days: float
    error: str | None = None

    def as_dict(self) -> dict:
        return {
            "host": self.host,
            "issuer": self.issuer,
            "not_before": self.not_before,
            "not_after": self.not_after,
            "issued_days": round(self.issued_days, 1),
            "remaining_days": round(self.remaining_days, 1),
            "error": self.error,
        }


def _parse(stamp: str) -> datetime:
    return datetime.strptime(stamp.strip(), "%b %d %H:%M:%S %Y %Z").replace(
        tzinfo=timezone.utc
    )


def read(host: str, port: int = 443) -> Certificate:
    """Read one host's certificate dates and issuer, over a normal handshake."""
    try:
        context = ssl.create_default_context()
        with socket.create_connection((host, port), timeout=TIMEOUT) as raw:
            with context.wrap_socket(raw, server_hostname=host) as wrapped:
                der = wrapped.getpeercert(binary_form=True)
    except Exception as failure:  # a host that will not answer is data too
        return Certificate(host, "", "", "", 0.0, 0.0, error=str(failure)[:120])

    text = subprocess.run(
        ["openssl", "x509", "-inform", "DER", "-noout", "-dates", "-issuer"],
        input=der,
        capture_output=True,
        check=False,
    ).stdout.decode("utf-8", "replace")

    before = re.search(r"notBefore=(.+)", text)
    after = re.search(r"notAfter=(.+)", text)
    issuer = re.search(r"issuer=(.+)", text)
    if not (before and after):
        return Certificate(host, "", "", "", 0.0, 0.0, error="no dates in certificate")

    start = _parse(before.group(1))
    end = _parse(after.group(1))
    now = datetime.now(timezone.utc)
    return Certificate(
        host=host,
        issuer=(issuer.group(1).strip() if issuer else ""),
        not_before=start.isoformat(),
        not_after=end.isoformat(),
        issued_days=(end - start).total_seconds() / 86400.0,
        remaining_days=(end - now).total_seconds() / 86400.0,
    )


def survey(hosts=HOSTS, refresh: bool = False) -> list[Certificate]:
    """Read every host once, and keep the answer so a rerun is not a new scan."""
    if CACHE.exists() and not refresh:
        return [Certificate(**row) for row in json.loads(CACHE.read_text())]
    out = []
    for host in hosts:
        certificate = read(host)
        state = certificate.error or f"{certificate.issued_days:.0f} days"
        print(f"  {host:28s} {state}", flush=True)
        out.append(certificate)
        time.sleep(0.2)
    RAW.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps([c.as_dict() for c in out], indent=2))
    return out


def maximum_lifetime(on: str = "2029-04-01") -> int:
    """The longest certificate the rules allow on a given date."""
    allowed = LIFETIME_SCHEDULE[0][1]
    for effective, days in LIFETIME_SCHEDULE:
        if on >= effective:
            allowed = days
    return allowed
