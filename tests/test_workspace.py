import json
import subprocess

import pytest

from readme_standards.check import check_package
from readme_standards.cli import main
from readme_standards.config import ConfigurationError, discover, load_package
from readme_standards.render import render, repair


def add_member(package_factory, root, name, *, published=False):
    path = root / "members" / name
    member = package_factory(path)
    manifest = path / "pyproject.toml"
    settings = manifest.read_text("utf-8").replace("example-package", name)
    settings = settings.replace('package_path = "."', f'package_path = "members/{name}"')
    if published:
        settings = settings.replace("published = false", "published = true")
    manifest.write_text(settings, encoding="utf-8")
    # Keep the fixture's authored sections and update its generated package metadata.
    guide = member.readme.read_text("utf-8").replace("# example-package\n", f"# {name}\n", 1)
    member.readme.write_text(render(guide, load_package(path)), encoding="utf-8")
    return path


def lock(root):
    subprocess.run(["uv", "lock", "--offline"], cwd=root, check=True, capture_output=True)


@pytest.fixture
def workspace(package_factory, tmp_path):
    root = tmp_path / "workspace"
    published = add_member(package_factory, root, "zebra", published=True)
    add_member(package_factory, root, "alpha")
    add_member(package_factory, root, "excluded")
    (root / "brands.toml").write_bytes((published / "docs/brands.toml").read_bytes())
    (root / "LICENSE").write_bytes((published / "LICENSE").read_bytes())
    (root / "pyproject.toml").write_text(
        """[tool.uv.workspace]
members = ["members/*"]
exclude = ["members/excluded"]

[tool.readme_standards]
policy = "workspace-guide-v1"
title = "Example Workspace"
description = "Development workspace for two example packages."
license = "Apache-2.0"
license_file = "LICENSE"
brand = "groupsum"
brand_catalog = "brands.toml"
repository = "https://github.com/groupsum/example"
ref = "master"
package_path = "."
ci_workflow = "ci.yml"
exclude = ["members/excluded"]
""",
        encoding="utf-8",
    )
    lock(root)
    package = load_package(root)
    guide = repair("", package)
    for section in package.policy.sections:
        if section.content == "authored":
            guide = guide.replace(
                f"<!-- AUTHOR REQUIRED: {section.title}; supply package-specific guidance. -->",
                f"Example workspace guidance for {section.title.lower()}.",
            )
    package.readme.write_text(guide, encoding="utf-8", newline="\n")
    return root


def test_virtual_workspace_and_member_guides_share_the_same_cli(workspace, capsys):
    package = load_package(workspace)
    before = package.readme.read_bytes()
    lock_before = (workspace / "uv.lock").read_bytes()
    guide = package.readme.read_text("utf-8")
    assert package.project == {}
    assert guide.startswith("# Example Workspace\n")
    assert "Workspace version" not in guide
    assert "Workspace Python" not in guide
    assert "/actions/workflows/ci.yml/badge.svg?branch=master" in guide
    assert "| Member | Purpose | README | Registry |" in guide
    assert guide.index("| alpha |") < guide.index("| zebra |")
    assert "| excluded |" not in guide
    assert "pypi.org/project/zebra/" in guide
    assert "pypi.org/project/alpha/" not in guide
    assert "/pypi/v/" not in guide and "/pypi/dm/" not in guide
    assert "members/zebra/README.md" in guide
    assert discover(workspace, True) == [
        workspace,
        workspace / "members/alpha",
        workspace / "members/zebra",
    ]
    assert main(["check", "--root", str(workspace), "--all", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["packages"] == 3
    assert main(["render", "--root", str(workspace)]) == 0
    assert capsys.readouterr().out == ""
    assert package.readme.read_bytes() == before
    assert (workspace / "uv.lock").read_bytes() == lock_before


def test_new_member_updates_inventory_and_missing_readme_fails(workspace, package_factory):
    path = add_member(package_factory, workspace, "bravo", published=True)
    lock(workspace)
    assert "generated.stale" in {issue.rule for issue in check_package(workspace)}
    package = load_package(workspace)
    updated = render(package.readme.read_text("utf-8"), package)
    assert "| bravo |" in updated
    assert "Example workspace guidance for overview." in updated
    package.readme.write_text(updated, encoding="utf-8")
    assert check_package(workspace) == []
    (path / "README.md").unlink()
    assert any("missing member README" in issue.message for issue in check_package(workspace))


def test_workspace_wheel_checks_point_to_the_member_guide(workspace, capsys):
    for command in ("check", "examples"):
        assert main([command, "--root", str(workspace), "--wheel", "demo.whl"]) == 2
        assert "package-guide-v1 README root" in capsys.readouterr().err


def test_workspace_outline_uses_the_selected_policy(capsys):
    assert main(["outline", "--policy", "workspace-guide-v1", "--format", "json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert [row["title"] for row in rows if row["level"] == 2] == [
        "Overview",
        "Packages",
        "Development Setup",
        "Validation",
        "Contributing",
        "Governance",
        "License and Attribution",
    ]


def test_workspace_repair_refuses_an_unmapped_heading(workspace):
    package = load_package(workspace)
    old = package.readme.read_text("utf-8") + "\n## Architecture\n\nKeep this prose.\n"
    with pytest.raises(ConfigurationError, match="unknown heading 'Architecture'"):
        repair(old, package)


def test_workspace_badges_follow_brand_palette(workspace):
    with (workspace / "brands.toml").open("a", encoding="utf-8") as stream:
        stream.write('\n[brands.groupsum.badge_colors]\nlabel="292F34"\nfacts="#008D65"\n')
    package = load_package(workspace)
    guide = render(package.readme.read_text("utf-8"), package)
    assert guide.count("labelColor=292F34&amp;color=008D65") == 2
    assert "994525" not in guide
    assert "/actions/workflows/ci.yml/badge.svg?branch=master" in guide
    assert render(guide, package) == guide
