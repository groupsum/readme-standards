"""Validated TOML inputs; no imports of the package being documented."""

import fnmatch
import json
import os
import re
import tomllib
import warnings
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

from jsonschema import Draft202012Validator, FormatChecker
from packaging.utils import canonicalize_name

from .policy import POLICIES, WORKSPACE_POLICY_VERSION, ReadmePolicy


class ConfigurationError(ValueError):
    """A package cannot be audited until its configuration is corrected."""


DEFAULT_BADGE_COLORS = {
    "label": "292421",
    "facts": "994525",
    "metrics": "08704E",
    "verification": "67437E",
    "positive": "24654A",
    "warning": "805500",
    "negative": "A32E46",
    "neutral": "5F584F",
    "planning": "245D8C",
    "crates": "725027",
    "npm": "A52333",
    "discord": "5865F2",
}


def validate_badge_colors(overrides: object) -> dict[str, str]:
    if not isinstance(overrides, dict):
        raise ConfigurationError("brand.badge_colors must be a table")
    colors = {}
    for role, color in overrides.items():
        if role not in DEFAULT_BADGE_COLORS:
            raise ConfigurationError(f"unknown brand.badge_colors role: {role}")
        if not isinstance(color, str) or not re.fullmatch(r"#?[0-9a-fA-F]{6}", color):
            raise ConfigurationError(f"brand.badge_colors.{role} must be a six-digit hex color")
        colors[role] = color.removeprefix("#").upper()
    return colors


def schema() -> dict:
    return json.loads(files("readme_standards").joinpath("schema.json").read_text("utf-8"))


@dataclass(frozen=True)
class Package:
    root: Path
    project: dict
    settings: dict
    brand: dict
    installable: bool = True

    @property
    def badge_colors(self) -> dict[str, str]:
        return DEFAULT_BADGE_COLORS | self.brand.get("badge_colors", {})

    @property
    def name(self) -> str:
        return self.settings["title"] if self.is_workspace else self.project["name"]

    @property
    def policy(self) -> ReadmePolicy:
        return POLICIES[self.settings["policy"]]

    @property
    def is_workspace(self) -> bool:
        return self.settings["policy"] == WORKSPACE_POLICY_VERSION

    @property
    def version(self) -> str | None:
        return (
            self.settings.get("workspace_version") if self.is_workspace else self.project["version"]
        )

    @property
    def description(self) -> str:
        return self.settings.get("description", self.project.get("description", ""))

    @property
    def license(self) -> str:
        return self.settings.get("license", self.project.get("license", ""))

    @property
    def readme(self) -> Path:
        return self.local(self.settings.get("readme", "README.md"))

    @property
    def distributions(self) -> dict:
        return {
            registry: distribution
            for registry, distribution in self.settings.get("distributions", {}).items()
            if self.installable or registry != "pypi"
        }

    def local(self, value: str) -> Path:
        path = (self.root / value).resolve()
        if not path.is_relative_to(self.root):
            raise ConfigurationError(f"package-local path escapes package directory: {value}")
        return path

    def source_url(self, path: str, tree: bool = False) -> str:
        from urllib.parse import quote

        prefix = self.settings["package_path"].strip("/")
        suffix = "/".join(p for p in (prefix, path) if p and p != ".")
        return (
            f"{self.settings['repository']}/{'tree' if tree else 'blob'}/"
            f"{quote(self.settings['ref'], safe='')}/{quote(suffix, safe='/')}"
        )


