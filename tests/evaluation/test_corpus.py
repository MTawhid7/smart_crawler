from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from pydantic import ValidationError

from smart_crawler.evaluation.corpus import COMPOSITION, Case, load_manifest, save_manifest

MANIFEST = Path(__file__).parents[2] / "eval" / "corpus" / "manifest.yaml"
REDISTRIBUTABLE_LICENSES = {
    "CC-BY-SA-4.0",
    "CC-BY-SA-3.0",
    "CC-BY-SA-2.5",
    "CC-BY-4.0",
    "CC0-1.0",
    "PSF-2.0",
    "MIT OR Apache-2.0",
    "public-domain",
    "Apache-2.0",
}


def case(**overrides: object) -> Case:
    fields: dict[str, object] = {
        "id": "wiki-jupiter",
        "url": "https://en.wikipedia.org/wiki/Jupiter",
        "page_type": "wikipedia",
        "operations": ["fetch"],
        "language": "en",
        "license": "CC-BY-SA-4.0",
        "redistributable": True,
        "fixture": "eval/fixtures/public/wiki-jupiter/",
        "recorded_at": None,
        "gold": "eval/gold/wiki-jupiter.yaml",
        "attribution": "Wikipedia contributors",
    }
    fields.update(overrides)
    return Case.model_validate(fields)


def test_case_fixture_path_follows_redistributable() -> None:
    assert case().fixture == "eval/fixtures/public/wiki-jupiter/"
    with pytest.raises(ValidationError):
        case(fixture="eval/fixtures/local/wiki-jupiter/")
    with pytest.raises(ValidationError):
        case(redistributable=False)  # still points at public/
    with pytest.raises(ValidationError):
        case(fixture="eval/fixtures/public/other/")


def test_case_id_is_kebab_case() -> None:
    with pytest.raises(ValidationError):
        case(id="Wiki_Jupiter", fixture="eval/fixtures/public/Wiki_Jupiter/")


def test_manifest_round_trips(tmp_path: Path) -> None:
    cases = [case(), case(id="wiki-mars", fixture="eval/fixtures/public/wiki-mars/")]
    path = tmp_path / "manifest.yaml"
    save_manifest(path, cases)
    assert load_manifest(path) == cases


def test_manifest_matches_the_composition() -> None:
    cases = load_manifest(MANIFEST)
    assert sum(COMPOSITION.values()) == 48
    assert len(cases) == 48
    assert len({c.id for c in cases}) == 48
    assert Counter(c.page_type for c in cases) == Counter(COMPOSITION)
    for c in cases:
        if c.synthetic:
            assert (urlsplit(c.url).hostname or "").endswith(".example"), c.id
        if c.page_type in {"robots", "challenge", "paywall"}:
            assert c.synthetic, c.id


def test_manifest_licenses_are_redistributable_when_public() -> None:
    for c in load_manifest(MANIFEST):
        if c.redistributable:
            assert c.license in REDISTRIBUTABLE_LICENSES, c.id
            assert c.attribution, c.id


def test_nasa_planets_is_the_first_listing_case() -> None:
    listings = [c for c in load_manifest(MANIFEST) if c.page_type == "listing"]
    assert listings[0].url == "https://science.nasa.gov/solar-system/planets/"
