import html
import re
from urllib.parse import parse_qs, urlsplit

import pytest

from readme_standards.check import check
from readme_standards.config import ConfigurationError
from readme_standards.document import BEGIN, END
from readme_standards.render import branding, render, repair


def test_repair_is_idempotent_and_preserves_prose(package):
    original = package.readme.read_text("utf-8")
    assert repair(original, package) == original
    damaged = original.replace("### Why This Package", "##### Why This Package")
    repaired = repair(damaged, package)
    assert repaired == original
    package.readme.write_text(repaired, encoding="utf-8")
    assert check(package) == []


def test_missing_heading_is_inserted_without_fabricating_prose(package):
    text = package.readme.read_text("utf-8")
    start = text.index("### Why This Package")
    end = text.index("### When to Use")
    repaired = repair(text[:start] + text[end:], package)
    assert "### Why This Package\n\n<!-- AUTHOR REQUIRED:" in repaired
    assert "The fixture documents summary" in repaired
    package.readme.write_text(repaired, encoding="utf-8")
    assert any(d.rule.startswith("content.") for d in check(package))


def test_legacy_installer_headings_pass_and_repair_updates_them(package):
    original = package.readme.read_text("utf-8")
    legacy = original
    for installer in ("uv", "pip", "Poetry"):
        legacy = legacy.replace(f"#### Install with {installer}\n", f"#### {installer}\n")
    assert legacy != original
    package.readme.write_text(legacy, encoding="utf-8")
    assert check(package) == []
    assert repair(legacy, package) == original


@pytest.mark.parametrize(
    "extra", ["\n## Unknown\n\nKeep this content.\n", "\n### Summary\n\nDuplicate prose.\n"]
)
def test_ambiguous_repair_refuses_without_mutation(package, extra):
    text = package.readme.read_text("utf-8") + extra
    with pytest.raises(ConfigurationError):
        repair(text, package)


def test_plain_document_is_never_discarded(package):
    with pytest.raises(ConfigurationError, match="precedes"):
        repair("Important authored content with no heading.\n", package)


def test_nested_unclosed_and_unknown_regions_refuse(package):
    text = package.readme.read_text("utf-8")
    with pytest.raises(ConfigurationError):
        render(text + BEGIN.format(name="branding"), package)
    with pytest.raises(ConfigurationError):
        render(text + BEGIN.format(name="unknown") + "\n" + END.format(name="unknown"), package)


def test_render_only_changes_generated_regions(package):
    text = package.readme.read_text("utf-8")
    changed = text.replace("Source version: 0.1.0", "Source version: wrong")
    assert render(changed, package) == text
    assert render(text, package) == text


def test_badge_and_fragment_order_and_package_scope(package):
    markup = branding(package)
    assert markup.index("Source version:") < markup.index("Python:") < markup.index("Layer:")
    assert markup.index("Layer:") < markup.index("Lifecycle:") < markup.index("License:")
    assert (
        markup.index("README standards:") < markup.index("Tests:") < markup.index("Certification:")
    )
    assert "hits.sh/github.com/groupsum/readme-standards/README.md.svg" in markup
    assert "example-package unpublished" in markup
    assert "pypi/dm/example-package" not in markup
    package.settings["distributions"]["pypi"]["published"] = True
    assert "pypi/dm/example-package" in branding(package)


