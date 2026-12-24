"""Real software bills of materials, parsed into things that can be looked up.

A bill of materials is only useful if every line in it can be turned into a
question an advisory database will answer. In practice much of it cannot: a
component with no package URL, or one with a name and no version, has nothing
to match against, and counting those is the first honest measurement anyone
can make about an SBOM.

The bills used here are real ones, published by the CycloneDX project for real
software: an identity and access server, a desktop mail bridge, a PHP
framework, a web client and a piece of scientific instrumentation software.
They span four package ecosystems. No rail operator publishes the bill for its
onboard software, so these stand in for it, and the measurements made on them
are about how bills behave, not about any operator's fleet.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

import requests

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
BASE = "https://raw.githubusercontent.com/CycloneDX/bom-examples/master/SBOM"
AGENT = {"User-Agent": "railsbom/1.0 (research data fetch)"}

#: The bills, with what each one is, so the report can say what it measured.
BILLS = {
    "keycloak-10.0.2": {
        "path": "keycloak-10.0.2/bom.json",
        "what": "identity and access management server",
        "ecosystem": "Maven",
    },
    "dropwizard-1.3.15": {
        "path": "dropwizard-1.3.15/bom.json",
        "what": "Java service framework",
        "ecosystem": "Maven",
    },
    "proton-bridge-1.8.0": {
        "path": "proton-bridge/proton-bridge-v1.8.0.bom.json",
        "what": "desktop mail bridge",
        "ecosystem": "Go",
    },
    "laravel-7.12.0": {
        "path": "laravel-7.12.0/bom.1.4.json",
        "what": "PHP web framework",
        "ecosystem": "Packagist",
    },
    "cern-lhc-vdm-editor": {
        "path": "cern-lhc-vdm-editor-e564943/bom.json",
        "what": "accelerator instrumentation editor",
        "ecosystem": "npm",
    },
}

#: Package URL type to the name the advisory database uses.
ECOSYSTEMS = {
    "maven": "Maven",
    "npm": "npm",
    "golang": "Go",
    "composer": "Packagist",
    "pypi": "PyPI",
    "nuget": "NuGet",
    "cargo": "crates.io",
    "gem": "RubyGems",
}


@dataclass(frozen=True)
class Component:
    bill: str
    name: str
    version: str
    purl: str
    ecosystem: str | None

    @property
    def lookupable(self) -> bool:
        return bool(self.ecosystem and self.name and self.version)

    def query(self) -> dict:
        return {"package": {"name": self.name, "ecosystem": self.ecosystem}, "version": self.version}


def fetch(name: str, refresh: bool = False) -> dict:
    """Download one bill, and keep it so a rerun is not a new download."""
    entry = BILLS[name]
    target = RAW / f"{name}.bom.json"
    if target.exists() and not refresh:
        return json.loads(target.read_text())
    response = requests.get(f"{BASE}/{entry['path']}", timeout=180, headers=AGENT)
    response.raise_for_status()
    RAW.mkdir(parents=True, exist_ok=True)
    target.write_bytes(response.content)
    print(f"  {name}: {len(response.content):,} bytes", flush=True)
    return json.loads(response.content)


def _purl_parts(purl: str) -> tuple[str | None, str, str]:
    """Pull the ecosystem, name and version out of a package URL.

    Written out instead of taken from a library because the pieces that matter
    are exactly the pieces that go missing: a type that is not in the advisory
    database, a namespace that has to be joined back onto the name with a colon
    for Maven and a slash for everything else, and a version that is absent.
    """
    match = re.match(r"pkg:([^/]+)/(.+)", purl or "")
    if not match:
        return None, "", ""
    kind = match.group(1).lower()
    remainder = match.group(2)
    version = ""
    if "@" in remainder:
        remainder, version = remainder.rsplit("@", 1)
        version = unquote(version.split("?")[0].split("#")[0])
    remainder = remainder.split("?")[0].split("#")[0]
    pieces = [unquote(p) for p in remainder.split("/") if p]
    if not pieces:
        return ECOSYSTEMS.get(kind), "", version
    if kind == "maven" and len(pieces) >= 2:
        name = f"{pieces[0]}:{'/'.join(pieces[1:])}"
    else:
        name = "/".join(pieces)
    return ECOSYSTEMS.get(kind), name, version


def components(bill: dict, name: str) -> list[Component]:
    """Every component in the bill, including the ones that cannot be looked up."""
    out: list[Component] = []
    stack = list(bill.get("components", []))
    while stack:
        entry = stack.pop()
        stack.extend(entry.get("components", []))
        purl = entry.get("purl", "")
        ecosystem, parsed_name, parsed_version = _purl_parts(purl)
        out.append(
            Component(
                bill=name,
                name=parsed_name or entry.get("name", ""),
                version=parsed_version or entry.get("version", ""),
                purl=purl,
                ecosystem=ecosystem,
            )
        )
    return out


def issued_at(bill: dict) -> str | None:
    """When the bill says it was made, which is what its contents are true of."""
    return (bill.get("metadata") or {}).get("timestamp")


def load_all(refresh: bool = False) -> dict[str, tuple[dict, list[Component]]]:
    out = {}
    for name in BILLS:
        bill = fetch(name, refresh=refresh)
        out[name] = (bill, components(bill, name))
    return out