def load_package(root: Path) -> Package:
    root = root.resolve()
    try:
        data = tomllib.loads((root / "pyproject.toml").read_text("utf-8-sig"))
        project = data.get("project", {})
        settings = data.get("tool", {}).get("readme_standards")
        if not settings:
            raise ConfigurationError("missing [tool.readme_standards]")
        errors = sorted(
            Draft202012Validator(schema(), format_checker=FormatChecker()).iter_errors(settings),
            key=lambda error: str(list(error.path)),
        )
        if errors:
            raise ConfigurationError(
                "; ".join(
                    f"{'.'.join(map(str, e.path)) or 'configuration'}: {e.message}" for e in errors
                )
            )
        workspace = settings["policy"] == WORKSPACE_POLICY_VERSION
        if workspace:
            if "workspace" not in data.get("tool", {}).get("uv", {}):
                raise ConfigurationError("workspace-guide-v1 requires [tool.uv.workspace]")
            description = settings.get("description", project.get("description"))
            if not isinstance(description, str) or not description.strip():
                raise ConfigurationError("workspace description is required")
        else:
            if not isinstance(project.get("name"), str) or not project["name"]:
                raise ConfigurationError("[project].name is required")
            for key in ("description", "requires-python"):
                if not isinstance(project.get(key), str) or not project[key].strip():
                    raise ConfigurationError(f"[project].{key} must be a nonempty string")
            if not isinstance(project.get("version"), str):
                raise ConfigurationError(
                    "[project].version must be explicit; dynamic versions need an adapter"
                )
        license_value = settings.get("license", project.get("license"))
        if not isinstance(license_value, str) or not license_value.strip():
            raise ConfigurationError("license must be an SPDX expression string")
        readme = settings.get("readme", "README.md")
        declared_readme = project.get("readme")
        if isinstance(declared_readme, dict):
            declared_readme = declared_readme.get("file")
        if not workspace and declared_readme != readme:
            raise ConfigurationError("[project].readme must reference the configured README file")
        if (
            PurePosixPath(settings["package_path"]).is_absolute()
            or ".." in PurePosixPath(settings["package_path"]).parts
        ):
            raise ConfigurationError("package_path must be repository-relative without '..'")
        installable = (
            not workspace and data.get("tool", {}).get("uv", {}).get("package") is not False
        )
        declarations = settings.get("distributions", {})
        pypi = declarations.get("pypi")
        if installable and not declarations:
            raise ConfigurationError("installable package guides require distributions")
        if pypi:
            if not installable and pypi["published"]:
                raise ConfigurationError("a source-only uv project cannot declare published PyPI")
            if not installable:
                warnings.warn(
                    f"{root / 'pyproject.toml'}: source-only uv project ignores its PyPI "
                    "declaration. Remove [tool.readme_standards.distributions.pypi].",
                    stacklevel=2,
                )
            elif canonicalize_name(pypi["name"]) != canonicalize_name(project["name"]):
                raise ConfigurationError("PyPI badge identity must match [project].name")
        for registry, distribution in declarations.items():
            if registry == "pypi" and not installable:
                continue
            for key in ("downloads_url", "downloads_image"):
                if key in distribution:
                    target = unquote(distribution[key]).removesuffix(".svg").removesuffix(".json")
                    identity = re.escape(distribution["name"])
                    if not re.search(r"(?<![\w.@-])" + identity + r"(?![\w.@-])", target, re.I):
                        raise ConfigurationError(f"{key} must identify this exact distribution")
        for status in settings.get("statuses", {}).values():
            label = status["label"].casefold()
            if (
                label not in {"not certified", "not applicable"}
                and re.search(r"\b(?:verified|certified|pass(?:ed|ing)?)\b", label)
                and "evidence_file" not in status
            ):
                raise ConfigurationError("positive status labels require an evidence_file")
        catalog = root / settings["brand_catalog"]
        # Catalogs may be shared above a package directory; local examples may not.
        brands = tomllib.loads(catalog.read_text("utf-8-sig"))["brands"]
        brand = brands[settings["brand"]]
        required = {"name", "homepage", "logo_url", "logo_alt"}
        if not isinstance(brand, dict) or set(brand) - {"badge_colors"} != required:
            raise ConfigurationError(
                "brand requires name, homepage, logo_url, logo_alt and allows optional badge_colors"
            )
        if not all(isinstance(brand[k], str) and brand[k].strip() for k in required):
            raise ConfigurationError("brand fields must be nonempty strings")
        for key in ("homepage", "logo_url"):
            if urlsplit(brand[key]).scheme != "https" or not urlsplit(brand[key]).netloc:
                raise ConfigurationError(f"brand {key} must be an absolute HTTPS URL")
        if "badge_colors" in brand:
            brand["badge_colors"] = validate_badge_colors(brand["badge_colors"])
        package = Package(root, project, settings, brand, installable)
        package.readme  # Validate containment, including symlinks.
        for key in ("license_file", "notice_file"):
            if key in settings:
                package.local(settings[key])
        return package
    except ConfigurationError:
        raise
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ConfigurationError(str(error)) from error


def discover(root: Path, all_packages: bool = False) -> list[Path]:
    """Discover manifests even when they omit this plugin's declaration."""
    root = root.resolve()
    if not all_packages:
        return [root]
    exclusions = []
    manifest = root / "pyproject.toml"
    if manifest.exists():
        try:
            exclusions = (
                tomllib.loads(manifest.read_text("utf-8-sig"))
                .get("tool", {})
                .get("readme_standards", {})
                .get("exclude", [])
            )
        except (OSError, ValueError) as error:
            raise ConfigurationError(f"cannot read inventory settings: {error}") from error
        if not isinstance(exclusions, list) or not all(
            isinstance(item, str) and item for item in exclusions
        ):
            raise ConfigurationError(
                'inventory setting "exclude" must be an array of nonempty strings'
            )
    found = []
    ignored = {".git", ".venv", "venv", "node_modules", "dist", "build", "__pycache__"}
    for current, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in ignored and not d.startswith("."))
        path = Path(current)
        relative = path.relative_to(root).as_posix()
        if any(fnmatch.fnmatchcase(relative, pattern) for pattern in exclusions):
            dirs[:] = []
            continue
        if "pyproject.toml" in names:
            try:
                data = tomllib.loads((path / "pyproject.toml").read_text("utf-8-sig"))
            except (OSError, ValueError) as error:
                raise ConfigurationError(f"invalid manifest {path}: {error}") from error
            settings = data.get("tool", {}).get("readme_standards", {})
            if "project" in data or (
                isinstance(settings, dict) and settings.get("policy") == WORKSPACE_POLICY_VERSION
            ):
                found.append(path)
    if not found:
        raise ConfigurationError("inventory contains no package or workspace manifests")
    return found