def test_palette_covers_static_badges_live_metrics_and_custom_images(package):
    custom_image = "https://example.com/crate.svg?color=blue&format=flat"
    package.settings["distributions"].update(
        {
            "crates": {
                "name": "example-crate",
                "published": True,
                "downloads_image": custom_image,
                "downloads_label": "Crate metrics",
                "downloads_url": "https://example.com/crate",
            },
            "npm": {"name": "@example/pkg", "published": True},
            "ghcr": {"name": "example/image", "published": True},
        }
    )
    package.project.pop("requires-python")
    package.settings.pop("notice_file")
    markup = branding(package)
    badge_images = {
        html.unescape(alt).split(": ", 1)[0]: html.unescape(src)
        for alt, src in re.findall(r'<img alt="([^"]+)" src="([^"]+)"', markup)
    }
    assert badge_images.pop("Crate metrics") == custom_image
    colors = {}
    for label, image in badge_images.items():
        query = parse_qs(urlsplit(image).query)
        assert query["labelColor"] == ["292421"]
        colors[label] = query["color"][0]
    assert colors["pypi"] == colors["pypi downloads"] == colors["Certification"] == "805500"
    assert colors["GHCR pull metrics"] == colors["Python"] == colors["Notice"] == "5F584F"
    assert colors["Monthly npm downloads"] == colors["README hits"] == "08704E"
    assert len({colors[label] for label in ("npm", "crates", "ghcr")}) == 3
    assert {colors[label] for label in ("Source version", "Layer", "License")} == {"994525"}
    assert {colors[label] for label in ("README standards", "Tests", "Governance", "Evidence")} == {
        "67437E"
    }
    assert urlsplit(badge_images["npm"]).path == "/npm/v/%40example%2Fpkg"


def test_lifecycle_and_certification_colors_follow_declared_status(package):
    package.settings["lifecycle"] = "retired"
    package.settings["statuses"]["certification"]["label"] = "verified"
    markup = branding(package)
    assert 'message=retired&amp;labelColor=292421&amp;color=A32E46"' in markup
    assert 'message=verified&amp;labelColor=292421&amp;color=24654A"' in markup


def test_wrong_badge_or_counter_cannot_pass(package):
    text = package.readme.read_text("utf-8").replace(
        "hits.sh/github.com/groupsum", "hits.sh/github.com/global"
    )
    package.readme.write_text(text, encoding="utf-8")
    assert any(d.rule == "generated.stale" for d in check(package))


def test_moving_region_to_wrong_section_fails(package):
    text = package.readme.read_text("utf-8")
    start = text.index(BEGIN.format(name="entry-points"))
    end = text.index(END.format(name="entry-points")) + len(END.format(name="entry-points"))
    region = text[start:end]
    text = text[:start] + text[end:]
    text = text.replace("### Summary\n", "### Summary\n\n" + region + "\n")
    package.readme.write_text(text, encoding="utf-8")
    assert any(d.rule == "generated.location" for d in check(package))


def test_brand_colors_are_scoped_and_round_trip(package):
    from readme_standards.config import load_package

    original = branding(package)
    catalog = package.root / "docs/brands.toml"
    contents = catalog.read_text("utf-8")
    catalog.write_text(
        contents
        + "\n"
        + contents.replace("[brands.groupsum]", "[brands.green]")
        + '\n[brands.green.badge_colors]\nlabel = "#292f34"\nfacts = "008d65"\nmetrics = "112233"\n',
        encoding="utf-8",
    )
    manifest = package.root / "pyproject.toml"
    manifest.write_text(
        manifest.read_text("utf-8").replace('brand = "groupsum"', 'brand = "green"'),
        encoding="utf-8",
    )
    green = load_package(package.root)
    markup = branding(green)
    assert "labelColor=292F34&amp;color=008D65" in markup
    assert "labelColor=292F34&amp;color=112233" in markup
    assert "labelColor=292F34&amp;color=67437E" in markup
    assert "labelColor=292421" not in markup
    assert "color=994525" not in markup
    assert branding(package) == original
    assert any(d.rule == "generated.stale" for d in check(green))
    updated = render(package.readme.read_text("utf-8"), green)
    green.readme.write_text(updated, encoding="utf-8")
    assert render(updated, green) == updated
    assert check(green) == []


@pytest.mark.parametrize(
    "value",
    [
        'badge_colors = "green"',
        'badge_colors.facts = "#abc"',
        "badge_colors.label = 123456",
        'badge_colors.facts = "123456&color=red"',
        'badge_colors.facts = "#ZZZZZZ"',
        'badge_colors.fact = "123456"',
        "badge_colors.unknown = {}",
    ],
)
def test_invalid_brand_colors_fail_loading(package, value):
    from readme_standards.config import load_package

    with (package.root / "docs/brands.toml").open("a", encoding="utf-8") as stream:
        stream.write(f"\n{value}\n")
    with pytest.raises(ConfigurationError, match="badge_colors"):
        load_package(package.root)
