import pytest

from readme_standards.check import check
from readme_standards.config import ConfigurationError, load_package
from readme_standards.render import fragments, render


PYPI_DECLARATION = (
    '[tool.readme_standards.distributions.pypi]\nname = "example-package"\npublished = false\n'
)


@pytest.mark.parametrize("legacy_pypi", [False, True])
def test_source_only_workspace_omits_python_registry_claims(package, legacy_pypi):
    manifest = package.root / "pyproject.toml"
    original = manifest.read_text("utf-8")
    assert PYPI_DECLARATION in original
    settings = original if legacy_pypi else original.replace(PYPI_DECLARATION, "")
    manifest.write_text(settings + "\n[tool.uv]\npackage = false\n", encoding="utf-8")
    if legacy_pypi:
        with pytest.warns(UserWarning, match="ignores its PyPI declaration"):
            package = load_package(package.root)
    else:
        package = load_package(package.root)
    assert not package.installable
    generated = fragments(package)
    assert "uv sync" in generated["installation.uv"]
    assert "pip install" not in generated["installation.pip"]
    assert "poetry add" not in generated["installation.poetry"]
    assert "pypi" not in generated["branding"]
    assert "pypi" not in generated["project-links"]
    package.readme.write_text(render(package.readme.read_text("utf-8"), package), encoding="utf-8")
    assert check(package) == []


def test_source_only_python_project_can_declare_an_npm_distribution(package):
    manifest = package.root / "pyproject.toml"
    settings = manifest.read_text("utf-8").replace(
        PYPI_DECLARATION,
        '[tool.readme_standards.distributions.npm]\nname = "example-package"\npublished = true\n',
    )
    manifest.write_text(settings + "\n[tool.uv]\npackage = false\n", encoding="utf-8")
    generated = fragments(load_package(package.root))
    assert "npm/v/example-package" in generated["branding"]
    assert "npmjs.com/package/example-package" in generated["project-links"]


def test_source_only_project_rejects_a_published_pypi_declaration(package):
    manifest = package.root / "pyproject.toml"
    settings = manifest.read_text("utf-8").replace("published = false", "published = true")
    manifest.write_text(settings + "\n[tool.uv]\npackage = false\n", encoding="utf-8")
    with pytest.raises(ConfigurationError, match="cannot declare published PyPI"):
        load_package(package.root)


def test_installable_project_still_requires_distributions(package):
    manifest = package.root / "pyproject.toml"
    settings = manifest.read_text("utf-8").replace(PYPI_DECLARATION, "")
    manifest.write_text(settings, encoding="utf-8")
    with pytest.raises(ConfigurationError, match="require distributions"):
        load_package(package.root)
