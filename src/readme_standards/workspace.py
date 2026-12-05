"""Read package inventory from the locked uv workspace."""

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .config import ConfigurationError, load_package


@dataclass(frozen=True)
class WorkspaceMember:
    name: str
    description: str
    readme: str
    distributions: dict[str, str]


def workspace_members(root: Path) -> list[WorkspaceMember]:
    command = [
        "uv",
        "workspace",
        "metadata",
        "--locked",
        "--offline",
        "--preview-features",
        "workspace-metadata",
    ]
    try:
        result = subprocess.run(
            command, cwd=root, encoding="utf-8", capture_output=True, check=True, timeout=60
        )
    except FileNotFoundError as error:
        raise ConfigurationError("workspace-guide-v1 requires uv on PATH") from error
    except subprocess.CalledProcessError as error:
        raise ConfigurationError(
            f"cannot read locked uv workspace metadata: {error.stderr.strip()}"
        ) from error
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ConfigurationError(f"cannot read locked uv workspace metadata: {error}") from error

    try:
        rows = json.loads(result.stdout)["members"]
        if not isinstance(rows, list):
            raise TypeError("members must be a list")
        paths = set()
        for row in rows:
            path = Path(row["path"])
            if not path.is_absolute():
                raise ValueError("workspace member path must be absolute")
            path = path.resolve()
            if not path.is_relative_to(root):
                raise ValueError(f"member path escapes workspace: {path}")
            if path != root:
                if path in paths:
                    raise ValueError(f"duplicate workspace member path: {path}")
                paths.add(path)
    except (KeyError, TypeError, ValueError) as error:
        raise ConfigurationError(f"invalid uv workspace metadata: {error}") from error

    members = []
    for path in sorted(paths, key=lambda member: member.relative_to(root).as_posix()):
        try:
            member = load_package(path)
            if member.is_workspace:
                raise ConfigurationError("workspace members require package-guide-v1")
            readme = member.readme
            if not readme.is_file():
                raise ConfigurationError(f"missing member README: {readme.name}")
        except ConfigurationError as error:
            raise ConfigurationError(
                f"workspace member {path.relative_to(root)}: {error}"
            ) from error
        members.append(
            WorkspaceMember(
                member.name,
                member.description,
                readme.relative_to(root).as_posix(),
                {
                    registry: distribution["name"]
                    for registry, distribution in member.distributions.items()
                    if distribution["published"]
                },
            )
        )
    return members
