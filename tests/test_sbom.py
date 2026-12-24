"""Parsing a bill is where the quiet losses happen."""
from __future__ import annotations

from railsbom import sbom


def test_a_maven_purl_keeps_its_group_and_version():
    ecosystem, name, version = sbom._purl_parts("pkg:maven/org.keycloak/keycloak-core@10.0.2")
    assert (ecosystem, name, version) == ("Maven", "org.keycloak:keycloak-core", "10.0.2")


def test_a_scoped_npm_purl_keeps_its_scope():
    ecosystem, name, version = sbom._purl_parts("pkg:npm/%40babel/core@7.9.0")
    assert ecosystem == "npm"
    assert name == "@babel/core"
    assert version == "7.9.0"


def test_a_go_purl_keeps_its_whole_path():
    ecosystem, name, version = sbom._purl_parts("pkg:golang/golang.org/x/net@v0.0.0-20210405180319")
    assert ecosystem == "Go"
    assert name == "golang.org/x/net"
    assert version == "v0.0.0-20210405180319"


def test_qualifiers_and_subpaths_are_not_mistaken_for_the_version():
    _, name, version = sbom._purl_parts("pkg:maven/org.x/y@1.0?type=jar#sub")
    assert name == "org.x:y"
    assert version == "1.0"


def test_a_purl_with_no_version_is_not_lookupable():
    component = sbom.Component("b", "x", "", "pkg:npm/x", "npm")
    assert not component.lookupable


def test_an_unknown_ecosystem_is_not_lookupable():
    ecosystem, _, _ = sbom._purl_parts("pkg:conan/zlib@1.2.11")
    assert ecosystem is None


def test_something_that_is_not_a_purl_gives_nothing():
    assert sbom._purl_parts("") == (None, "", "")
    assert sbom._purl_parts("zlib 1.2.11") == (None, "", "")


def test_nested_components_are_counted():
    bill = {
        "components": [
            {"name": "a", "version": "1", "purl": "pkg:npm/a@1",
             "components": [{"name": "b", "version": "2", "purl": "pkg:npm/b@2"}]}
        ]
    }
    names = {c.name for c in sbom.components(bill, "test")}
    assert names == {"a", "b"}


def test_a_bill_with_no_timestamp_reports_none_instead_of_today():
    assert sbom.issued_at({"metadata": {}}) is None
    assert sbom.issued_at({}) is None
