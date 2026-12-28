import json

import pytest

from readme_standards.cli import main
from readme_standards.config import ConfigurationError, discover, load_package


def test_missing_config_cannot_escape_inventory(tmp_path):
    root = tmp_path / "nested"
    root.mkdir()
    (root / "pyproject.toml").write_text('[project]\nname = "missing"\n', encoding="utf-8")
    assert discover(tmp_path, True) == [root]
    with pytest.raises(ConfigurationError, match="missing"):
        load_package(root)
    assert main(["check", "--root", str(tmp_path), "--all"]) == 1


def test_bad_inventory_does_not_silently_pass(tmp_path):
    with pytest.raises(ConfigurationError, match="no .* manifests"):
        discover(tmp_path, True)
    (tmp_path / "pyproject.toml").write_text("invalid TOML = [", encoding="utf-8")
    with pytest.raises(ConfigurationError):
        discover(tmp_path, True)


def test_paths_and_unknown_config_rejected(package):
    with pytest.raises(ConfigurationError, match="escapes"):
        package.local("../private.txt")
    path = package.root / "pyproject.toml"
    path.write_text(
        path.read_text("utf-8").replace(
            'policy = "package-guide-v1"', 'policy = "package-guide-v1"\nunknown_setting = true'
        ),
        encoding="utf-8",
    )
    with pytest.raises(ConfigurationError, match="Additional properties"):
        load_package(package.root)


def test_pypi_identity_must_match_manifest(package):
    path = package.root / "pyproject.toml"
    text = path.read_text("utf-8").replace(
        '[tool.readme_standards.distributions.pypi]\nname = "example-package"',
        '[tool.readme_standards.distributions.pypi]\nname = "global-metric"',
    )
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigurationError, match="identity"):
        load_package(package.root)


def test_check_json_and_preview_do_not_write(package, capsys):
    before = package.readme.read_bytes()
    assert main(["check", "--root", str(package.root), "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["passed"]
    assert main(["repair", "--root", str(package.root)]) == 0
    assert package.readme.read_bytes() == before


def test_scaffold_is_explicit_and_fails_until_authored(package):
    package.readme.unlink()
    assert main(["scaffold", "--root", str(package.root)]) == 0
    assert not package.readme.exists()
    assert main(["scaffold", "--root", str(package.root), "--write"]) == 1
    assert package.readme.exists()
    assert "AUTHOR REQUIRED" in package.readme.read_text("utf-8")
    assert main(["scaffold", "--root", str(package.root), "--write"]) == 2


def test_schema_and_outline_commands(capsys):
    assert main(["schema"]) == 0
    assert json.loads(capsys.readouterr().out)["additionalProperties"] is False
    assert main(["outline", "--package", "custom", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["title"] == "custom"


def inventory(root, exclude, packages):
    for name in packages:
        directory = root / name
        directory.mkdir(parents=True)
        (directory / "pyproject.toml").write_text(f'[project]\nname = "{name}"\n', encoding="utf-8")
    (root / "pyproject.toml").write_text(exclude, encoding="utf-8")


@pytest.mark.parametrize(
    "exclude", ["exclude = 42", "exclude = [1]", 'exclude = "abc"', 'exclude = [""]']
)
def test_invalid_inventory_exclusions_fail_cleanly(tmp_path, capsys, exclude):
    inventory(tmp_path, f"[tool.readme_standards]\n{exclude}\n", ["pkg"])
    with pytest.raises(ConfigurationError, match="exclude"):
        discover(tmp_path, True)
    assert main(["check", "--root", str(tmp_path), "--all"]) == 2
    captured = capsys.readouterr()
    assert "exclude" in captured.err and "Traceback" not in captured.err


def test_inventory_exclusions_accept_empty_and_valid_patterns(tmp_path):
    inventory(tmp_path, "[tool.readme_standards]\nexclude = []\n", ["pkg"])
    assert discover(tmp_path, True) == [tmp_path / "pkg"]
    inventory(tmp_path, '[tool.readme_standards]\nexclude = ["skip"]\n', ["skip"])
    assert discover(tmp_path, True) == [tmp_path / "pkg"]


def write_package(root, relative, name):
    directory = root / relative
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "pyproject.toml").write_text(f'[project]\nname = "{name}"\n', encoding="utf-8")


def test_discover_all_packages_honours_ignored_and_configured_exclusions(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        '[tool.readme_standards]\nexclude = ["packages/legacy"]\n', encoding="utf-8"
    )
    # Created out of order on purpose: os.walk sorts each level.
    write_package(tmp_path, "packages/neighbor", "neighbor")
    write_package(tmp_path, "packages/legacy/nested", "legacy-nested")
    write_package(tmp_path, "packages/legacy", "legacy")
    write_package(tmp_path, "packages/build/generated", "build-generated")
    write_package(tmp_path, "packages/dist/generated", "dist-generated")
    write_package(tmp_path, "packages/node_modules/generated", "node-modules-generated")
    write_package(tmp_path, "packages/.venv/generated", "venv-generated")
    write_package(tmp_path, "packages/.hidden/generated", "hidden-generated")
    write_package(tmp_path, "packages/current", "current")
    found = [path.relative_to(tmp_path).as_posix() for path in discover(tmp_path, True)]
    assert found == ["packages/current", "packages/neighbor"]


def test_outline_escapes_pipes_only_in_markdown(capsys):
    assert main(["outline", "--package", "A | B", "--format", "json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert rows[0]["title"] == "A | B"
    assert main(["outline", "--package", "A | B"]) == 0
    markdown = capsys.readouterr().out
    assert "| H1 | A \\| B | none | generated |" in markdown


def _help_text(capsys, *argv):
    with pytest.raises(SystemExit) as exit:
        main([*argv, "--help"])
    assert exit.value.code == 0
    return " ".join(capsys.readouterr().out.split())


def test_top_level_help_describes_every_command(capsys):
    text = _help_text(capsys)
    for name in (
        "check",
        "scaffold",
        "repair",
        "render",
        "examples",
        "schema",
        "ssot-badge",
        "outline",
    ):
        assert name in text
    assert "check README structure and content without writing" in text
    assert "preview a README scaffold; --write creates the file" in text
    assert "preview managed-region repairs; --write applies them" in text
    assert "preview README regeneration; --write applies it" in text


def test_subcommand_help_explains_options(capsys):
    text = _help_text(capsys, "repair")
    assert "--write apply the result; without it, print a diff only" in text
    assert "package or inventory root to inspect" in text
    text = _help_text(capsys, "check")
    assert "--all inspect every discovered package under the root" in text
    assert "diagnostic output format" in text
    assert "path to a .whl archive to inspect without installing it" in text
    text = _help_text(capsys, "examples")
    assert "install a trusted wheel and its dependencies, then run declared example code" in text
    assert "path to a .whl archive to install in a temporary environment" in text
    assert "Use only trusted projects and wheels" in text
    assert "not a sandbox" in text
    text = _help_text(capsys, "outline")
    assert "heading policy to outline" in text
    assert "outline output format" in text
    text = _help_text(capsys, "ssot-badge")
    assert "SSOT validation report to convert" in text
